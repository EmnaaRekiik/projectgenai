"""Frontend-ready agent endpoints; existing chat contracts remain unchanged."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Security
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.agent.business import BusinessService, get_business_service
from app.agent.contracts import AgentMessage, ConfigPatch, Confirmation
from app.agent.engine import AgentProvider, confirm_action
from app.agent.models import AgentAction, AgentToolConfig
from app.agent.registry import TOOLS, configuration
from app.api.routers.candidate_chat import _locked, chat_candidate
from app.api.routers.candidates import CandidateIdentity, candidate_bearer, require_candidate
from app.api.routers.chat import chat
from app.api.routers.visitors import _owned_active_session, visitor_token_scheme
from app.core.config import Settings, get_settings
from app.core.rate_limit import throttle_client
from app.core.security import StaffIdentity, require_roles
from app.db.session import get_db
from app.llm.provider import OpenAICompatibleClient, get_llm_client
from app.models.staff import StaffRole
from app.schemas.visitor import UserMessageCreate

router = APIRouter(prefix="/agent", tags=["Agent SmartCampus"])
admin = APIRouter(prefix="/admin/agent", tags=["Configuration agent"])
admin_only = require_roles(StaffRole.PLATFORM_ADMIN)
reader = require_roles(StaffRole.PLATFORM_ADMIN, StaffRole.DIRECTION)


class AgentReply(BaseModel):
    reply: dict
    tool: str
    status: str
    data: dict
    action: dict | None = None
    planner_fallback: bool
    demo: bool


def response(reply, adapter):
    # Original chat includes sources placed in its legacy context. The agent discarded
    # that context, so don't report those unrelated sources as tool evidence.
    value = reply.model_dump(mode="json")
    value["catalogue_sources"] = []
    return AgentReply(reply=value, **adapter.trace)


@router.post("/visitor/{session_id}/chat", response_model=AgentReply, status_code=201)
def visitor_agent(
    session_id: uuid.UUID,
    payload: AgentMessage,
    request: Request,
    token: str | None = Security(visitor_token_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: OpenAICompatibleClient = Depends(get_llm_client),
    business: BusinessService = Depends(get_business_service),
):
    adapter = AgentProvider(
        provider,
        db,
        business,
        authorize=lambda: _owned_active_session(session_id, db, token),
        visitor_session_id=session_id,
        demo=payload.demo,
    )
    result = chat(
        session_id=session_id,
        payload=UserMessageCreate(content=payload.content),
        request=request,
        token=token,
        db=db,
        settings=settings,
        provider=adapter,
    )
    return response(result, adapter)


@router.post("/candidate/{conversation_id}/chat", response_model=AgentReply, status_code=201)
def candidate_agent(
    conversation_id: uuid.UUID,
    payload: AgentMessage,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(candidate_bearer),
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    provider: OpenAICompatibleClient = Depends(get_llm_client),
    business: BusinessService = Depends(get_business_service),
):
    candidate_id = identity.user.id

    def authorize():
        current = require_candidate(credentials, db)
        if current.user.id != candidate_id:
            raise HTTPException(401, "Candidate identity changed")
        _locked(db, conversation_id, candidate_id)

    adapter = AgentProvider(
        provider,
        db,
        business,
        authorize=authorize,
        candidate_id=candidate_id,
        conversation_id=conversation_id,
        demo=payload.demo,
    )
    result = chat_candidate(
        conversation_id=conversation_id,
        payload=UserMessageCreate(content=payload.content),
        request=request,
        credentials=credentials,
        identity=identity,
        db=db,
        settings=settings,
        provider=adapter,
    )
    return response(result, adapter)


def owned_action(db, action_id, candidate_id, lock=False):
    stmt = select(AgentAction).where(
        AgentAction.id == action_id, AgentAction.candidate_id == candidate_id
    )
    if lock:
        stmt = stmt.with_for_update()
    row = db.scalar(stmt)
    if row is None:
        raise HTTPException(404, "Action not found")
    return row


@router.get("/actions")
def list_actions(
    conversation_id: uuid.UUID | None = None,
    limit: int = Query(20, ge=1, le=50),
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    stmt = select(AgentAction).where(AgentAction.candidate_id == identity.user.id)
    if conversation_id:
        stmt = stmt.where(AgentAction.conversation_id == conversation_id)
    return [
        {
            "id": row.id,
            "tool": row.tool,
            "payload": row.payload,
            "status": row.status,
            "expires_at": row.expires_at,
            "result": row.result,
        }
        for row in db.scalars(
            stmt.order_by(AgentAction.created_at.desc(), AgentAction.id).limit(limit)
        )
    ]


@router.get("/actions/{action_id}")
def get_action(
    action_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    row = owned_action(db, action_id, identity.user.id)
    return {
        "id": row.id,
        "tool": row.tool,
        "payload": row.payload,
        "status": row.status,
        "expires_at": row.expires_at,
        "result": row.result,
    }


@router.post("/actions/{action_id}/confirm")
def confirm(
    action_id: uuid.UUID,
    payload: Confirmation,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Security(candidate_bearer),
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    business: BusinessService = Depends(get_business_service),
):
    candidate_id = identity.user.id
    throttle_client(db, request, settings, action="agent_confirm", limit=30, period_seconds=3600)
    db.expire_all()
    require_candidate(credentials, db)
    row = owned_action(db, action_id, candidate_id, lock=True)
    result = confirm_action(db, row, candidate_id, business)
    db.commit()
    return {"id": action_id, "status": "EXECUTED", "result": result}


@router.delete("/actions/{action_id}", status_code=204)
def cancel(
    action_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
):
    row = owned_action(db, action_id, identity.user.id, lock=True)
    if row.status == "EXECUTED":
        raise HTTPException(409, "Executed action cannot be cancelled here")
    row.status = "CANCELLED"
    db.commit()


@admin.get("/tools")
def list_tools(
    identity: StaffIdentity = Depends(reader),
    db: Session = Depends(get_db),
    business: BusinessService = Depends(get_business_service),
):
    return [
        {
            **configuration(db, name),
            "description": tool.description,
            "schema": tool.schema.model_json_schema(),
            "service_available": business.available if tool.source == "business" else True,
        }
        for name, tool in TOOLS.items()
    ]


@admin.patch("/tools/{name}")
def configure_tool(
    name: str,
    payload: ConfigPatch,
    identity: StaffIdentity = Depends(admin_only),
    db: Session = Depends(get_db),
):
    if name not in TOOLS:
        raise HTTPException(404, "Unknown predefined tool")
    if payload.allow_demo and not TOOLS[name].demo_capable:
        raise HTTPException(422, "Demo mode is forbidden for this tool")
    values = {
        "enabled": payload.enabled,
        "institutions": payload.institutions,
        "allow_demo": payload.allow_demo,
        "updated_at": datetime.now(timezone.utc),
        "updated_by": identity.user.id,
    }
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = (
        insert(AgentToolConfig)
        .values(tool=name, **values)
        .on_conflict_do_update(index_elements=[AgentToolConfig.tool], set_=values)
    )
    db.execute(stmt)
    db.commit()
    return configuration(db, name)
