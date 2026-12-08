"""Enforce one active preregistration per candidate and programme.

Revision ID: 0012_prereg_active_unique
Revises: 0011_payment_terms_validity
"""

import sqlalchemy as sa
from alembic import op

revision = "0012_prereg_active_unique"
down_revision = "0011_payment_terms_validity"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index(
        "uq_prereg_active_candidate_program",
        "preregistrations",
        ["candidate_id", "program_id"],
        unique=True,
        postgresql_where=sa.text("status NOT IN ('REJECTED','CANCELLED')"),
        sqlite_where=sa.text("status NOT IN ('REJECTED','CANCELLED')"),
    )


def downgrade():
    op.drop_index("uq_prereg_active_candidate_program", table_name="preregistrations")
