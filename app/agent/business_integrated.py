"""Bridge the agent confirmation transaction to the shared candidate business operations."""

import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.agent.business import BusinessService
from app.api.routers.appointments import book_slot_row, list_available_slots
from app.api.routers.preregistrations import create_preregistration_row, mark_submitted
from app.core.catalogue_policy import public_program_conditions
from app.models import AppointmentSlot, Program
from app.schemas.appointment import AppointmentBookingCreate, AppointmentOut
from app.schemas.preregistration import PreregistrationOut


class IntegratedBusinessService(BusinessService):
    available = True

    @staticmethod
    def programme(db, programme_id):
        program = db.scalar(
            select(Program).where(Program.id == programme_id, *public_program_conditions(False))
        )
        if program is None:
            raise HTTPException(409, "Programme no longer published or verified")
        return program

    def list_slots(self, db, *, candidate_id, programme_id):
        program = self.programme(db, programme_id)
        slots = list_available_slots(institution_id=program.institution_id, db=db, identity=None)
        return [
            dict(
                slot_id=str(s.id), starts_at=s.starts_at.isoformat(), ends_at=s.ends_at.isoformat()
            )
            for s in slots
        ]

    def preregister(self, db, *, candidate_id, programme_id, action_id, confirmed_at):
        # confirm_action locks the action row; business writes and action state commit together.
        self.programme(db, programme_id)
        try:
            with db.begin_nested():
                row = create_preregistration_row(db, candidate_id, programme_id)
                mark_submitted(db, row, confirmed_at)
                db.flush()
                db.refresh(row)
                result = PreregistrationOut.model_validate(row).model_dump(mode="json")
        except IntegrityError as exc:
            raise HTTPException(
                409, "An active preregistration already exists for this programme"
            ) from exc
        return result

    def reserve(self, db, *, candidate_id, programme_id, slot_id, action_id, confirmed_at):
        program = self.programme(db, programme_id)
        try:
            sid = uuid.UUID(str(slot_id))
        except ValueError as exc:
            raise HTTPException(422, "Invalid appointment slot") from exc
        slot = db.scalar(
            select(AppointmentSlot)
            .where(AppointmentSlot.id == sid)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if slot is None or slot.institution_id != program.institution_id:
            raise HTTPException(409, "Appointment slot is not available for this institution")
        try:
            with db.begin_nested():
                row = book_slot_row(db, candidate_id, AppointmentBookingCreate(slot_id=sid))
                db.flush()
                db.refresh(row)
                result = AppointmentOut.model_validate(row).model_dump(mode="json")
        except IntegrityError as exc:
            raise HTTPException(409, "Appointment slot was already booked") from exc
        return result
