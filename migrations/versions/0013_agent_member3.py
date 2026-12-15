"""Member 3: typed academic profile, tool policy and candidate confirmations."""

import sqlalchemy as sa
from alembic import op

revision = "0013_agent_member3"
down_revision = "0012_s1_stabilization"
branch_labels = None
depends_on = None

TOOLS = (
    "search_programmes",
    "get_programme_details",
    "get_admission_requirements",
    "get_tuition",
    "get_payment_terms",
    "orientation",
    "get_profile",
    "save_profile",
    "prepare_preregistration",
    "list_appointment_slots",
    "book_appointment",
)


def upgrade():
    for field, size in [
        ("diploma", 120),
        ("education_level", 120),
        ("field_of_study", 120),
        ("preferred_institution", 3),
        ("target_level", 15),
    ]:
        op.add_column("academic_profiles", sa.Column(field, sa.String(size), nullable=True))
    op.add_column("academic_profiles", sa.Column("budget_tnd", sa.Integer(), nullable=True))
    op.create_table(
        "agent_tool_config",
        sa.Column("tool", sa.String(64), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("institutions", sa.JSON(), nullable=False),
        sa.Column("allow_demo", sa.Boolean(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("updated_by", sa.Uuid(), sa.ForeignKey("staff_users.id", ondelete="SET NULL")),
    )
    # Seed known policy rows so confirmation can lock the policy row during execution.
    for i, name in enumerate(TOOLS):
        flag = "true" if i < 6 else "false"
        op.execute(
            f"INSERT INTO agent_tool_config (tool, enabled, institutions, allow_demo) VALUES ('{name}', true, '[\"IIT\",\"ISB\"]', {flag})"
        )
    op.create_table(
        "agent_actions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "candidate_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("tool", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING','EXECUTED','CANCELLED')", name="ck_agent_action_status"
        ),
    )
    op.create_index(
        "ix_agent_actions_candidate_expiry", "agent_actions", ["candidate_id", "expires_at"]
    )
    op.create_table(
        "agent_orientation_state",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "visitor_session_id",
            sa.Uuid(),
            sa.ForeignKey("visitor_sessions.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "candidate_conversation_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_conversations.id", ondelete="CASCADE"),
        ),
        sa.Column("demo", sa.Boolean(), nullable=False),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "(visitor_session_id IS NULL) <> (candidate_conversation_id IS NULL)",
            name="ck_agent_orientation_owner",
        ),
    )
    op.create_index(
        "uq_agent_orientation_visitor_scope",
        "agent_orientation_state",
        ["visitor_session_id", "demo"],
        unique=True,
    )
    op.create_index(
        "uq_agent_orientation_candidate_scope",
        "agent_orientation_state",
        ["candidate_conversation_id", "demo"],
        unique=True,
    )


def downgrade():
    op.drop_table("agent_orientation_state")
    op.drop_index("ix_agent_actions_candidate_expiry", table_name="agent_actions")
    op.drop_table("agent_actions")
    op.drop_table("agent_tool_config")
    for field in (
        "budget_tnd",
        "target_level",
        "preferred_institution",
        "field_of_study",
        "education_level",
        "diploma",
    ):
        op.drop_column("academic_profiles", field)
