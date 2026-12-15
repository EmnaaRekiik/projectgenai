"""Persistent agent configuration and explicit confirmation records."""

import uuid
from datetime import datetime

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AgentToolConfig(Base):
    __tablename__ = "agent_tool_config"
    tool: Mapped[str] = mapped_column(String(64), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False)
    institutions: Mapped[list] = mapped_column(JSON, nullable=False)
    allow_demo: Mapped[bool] = mapped_column(Boolean, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )


class AgentAction(Base):
    __tablename__ = "agent_actions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','EXECUTED','CANCELLED')", name="ck_agent_action_status"
        ),
        Index("ix_agent_actions_candidate_expiry", "candidate_id", "expires_at"),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    candidate_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_users.id", ondelete="CASCADE"), nullable=False
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("candidate_conversations.id", ondelete="CASCADE"), nullable=False
    )
    tool: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="PENDING")
    result: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentOrientationState(Base):
    """Conversation-scoped working profile, separate from confirmed academic records."""

    __tablename__ = "agent_orientation_state"
    __table_args__ = (
        CheckConstraint(
            "(visitor_session_id IS NULL) <> (candidate_conversation_id IS NULL)",
            name="ck_agent_orientation_owner",
        ),
        Index("uq_agent_orientation_visitor_scope", "visitor_session_id", "demo", unique=True),
        Index(
            "uq_agent_orientation_candidate_scope", "candidate_conversation_id", "demo", unique=True
        ),
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    visitor_session_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visitor_sessions.id", ondelete="CASCADE")
    )
    candidate_conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("candidate_conversations.id", ondelete="CASCADE")
    )
    demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data: Mapped[dict] = mapped_column(JSON, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
