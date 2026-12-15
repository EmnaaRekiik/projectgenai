"""Sprint 1: isolate demo programmes and support authenticated chat leases.

Revision ID: 0012_s1_stabilization
Revises: 0011_payment_terms_validity
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_s1_stabilization"
down_revision = "0011_payment_terms_validity"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "programs", sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.execute(
        "UPDATE programs SET is_demo = true WHERE official_source_url LIKE 'https://demo.invalid%' OR (code LIKE 'DEMO-%' AND title LIKE '[DÉMO]%')"
    )
    op.add_column("candidate_conversations", sa.Column("chat_request_id", sa.Uuid(), nullable=True))
    op.add_column(
        "candidate_conversations",
        sa.Column("chat_lease_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade():
    # Refuse silent loss of the classification when demo data exists.
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM programs WHERE is_demo")):
        raise RuntimeError(
            "Remove or archive/export demonstration records before downgrading this revision."
        )
    op.drop_column("candidate_conversations", "chat_lease_until")
    op.drop_column("candidate_conversations", "chat_request_id")
    op.drop_column("programs", "is_demo")
