"""Candidate-owned preregistration drafts and consented submissions."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.candidates import CandidateIdentity, require_candidate
from app.db.session import get_db
from app.models import Preregistration, Program
from app.schemas.preregistration import (
    PreregistrationCreate,
    PreregistrationOut,
    PreregistrationPatch,
    PreregistrationSubmit,
)

router = APIRouter(
    prefix="/candidates/me/preregistrations",
    tags=["Préinscriptions du candidat"],
)

EDITABLE_STATUSES = {"DRAFT"}
CANCELLABLE_STATUSES = {"DRAFT", "SUBMITTED", "COMPLETE"}


def _published_program(db: Session, program_id: uuid.UUID) -> Program:
    program = db.get(Program, program_id)
    if program is None or program.status != "PUBLISHED":
        raise HTTPException(status_code=404, detail="Published programme not found")
    return program


def _owned_preregistration(
    db: Session,
    candidate_id: uuid.UUID,
    preregistration_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> Preregistration:
    statement = select(Preregistration).where(
        Preregistration.id == preregistration_id,
        Preregistration.candidate_id == candidate_id,
    )
    if for_update:
        statement = statement.with_for_update()
    preregistration = db.scalar(statement)
    if preregistration is None:
        raise HTTPException(status_code=404, detail="Preregistration not found")
    return preregistration


def _commit_or_conflict(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=message) from exc


def create_preregistration_row(
    db: Session, candidate_id: uuid.UUID, program_id: uuid.UUID
) -> Preregistration:
    """Shared transaction-owned creation: caller commits or rolls back."""
    _published_program(db, program_id)
    row = Preregistration(candidate_id=candidate_id, program_id=program_id, status="DRAFT")
    db.add(row)
    return row


def mark_submitted(db: Session, preregistration: Preregistration, now: datetime) -> None:
    if preregistration.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft preregistrations can be submitted")
    _published_program(db, preregistration.program_id)
    preregistration.status = "SUBMITTED"
    preregistration.consent_given_at = now
    preregistration.submitted_at = now
    preregistration.updated_at = now


@router.post("", response_model=PreregistrationOut, status_code=status.HTTP_201_CREATED)
def create_preregistration(
    payload: PreregistrationCreate,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Preregistration:
    preregistration = create_preregistration_row(db, identity.user.id, payload.program_id)
    _commit_or_conflict(db, "An active preregistration already exists for this programme")
    db.refresh(preregistration)
    return preregistration


@router.get("", response_model=list[PreregistrationOut])
def list_preregistrations(
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> list[Preregistration]:
    return list(
        db.scalars(
            select(Preregistration)
            .where(Preregistration.candidate_id == identity.user.id)
            .order_by(Preregistration.created_at.desc(), Preregistration.id)
            .limit(100)
        )
    )


@router.get("/{preregistration_id}", response_model=PreregistrationOut)
def get_preregistration(
    preregistration_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Preregistration:
    return _owned_preregistration(db, identity.user.id, preregistration_id)


@router.patch("/{preregistration_id}", response_model=PreregistrationOut)
def update_preregistration(
    preregistration_id: uuid.UUID,
    payload: PreregistrationPatch,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Preregistration:
    preregistration = _owned_preregistration(
        db, identity.user.id, preregistration_id, for_update=True
    )
    if preregistration.status not in EDITABLE_STATUSES:
        raise HTTPException(status_code=409, detail="Only draft preregistrations can be edited")
    _published_program(db, payload.program_id)
    preregistration.program_id = payload.program_id
    preregistration.updated_at = datetime.now(timezone.utc)
    _commit_or_conflict(db, "An active preregistration already exists for this programme")
    db.refresh(preregistration)
    return preregistration


@router.post("/{preregistration_id}/submit", response_model=PreregistrationOut)
def submit_preregistration(
    preregistration_id: uuid.UUID,
    payload: PreregistrationSubmit,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Preregistration:
    preregistration = _owned_preregistration(
        db, identity.user.id, preregistration_id, for_update=True
    )
    mark_submitted(db, preregistration, datetime.now(timezone.utc))
    _commit_or_conflict(db, "An active preregistration already exists for this programme")
    db.refresh(preregistration)
    return preregistration


@router.post("/{preregistration_id}/cancel", response_model=PreregistrationOut)
def cancel_preregistration(
    preregistration_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Preregistration:
    preregistration = _owned_preregistration(
        db, identity.user.id, preregistration_id, for_update=True
    )
    if preregistration.status not in CANCELLABLE_STATUSES:
        raise HTTPException(
            status_code=409, detail="This preregistration can no longer be cancelled"
        )
    preregistration.status = "CANCELLED"
    preregistration.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(preregistration)
    return preregistration


@router.delete("/{preregistration_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_draft(
    preregistration_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Response:
    preregistration = _owned_preregistration(
        db, identity.user.id, preregistration_id, for_update=True
    )
    if preregistration.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft preregistrations can be deleted")
    db.delete(preregistration)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
