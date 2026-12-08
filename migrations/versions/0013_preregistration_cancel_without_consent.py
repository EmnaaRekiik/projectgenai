"""Allow candidates to cancel an unsubmitted preregistration draft.

Revision ID: 0013_prereg_cancel_consent
Revises: 0012_prereg_active_unique
"""

from alembic import op

revision = "0013_prereg_cancel_consent"
down_revision = "0012_prereg_active_unique"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint(
        "ck_prereg_consent_required",
        "preregistrations",
        type_="check",
    )
    op.create_check_constraint(
        "ck_prereg_consent_required",
        "preregistrations",
        "status IN ('DRAFT','CANCELLED') OR consent_given_at IS NOT NULL",
    )


def downgrade():
    op.drop_constraint(
        "ck_prereg_consent_required",
        "preregistrations",
        type_="check",
    )
    op.create_check_constraint(
        "ck_prereg_consent_required",
        "preregistrations",
        "status = 'DRAFT' OR consent_given_at IS NOT NULL",
    )
