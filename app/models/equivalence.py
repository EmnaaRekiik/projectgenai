"""Private candidate documents and comparison evidence for equivalence requests."""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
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


class EquivalenceDocument(Base):
    __tablename__ = "equivalence_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('TRANSCRIPT','COURSE_DESCRIPTION')",
            name="ck_equivalence_document_type",
        ),
        CheckConstraint(
            "extraction_status IN ('SUCCEEDED','INCOMPLETE','FAILED')",
            name="ck_equivalence_extraction_status",
        ),
        CheckConstraint("size_bytes > 0", name="ck_equivalence_document_size"),
        UniqueConstraint("equivalence_request_id", "sha256", name="uq_equivalence_document_hash"),
        UniqueConstraint("storage_key", name="uq_equivalence_document_storage_key"),
        Index("ix_equivalence_document_request", "equivalence_request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    equivalence_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), nullable=False
    )
    document_type: Mapped[str] = mapped_column(String(24), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    extracted_text: Mapped[str | None] = mapped_column(Text)
    corrected_text: Mapped[str | None] = mapped_column(Text)
    extraction_status: Mapped[str] = mapped_column(String(12), nullable=False)
    extraction_error: Mapped[str | None] = mapped_column(String(240))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EquivalenceSubject(Base):
    __tablename__ = "equivalence_subjects"
    __table_args__ = (
        CheckConstraint("position >= 1", name="ck_equivalence_subject_position"),
        CheckConstraint("credits IS NULL OR credits >= 0", name="ck_equivalence_subject_credits"),
        CheckConstraint(
            "contact_hours IS NULL OR contact_hours >= 0",
            name="ck_equivalence_subject_hours",
        ),
        UniqueConstraint("equivalence_request_id", "position", name="uq_equivalence_subject_order"),
        Index("ix_equivalence_subject_request", "equivalence_request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    equivalence_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), nullable=False
    )
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("equivalence_documents.id", ondelete="SET NULL")
    )
    position: Mapped[int] = mapped_column(nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    credits: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    contact_hours: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    grade: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EquivalenceComparisonReport(Base):
    __tablename__ = "equivalence_comparison_reports"
    __table_args__ = (
        UniqueConstraint("equivalence_request_id", name="uq_equivalence_report_request"),
        CheckConstraint(
            "indicative_score >= 0 AND indicative_score <= 100",
            name="ck_equivalence_report_score",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    equivalence_request_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("equivalence_requests.id", ondelete="CASCADE"), nullable=False
    )
    algorithm_version: Mapped[str] = mapped_column(String(40), nullable=False)
    indicative_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    result: Mapped[dict] = mapped_column(JSON, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
