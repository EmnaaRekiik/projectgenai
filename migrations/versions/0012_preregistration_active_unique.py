"""Preserve the preregistration uniqueness index established in migration 0009.

Revision ID: 0012_prereg_active_unique
Revises: 0011_payment_terms_validity
"""

revision = "0012_prereg_active_unique"
down_revision = "0011_payment_terms_validity"
branch_labels = None
depends_on = None


def upgrade():
    # Migration 0009 already creates this index; keep this revision as a no-op
    # rather than attempting to create the same PostgreSQL relation twice.
    pass


def downgrade():
    # The index belongs to migration 0009 and must remain until that revision is downgraded.
    pass
