"""Authenticated chat with independent candidate ownership and atomic turns."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.candidate_conversations import _out
from app.api.routers.candidates import CandidateIdentity, candidate_bearer, require_candidate
from app.core.config import Settings, get_settings
from app.core.rate_limit import throttle_client
from app.core.security import utc_aware
from app.db.session import get_db
from app.llm.context import compose_prompt, verified_programme_context
from app.llm.limits import generate_bounded
from app.llm.provider import (
    LLMUpstreamError,
    LLMUpstreamTimeout,
    OpenAICompatibleClient,
    get_llm_client,
)
from app.models.candidate_data import CandidateConversation, CandidateMessage
from app.schemas.candidate_conversation import ConversationMessageOut, ConversationOut
from app.schemas.visitor import UserMessageCreate

router = APIRouter(prefix="/candidates/me/conversations", tags=["Chat candidat"])


class CandidateChatReply(BaseModel):
    conversation_id: uuid.UUID
    user_message: ConversationMessageOut
    assistant_message: ConversationMessageOut
    model: str
    truncated_history: bool
    catalogue_sources: list[dict[str, str]]


def _locked(db, conversation_id, candidate_id):
    row = db.scalar(
        select(CandidateConversation)
        .where(
            CandidateConversation.id == conversation_id,
            CandidateConversation.candidate_id == candidate_id,
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if row.status != "ACTIVE":
        raise HTTPException(status_code=409, detail="Conversation is archived")
    return row


def _release(db, conversation_id, lease):
    db.rollback()
    try:
        row = db.scalar(
            select(CandidateConversation)
            .where(CandidateConversation.id == conversation_id)
            .with_for_update()
        )
        if row is not None and row.chat_request_id == lease:
            row.chat_request_id = None
            row.chat_lease_until = None
            db.commit()
        else:
            db.rollback()
    except Exception:
        db.rollback()


@router.post("", response_model=ConversationOut, status_code=201)
def create_conversation(
    request: Request,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    candidate_id = identity.user.id
    throttle_client(
        db, request, settings, action="candidate_conversation_create", limit=30, period_seconds=3600
    )
    row = CandidateConversation(candidate_id=candidate_id, status="ACTIVE")
    db.add(row)
    db.commit()
    db.refresh(row)
    return _out(db, row)


@router.post("/{conversation_id}/chat", response_model=CandidateChatReply, status_code=201)
def chat_candidate(
    conversation_id: uuid.UUID,
    payload: UserMessageCreate,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(candidate_bearer),
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: OpenAICompatibleClient = Depends(get_llm_client),
):
    candidate_id = identity.user.id
    throttle_client(
        db,
        request,
        settings,
        action="candidate_chat",
        limit=settings.chat_requests_per_hour,
        period_seconds=3600,
    )
    row = _locked(db, conversation_id, candidate_id)
    now = datetime.now(timezone.utc)
    if not settings.llm_base_url or not settings.llm_model:
        raise HTTPException(status_code=503, detail="LLM is not configured on the server")
    if row.chat_lease_until is not None and utc_aware(row.chat_lease_until) > now:
        raise HTTPException(status_code=409, detail="Another chat response is in progress")
    if row.next_message_sequence + 1 > settings.candidate_max_messages:
        raise HTTPException(status_code=409, detail="Conversation message limit reached")
    lease = uuid.uuid4()
    row.chat_request_id = lease
    row.chat_lease_until = now + timedelta(seconds=settings.llm_timeout_seconds + 30)
    db.commit()
    try:
        recent = list(
            db.scalars(
                select(CandidateMessage)
                .where(CandidateMessage.conversation_id == conversation_id)
                .order_by(CandidateMessage.sequence.desc())
                .limit(settings.llm_context_messages + 1)
            )
        )
        history = list(reversed(recent[: settings.llm_context_messages]))
        catalogue, sources = verified_programme_context(db, question=payload.content)
        messages, truncated = compose_prompt(history, payload.content, catalogue)
        truncated = truncated or len(recent) > settings.llm_context_messages
        db.rollback()
        try:
            result = generate_bounded(provider, messages, settings)
        except LLMUpstreamTimeout as exc:
            raise HTTPException(status_code=504, detail="Language model timed out") from exc
        except LLMUpstreamError as exc:
            raise HTTPException(status_code=502, detail="Language model unavailable") from exc
        if (
            not isinstance(result.content, str)
            or not result.content.strip()
            or len(result.content) > settings.llm_max_response_chars
        ):
            raise HTTPException(status_code=502, detail="Invalid language model output")
        db.expire_all()
        # Recheck authentication after inference; logout/deletion/expiration must not allow a write.
        require_candidate(credentials, db)
        row = _locked(db, conversation_id, candidate_id)
        if (
            row.chat_request_id != lease
            or row.chat_lease_until is None
            or utc_aware(row.chat_lease_until) <= datetime.now(timezone.utc)
        ):
            raise HTTPException(status_code=409, detail="Chat lease expired; retry")
        if row.next_message_sequence + 1 > settings.candidate_max_messages:
            raise HTTPException(status_code=409, detail="Conversation message limit reached")
        user_msg = CandidateMessage(
            conversation_id=conversation_id,
            sequence=row.next_message_sequence,
            role="user",
            content=payload.content,
        )
        assistant_msg = CandidateMessage(
            conversation_id=conversation_id,
            sequence=row.next_message_sequence + 1,
            role="assistant",
            content=result.content.strip(),
        )
        row.next_message_sequence += 2
        row.updated_at = datetime.now(timezone.utc)
        if not row.title:
            row.title = " ".join(payload.content.split())[:180]
        row.chat_request_id = None
        row.chat_lease_until = None
        db.add_all([user_msg, assistant_msg])
        db.commit()
        db.refresh(user_msg)
        db.refresh(assistant_msg)
        return CandidateChatReply(
            conversation_id=conversation_id,
            user_message=ConversationMessageOut.model_validate(user_msg),
            assistant_message=ConversationMessageOut.model_validate(assistant_msg),
            model=result.model,
            truncated_history=truncated,
            catalogue_sources=sources,
        )
    except IntegrityError as exc:
        _release(db, conversation_id, lease)
        raise HTTPException(status_code=409, detail="Concurrent conversation update") from exc
    except Exception:
        _release(db, conversation_id, lease)
        raise
