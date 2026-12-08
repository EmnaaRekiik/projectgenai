"""Programme-specific interview question bank and candidate response snapshots."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class InterviewQuestion(Base):
    __tablename__ = "interview_questions"
    __table_args__ = (
        CheckConstraint(
            "question_type IN ('OBJECTIVE','FREE_TEXT')",
            name="ck_interview_question_type",
        ),
        CheckConstraint(
            "difficulty IN ('EASY','MEDIUM','HARD')",
            name="ck_interview_question_difficulty",
        ),
        CheckConstraint("points > 0", name="ck_interview_question_points"),
        CheckConstraint(
            "(question_type = 'OBJECTIVE' AND options IS NOT NULL AND answer_key IS NOT NULL) "
            "OR (question_type = 'FREE_TEXT' AND answer_key IS NULL)",
            name="ck_interview_question_answer_kind",
        ),
        Index("ix_interview_question_program_active", "program_id", "is_active", "difficulty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    program_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("programs.id", ondelete="RESTRICT"), nullable=False
    )
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    question_type: Mapped[str] = mapped_column(String(12), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(8), nullable=False)
    competency: Mapped[str] = mapped_column(String(120), nullable=False)
    evaluation_criteria: Mapped[str] = mapped_column(Text, nullable=False)
    points: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    options: Mapped[list[dict] | None] = mapped_column(JSON)
    answer_key: Mapped[str | None] = mapped_column(String(24))
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class InterviewAnswer(Base):
    __tablename__ = "interview_answers"
    __table_args__ = (
        CheckConstraint("position >= 1", name="ck_interview_answer_position"),
        CheckConstraint(
            "auto_score IS NULL OR auto_score >= 0",
            name="ck_interview_answer_auto_score",
        ),
        CheckConstraint(
            "human_score IS NULL OR human_score >= 0",
            name="ck_interview_answer_human_score",
        ),
        UniqueConstraint("interview_result_id", "question_id", name="uq_interview_answer_question"),
        UniqueConstraint("interview_result_id", "position", name="uq_interview_answer_position"),
        Index("ix_interview_answer_result_position", "interview_result_id", "position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    interview_result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_results.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("interview_questions.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(nullable=False)
    answer_text: Mapped[str | None] = mapped_column(Text)
    auto_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    human_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    human_review_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("staff_users.id", ondelete="SET NULL")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
