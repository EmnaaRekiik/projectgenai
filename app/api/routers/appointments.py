"""Staff-created appointment slots and atomic candidate bookings."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.candidates import CandidateIdentity, require_candidate
from app.core.security import StaffIdentity, require_roles, require_same_institution
from app.db.session import get_db
from app.models import (
    Appointment,
    AppointmentSlot,
    Institution,
    Preregistration,
    Program,
    StaffRole,
)
from app.schemas.appointment import (
    AppointmentBookingCreate,
    AppointmentOut,
    AppointmentSlotCreate,
    AppointmentSlotOut,
)

candidate = APIRouter(prefix="/candidates/me", tags=["Rendez-vous candidat"])
staff = APIRouter(prefix="/admin/appointment-slots", tags=["Créneaux de rendez-vous"])
staff_appointments = APIRouter(prefix="/admin/appointments", tags=["Rendez-vous candidat"])
slot_manager = require_roles(
    StaffRole.PLATFORM_ADMIN,
    StaffRole.INTERVIEW_MANAGER,
    StaffRole.ACADEMIC_IIT,
    StaffRole.ACADEMIC_ISB,
)
slot_reader = require_roles(
    StaffRole.PLATFORM_ADMIN,
    StaffRole.INTERVIEW_MANAGER,
    StaffRole.ACADEMIC_IIT,
    StaffRole.ACADEMIC_ISB,
    StaffRole.DIRECTION,
)


def _slot_for_staff(db: Session, identity: StaffIdentity, slot_id: uuid.UUID) -> AppointmentSlot:
    slot = db.get(AppointmentSlot, slot_id)
    if slot is None:
        raise HTTPException(status_code=404, detail="Appointment slot not found")
    if identity.user.role != StaffRole.INTERVIEW_MANAGER.value:
        require_same_institution(identity, slot.institution_id)
    return slot


@staff.post("", response_model=AppointmentSlotOut, status_code=201)
def create_slot(
    payload: AppointmentSlotCreate,
    identity: StaffIdentity = Depends(slot_manager),
    db: Session = Depends(get_db),
) -> AppointmentSlot:
    if db.get(Institution, payload.institution_id) is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    if identity.user.role != StaffRole.INTERVIEW_MANAGER.value:
        require_same_institution(identity, payload.institution_id)
    if payload.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Appointment slots must start in the future")
    slot = AppointmentSlot(
        institution_id=payload.institution_id,
        manager_id=identity.user.id,
        starts_at=payload.starts_at,
        ends_at=payload.ends_at,
        location_or_link=payload.location_or_link,
        status="AVAILABLE",
    )
    db.add(slot)
    db.commit()
    db.refresh(slot)
    return slot


@staff.get("", response_model=list[AppointmentSlotOut])
def list_staff_slots(
    institution_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    identity: StaffIdentity = Depends(slot_reader),
    db: Session = Depends(get_db),
) -> list[AppointmentSlot]:
    statement = select(AppointmentSlot)
    if identity.user.role not in {
        StaffRole.PLATFORM_ADMIN.value,
        StaffRole.DIRECTION.value,
        StaffRole.INTERVIEW_MANAGER.value,
    }:
        statement = statement.where(AppointmentSlot.institution_id == identity.user.institution_id)
    elif institution_id is not None:
        statement = statement.where(AppointmentSlot.institution_id == institution_id)
    if status_filter is not None:
        if status_filter not in {"AVAILABLE", "BOOKED", "CANCELLED"}:
            raise HTTPException(status_code=422, detail="Invalid appointment slot status")
        statement = statement.where(AppointmentSlot.status == status_filter)
    return list(
        db.scalars(statement.order_by(AppointmentSlot.starts_at, AppointmentSlot.id).limit(200))
    )


@staff.post("/{slot_id}/cancel", response_model=AppointmentSlotOut)
def cancel_slot(
    slot_id: uuid.UUID,
    identity: StaffIdentity = Depends(slot_manager),
    db: Session = Depends(get_db),
) -> AppointmentSlot:
    slot = _slot_for_staff(db, identity, slot_id)
    if slot.status != "AVAILABLE":
        raise HTTPException(status_code=409, detail="Only an available slot can be cancelled")
    now = datetime.now(timezone.utc)
    cancelled = db.execute(
        update(AppointmentSlot)
        .where(
            AppointmentSlot.id == slot.id,
            AppointmentSlot.status == "AVAILABLE",
        )
        .values(status="CANCELLED", updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if cancelled.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Only an available slot can be cancelled")
    slot.status = "CANCELLED"
    slot.updated_at = now
    db.commit()
    db.refresh(slot)
    return slot


@staff_appointments.get("", response_model=list[AppointmentOut])
def list_staff_appointments(
    institution_id: uuid.UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    identity: StaffIdentity = Depends(slot_reader),
    db: Session = Depends(get_db),
) -> list[Appointment]:
    statement = select(Appointment).join(AppointmentSlot, AppointmentSlot.id == Appointment.slot_id)
    if identity.user.role not in {
        StaffRole.PLATFORM_ADMIN.value,
        StaffRole.DIRECTION.value,
        StaffRole.INTERVIEW_MANAGER.value,
    }:
        statement = statement.where(AppointmentSlot.institution_id == identity.user.institution_id)
    elif institution_id is not None:
        statement = statement.where(AppointmentSlot.institution_id == institution_id)
    if status_filter is not None:
        if status_filter not in {"PROPOSED", "CONFIRMED", "RESCHEDULED", "CANCELLED", "COMPLETED"}:
            raise HTTPException(status_code=422, detail="Invalid appointment status")
        statement = statement.where(Appointment.status == status_filter)
    return list(db.scalars(statement.order_by(Appointment.starts_at, Appointment.id).limit(200)))


@candidate.get("/appointment-slots", response_model=list[AppointmentSlotOut])
def list_available_slots(
    institution_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
    identity: CandidateIdentity = Depends(require_candidate),
) -> list[AppointmentSlot]:
    statement = select(AppointmentSlot).where(
        AppointmentSlot.status == "AVAILABLE",
        AppointmentSlot.starts_at > datetime.now(timezone.utc),
    )
    if institution_id is not None:
        statement = statement.where(AppointmentSlot.institution_id == institution_id)
    return list(
        db.scalars(statement.order_by(AppointmentSlot.starts_at, AppointmentSlot.id).limit(100))
    )


@candidate.get("/appointments", response_model=list[AppointmentOut])
def list_candidate_appointments(
    db: Session = Depends(get_db),
    identity: CandidateIdentity = Depends(require_candidate),
) -> list[Appointment]:
    return list(
        db.scalars(
            select(Appointment)
            .where(Appointment.candidate_id == identity.user.id)
            .order_by(Appointment.starts_at.desc(), Appointment.id)
            .limit(100)
        )
    )


def book_slot_row(
    db: Session, candidate_id: uuid.UUID, payload: AppointmentBookingCreate
) -> Appointment:
    """Shared booking logic; caller owns commit and conflict handling."""
    if payload.preregistration_id is not None:
        preregistration = db.get(Preregistration, payload.preregistration_id)
        if (
            preregistration is None
            or preregistration.candidate_id != candidate_id
            or preregistration.status not in {"SUBMITTED", "COMPLETE", "VALIDATED"}
        ):
            raise HTTPException(status_code=404, detail="Eligible preregistration not found")
        program = db.get(Program, preregistration.program_id)
    else:
        preregistration = None
        program = None

    slot = db.get(AppointmentSlot, payload.slot_id)
    if slot is None:
        raise HTTPException(status_code=409, detail="Appointment slot is no longer available")
    if preregistration is not None and (
        program is None or program.institution_id != slot.institution_id
    ):
        raise HTTPException(
            status_code=422, detail="The preregistration does not match the appointment institution"
        )

    now = datetime.now(timezone.utc)
    claimed = db.execute(
        update(AppointmentSlot)
        .where(
            AppointmentSlot.id == payload.slot_id,
            AppointmentSlot.status == "AVAILABLE",
            AppointmentSlot.starts_at > now,
        )
        .values(status="BOOKED", updated_at=now)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        raise HTTPException(status_code=409, detail="Appointment slot is no longer available")
    slot.status = "BOOKED"
    slot.updated_at = now

    appointment = Appointment(
        slot_id=slot.id,
        candidate_id=candidate_id,
        preregistration_id=preregistration.id if preregistration else None,
        manager_id=slot.manager_id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        status="CONFIRMED",
        location_or_link=slot.location_or_link,
    )
    db.add(appointment)
    return appointment


@candidate.post("/appointments", response_model=AppointmentOut, status_code=201)
def book_slot(
    payload: AppointmentBookingCreate,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Appointment:
    try:
        appointment = book_slot_row(db, identity.user.id, payload)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Appointment slot was already booked") from exc
    db.refresh(appointment)
    return appointment


@candidate.post("/appointments/{appointment_id}/cancel", status_code=204)
def cancel_appointment(
    appointment_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Response:
    appointment = db.scalar(
        select(Appointment)
        .where(
            Appointment.id == appointment_id,
            Appointment.candidate_id == identity.user.id,
        )
        .with_for_update()
    )
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.status != "CONFIRMED":
        raise HTTPException(status_code=409, detail="Only a confirmed appointment can be cancelled")
    appointment.status = "CANCELLED"
    appointment.updated_at = datetime.now(timezone.utc)
    if appointment.slot_id is not None:
        now = datetime.now(timezone.utc)
        db.execute(
            update(AppointmentSlot)
            .where(
                AppointmentSlot.id == appointment.slot_id,
                AppointmentSlot.status == "BOOKED",
                AppointmentSlot.starts_at > now,
            )
            .values(status="AVAILABLE", updated_at=now)
            .execution_options(synchronize_session=False)
        )
    db.commit()
    return Response(status_code=204)
