"""Candidate equivalence documents, corrected subjects and comparison reports.

Revision ID: 0014_equiv_uploads
Revises: 0013_prereg_cancel_consent
"""

import sqlalchemy as sa
from alembic import op

revision = "0014_equiv_uploads"
down_revision = "0013_prereg_cancel_consent"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "equivalence_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "equivalence_request_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("equivalence_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("document_type", sa.String(24), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("storage_key", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("extracted_text", sa.Text()),
        sa.Column("corrected_text", sa.Text()),
        sa.Column("extraction_status", sa.String(12), nullable=False),
        sa.Column("extraction_error", sa.String(240)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "document_type IN ('TRANSCRIPT','COURSE_DESCRIPTION')",
            name="ck_equivalence_document_type",
        ),
        sa.CheckConstraint(
            "extraction_status IN ('SUCCEEDED','INCOMPLETE','FAILED')",
            name="ck_equivalence_extraction_status",
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_equivalence_document_size"),
        sa.UniqueConstraint(
            "equivalence_request_id", "sha256", name="uq_equivalence_document_hash"
        ),
        sa.UniqueConstraint("storage_key", name="uq_equivalence_document_storage_key"),
    )
    op.create_index(
        "ix_equivalence_document_request", "equivalence_documents", ["equivalence_request_id"]
    )

    op.create_table(
        "equivalence_subjects",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "equivalence_request_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("equivalence_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_document_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("equivalence_documents.id", ondelete="SET NULL"),
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(180), nullable=False),
        sa.Column("description", sa.Text()),
        sa.Column("credits", sa.Numeric(7, 2)),
        sa.Column("contact_hours", sa.Numeric(7, 2)),
        sa.Column("grade", sa.String(40)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("position >= 1", name="ck_equivalence_subject_position"),
        sa.CheckConstraint(
            "credits IS NULL OR credits >= 0", name="ck_equivalence_subject_credits"
        ),
        sa.CheckConstraint(
            "contact_hours IS NULL OR contact_hours >= 0", name="ck_equivalence_subject_hours"
        ),
        sa.UniqueConstraint(
            "equivalence_request_id", "position", name="uq_equivalence_subject_order"
        ),
    )
    op.create_index(
        "ix_equivalence_subject_request", "equivalence_subjects", ["equivalence_request_id"]
    )

    op.create_table(
        "equivalence_comparison_reports",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "equivalence_request_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("equivalence_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("algorithm_version", sa.String(40), nullable=False),
        sa.Column("indicative_score", sa.Numeric(5, 2), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "indicative_score >= 0 AND indicative_score <= 100",
            name="ck_equivalence_report_score",
        ),
        sa.UniqueConstraint("equivalence_request_id", name="uq_equivalence_report_request"),
    )


def downgrade():
    op.drop_table("equivalence_comparison_reports")
    op.drop_index("ix_equivalence_subject_request", table_name="equivalence_subjects")
    op.drop_table("equivalence_subjects")
    op.drop_index("ix_equivalence_document_request", table_name="equivalence_documents")
    op.drop_table("equivalence_documents")
