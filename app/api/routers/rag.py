"""SA-55: answer a visitor's question from published official documents, with references.

Authenticated like the chat (visitor session + X-Visitor-Token). Nothing is persisted here: merging this
into the stored chat turn is a separate step.
"""
import uuid

from fastapi import APIRouter, Depends, HTTPException, Security
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routers.visitors import _owned_active_session, visitor_token_scheme
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.llm.provider import (
    LLMUpstreamError,
    LLMUpstreamTimeout,
    OpenAICompatibleClient,
    get_llm_client,
)
from app.models.visitor import ConversationMessage
from app.rag.answer import answer_question
from app.rag.embeddings import Embedder, OllamaEmbedder
from app.rag.indexing import IndexingError
from app.schemas.rag import AskRequest, AskResponse, SourceOut

router = APIRouter(prefix="/visitor/sessions", tags=["Réponses sourcées (RAG)"])


def _embedding_base(settings: Settings) -> str:
    base = (settings.embedding_base_url or (settings.llm_base_url or "")).rstrip("/")
    return base[:-3] if base.endswith("/v1") else base


def get_embedder(settings: Settings = Depends(get_settings)) -> Embedder:
    base = _embedding_base(settings)
    if not base:
        raise HTTPException(status_code=503, detail="Embedding service is not configured on the server")
    return OllamaEmbedder(base, settings.embedding_model, timeout_seconds=settings.embedding_timeout_seconds)


def get_optional_embedder(settings: Settings = Depends(get_settings)) -> Embedder | None:
    """For the stored chat: None (plain chat) unless sourced answers are enabled and an embedding service is set."""
    base = _embedding_base(settings)
    if not settings.rag_in_chat or not base:
        return None
    return OllamaEmbedder(base, settings.embedding_model, timeout_seconds=settings.embedding_timeout_seconds)


@router.post(
    "/{session_id}/ask",
    response_model=AskResponse,
    summary="Answer from published documents, with the passages used as references",
    responses={
        401: {"description": "Missing visitor token"},
        404: {"description": "Incorrect visitor token / unknown session"},
        502: {"description": "Embedding or language model unavailable"},
        503: {"description": "Model or embedding service not configured"},
        504: {"description": "Language model timed out"},
    },
)
def ask(
    session_id: uuid.UUID,
    payload: AskRequest,
    token: str | None = Security(visitor_token_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: OpenAICompatibleClient = Depends(get_llm_client),
    embedder: Embedder = Depends(get_embedder),
) -> AskResponse:
    _owned_active_session(session_id, db, token)
    if not settings.llm_base_url or not settings.llm_model:
        raise HTTPException(status_code=503, detail="LLM is not configured on the server")
    recent = list(db.scalars(
        select(ConversationMessage).where(ConversationMessage.session_id == session_id)
        .order_by(ConversationMessage.sequence.desc()).limit(settings.llm_context_messages)))
    history = list(reversed(recent))
    try:
        result = answer_question(db, embedder, provider, settings, payload.question, history,
                                 institution_id=payload.institution_id, program_id=payload.program_id)
    except LLMUpstreamTimeout as exc:
        raise HTTPException(status_code=504, detail="Language model timed out") from exc
    except (LLMUpstreamError, IndexingError) as exc:
        raise HTTPException(status_code=502, detail="Answer service unavailable") from exc
    if result.grounded and len(result.answer) > settings.llm_max_response_chars:
        raise HTTPException(status_code=502, detail="Language model output too long")
    return AskResponse(
        answer=result.answer, grounded=result.grounded, model=result.model, truncated_history=result.truncated_history,
        sources=[SourceOut(index=s.index, document_id=s.document_id, title=s.title, version_number=s.version_number,
                           page_number=s.page_number, section_title=s.section_title, excerpt=s.excerpt,
                           score=s.score, cited=s.cited) for s in result.sources])
