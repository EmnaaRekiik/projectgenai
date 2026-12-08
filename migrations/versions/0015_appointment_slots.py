"""Staff-managed availability slots and single-booking references.

Revision ID: 0015_appointment_slots
Revises: 0014_equiv_uploads
"""

import sqlalchemy as sa
from alembic import op

revision = "0015_appointment_slots"
down_revision = "0014_equiv_uploads"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "appointment_slots",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column(
            "institution_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("institutions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "manager_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("staff_users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("location_or_link", sa.String(500)),
        sa.Column("status", sa.String(12), nullable=False, server_default="AVAILABLE"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('AVAILABLE','BOOKED','CANCELLED')",
            name="ck_appointment_slot_status",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="ck_appointment_slot_time_order"),
    )
    op.create_index(
        "ix_appointment_slot_availability",
        "appointment_slots",
        ["institution_id", "status", "starts_at"],
    )
    op.add_column("appointments", sa.Column("slot_id", sa.Uuid(as_uuid=True)))
    op.create_foreign_key(
        "fk_appointments_slot_id_appointment_slots",
        "appointments",
        "appointment_slots",
        ["slot_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "uq_appointment_active_slot",
        "appointments",
        ["slot_id"],
        unique=True,
        postgresql_where=sa.text("slot_id IS NOT NULL AND status != 'CANCELLED'"),
        sqlite_where=sa.text("slot_id IS NOT NULL AND status != 'CANCELLED'"),
    )


def downgrade():
    op.drop_index("uq_appointment_active_slot", table_name="appointments")
    op.drop_constraint(
        "fk_appointments_slot_id_appointment_slots", "appointments", type_="foreignkey"
    )
    op.drop_column("appointments", "slot_id")
    op.drop_index("ix_appointment_slot_availability", table_name="appointment_slots")
    op.drop_table("appointment_slots")
