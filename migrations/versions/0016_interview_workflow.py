"""Programme question banks and structured interview responses.

Revision ID: 0016_interview_workflow
Revises: 0015_appointment_slots
"""

import sqlalchemy as sa
from alembic import op

revision = "0016_interview_workflow"
down_revision = "0015_appointment_slots"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "interview_questions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "program_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("programs.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("question_type", sa.String(12), nullable=False),
        sa.Column("difficulty", sa.String(8), nullable=False),
        sa.Column("competency", sa.String(120), nullable=False),
        sa.Column("evaluation_criteria", sa.Text(), nullable=False),
        sa.Column("points", sa.Numeric(6, 2), nullable=False),
        sa.Column("options", sa.JSON()),
        sa.Column("answer_key", sa.String(24)),
        sa.Column("reference_answer", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "created_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_users.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "question_type IN ('OBJECTIVE','FREE_TEXT')",
            name="ck_interview_question_type",
        ),
        sa.CheckConstraint(
            "difficulty IN ('EASY','MEDIUM','HARD')",
            name="ck_interview_question_difficulty",
        ),
        sa.CheckConstraint("points > 0", name="ck_interview_question_points"),
        sa.CheckConstraint(
            "(question_type = 'OBJECTIVE' AND options IS NOT NULL AND answer_key IS NOT NULL) "
            "OR (question_type = 'FREE_TEXT' AND answer_key IS NULL)",
            name="ck_interview_question_answer_kind",
        ),
    )
    op.create_index(
        "ix_interview_question_program_active",
        "interview_questions",
        ["program_id", "is_active", "difficulty"],
    )

    op.create_table(
        "interview_answers",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "interview_result_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("interview_results.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("interview_questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("answer_text", sa.Text()),
        sa.Column("auto_score", sa.Numeric(6, 2)),
        sa.Column("human_score", sa.Numeric(6, 2)),
        sa.Column("human_review_required", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("reviewer_note", sa.Text()),
        sa.Column(
            "reviewed_by",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_users.id", ondelete="SET NULL"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("answered_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("position >= 1", name="ck_interview_answer_position"),
        sa.CheckConstraint(
            "auto_score IS NULL OR auto_score >= 0",
            name="ck_interview_answer_auto_score",
        ),
        sa.CheckConstraint(
            "human_score IS NULL OR human_score >= 0",
            name="ck_interview_answer_human_score",
        ),
        sa.UniqueConstraint(
            "interview_result_id", "question_id", name="uq_interview_answer_question"
        ),
        sa.UniqueConstraint("interview_result_id", "position", name="uq_interview_answer_position"),
    )
    op.create_index(
        "ix_interview_answer_result_position",
        "interview_answers",
        ["interview_result_id", "position"],
    )


def downgrade():
    op.drop_index("ix_interview_answer_result_position", table_name="interview_answers")
    op.drop_table("interview_answers")
    op.drop_index("ix_interview_question_program_active", table_name="interview_questions")
    op.drop_table("interview_questions")
