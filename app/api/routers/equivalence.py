"""Candidate equivalence requests, private uploads and human-reviewed comparisons."""

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.candidates import CandidateIdentity, require_candidate
from app.core.config import Settings, get_settings
from app.core.security import StaffIdentity, require_roles, require_same_institution
from app.db.session import get_db
from app.models import (
    EquivalenceComparisonReport,
    EquivalenceDocument,
    EquivalenceRequest,
    EquivalenceSubject,
    Program,
    StaffRole,
)
from app.schemas.equivalence import (
    EquivalenceComparisonReportOut,
    EquivalenceDecision,
    EquivalenceDocumentCorrection,
    EquivalenceDocumentOut,
    EquivalenceInformationRequest,
    EquivalenceRequestCreate,
    EquivalenceRequestDetailOut,
    EquivalenceRequestOut,
    EquivalenceRequestPatch,
    EquivalenceSubjectCreate,
    EquivalenceSubjectOut,
    EquivalenceSubjectPatch,
)
from app.services.candidate_documents import (
    DocumentExtractionError,
    content_sha256,
    delete_candidate_file,
    extract_document,
    read_candidate_file,
    save_candidate_file,
)
from app.services.equivalence_comparison import compare_equivalence_request

candidate = APIRouter(
    prefix="/candidates/me/equivalence-requests",
    tags=["Dossiers d'équivalence du candidat"],
)
staff = APIRouter(
    prefix="/admin/equivalence-requests",
    tags=["Équivalences : revue académique"],
)
academic_reviewer = require_roles(
    StaffRole.PLATFORM_ADMIN, StaffRole.ACADEMIC_IIT, StaffRole.ACADEMIC_ISB
)
EDITABLE_REQUEST_STATUSES = {"DRAFT", "INFO_REQUESTED"}


def _published_engineering_program(db: Session, program_id: uuid.UUID) -> Program:
    program = db.get(Program, program_id)
    if program is None or program.status != "PUBLISHED" or program.level != "ENGINEERING":
        raise HTTPException(status_code=404, detail="Published engineering programme not found")
    return program


def _candidate_request(
    db: Session,
    candidate_id: uuid.UUID,
    request_id: uuid.UUID,
    *,
    for_update: bool = False,
) -> EquivalenceRequest:
    statement = select(EquivalenceRequest).where(
        EquivalenceRequest.id == request_id,
        EquivalenceRequest.candidate_id == candidate_id,
    )
    if for_update:
        statement = statement.with_for_update()
    request = db.scalar(statement)
    if request is None:
        raise HTTPException(status_code=404, detail="Equivalence request not found")
    return request


def _editable(request: EquivalenceRequest) -> None:
    if request.status not in EDITABLE_REQUEST_STATUSES:
        raise HTTPException(
            status_code=409, detail="This equivalence request cannot be edited in its current state"
        )


def _detail(db: Session, request: EquivalenceRequest) -> dict:
    documents = db.scalars(
        select(EquivalenceDocument)
        .where(EquivalenceDocument.equivalence_request_id == request.id)
        .order_by(EquivalenceDocument.created_at, EquivalenceDocument.id)
    ).all()
    subjects = db.scalars(
        select(EquivalenceSubject)
        .where(EquivalenceSubject.equivalence_request_id == request.id)
        .order_by(EquivalenceSubject.position, EquivalenceSubject.id)
    ).all()
    report = db.scalar(
        select(EquivalenceComparisonReport).where(
            EquivalenceComparisonReport.equivalence_request_id == request.id
        )
    )
    return {
        "request": request,
        "documents": documents,
        "subjects": subjects,
        "report": report,
    }


def _staff_request(
    db: Session, identity: StaffIdentity, request_id: uuid.UUID, *, for_update: bool = False
) -> EquivalenceRequest:
    statement = select(EquivalenceRequest).where(EquivalenceRequest.id == request_id)
    if for_update:
        statement = statement.with_for_update()
    request = db.scalar(statement)
    if request is None:
        raise HTTPException(status_code=404, detail="Equivalence request not found")
    program = db.get(Program, request.target_program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Equivalence request not found")
    require_same_institution(identity, program.institution_id)
    return request


def _commit_conflict(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail=detail) from exc


@candidate.post("", response_model=EquivalenceRequestOut, status_code=201)
def create_request(
    payload: EquivalenceRequestCreate,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceRequest:
    _published_engineering_program(db, payload.target_program_id)
    request = EquivalenceRequest(
        candidate_id=identity.user.id,
        target_program_id=payload.target_program_id,
        origin_diploma=payload.origin_diploma,
        origin_institution=payload.origin_institution,
        origin_country=payload.origin_country,
        status="DRAFT",
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


@candidate.get("", response_model=list[EquivalenceRequestOut])
def list_requests(
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> list[EquivalenceRequest]:
    return list(
        db.scalars(
            select(EquivalenceRequest)
            .where(EquivalenceRequest.candidate_id == identity.user.id)
            .order_by(EquivalenceRequest.created_at.desc(), EquivalenceRequest.id)
            .limit(100)
        )
    )


@candidate.get("/{request_id}", response_model=EquivalenceRequestDetailOut)
def get_request(
    request_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> dict:
    request = _candidate_request(db, identity.user.id, request_id)
    return _detail(db, request)


@candidate.patch("/{request_id}", response_model=EquivalenceRequestOut)
def patch_request(
    request_id: uuid.UUID,
    payload: EquivalenceRequestPatch,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceRequest:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one field must be provided")
    if "target_program_id" in changes:
        if changes["target_program_id"] is None:
            raise HTTPException(status_code=422, detail="Target programme cannot be null")
        _published_engineering_program(db, changes["target_program_id"])
    for field, value in changes.items():
        if value is None and field in {"origin_diploma", "origin_institution"}:
            raise HTTPException(status_code=422, detail=f"{field} cannot be null")
        setattr(request, field, value)
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return request


@candidate.post(
    "/{request_id}/documents",
    response_model=EquivalenceDocumentOut,
    status_code=201,
)
async def upload_document(
    request_id: uuid.UUID,
    document_type: Literal["TRANSCRIPT", "COURSE_DESCRIPTION"] = Form(),
    file: UploadFile = File(),
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EquivalenceDocument:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    content = await file.read(settings.candidate_document_max_bytes + 1)
    if not content:
        raise HTTPException(status_code=422, detail="The uploaded document is empty")
    if len(content) > settings.candidate_document_max_bytes:
        raise HTTPException(status_code=413, detail="The uploaded document exceeds the size limit")
    filename = Path((file.filename or "").replace("\\", "/")).name
    filename = "".join(char for char in filename if char.isprintable())[:255]
    if not filename:
        raise HTTPException(status_code=422, detail="A valid filename is required")
    try:
        extracted = extract_document(filename, content)
    except DocumentExtractionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    sha256 = content_sha256(content)
    duplicate = db.scalar(
        select(EquivalenceDocument.id).where(
            EquivalenceDocument.equivalence_request_id == request.id,
            EquivalenceDocument.sha256 == sha256,
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="This document is already attached")
    try:
        storage_key = save_candidate_file(
            settings.candidate_documents_dir, request.id, extracted.extension, content
        )
    except OSError as exc:
        raise HTTPException(
            status_code=503, detail="Candidate document storage is unavailable"
        ) from exc
    document = EquivalenceDocument(
        equivalence_request_id=request.id,
        document_type=document_type,
        original_filename=filename,
        content_type=extracted.content_type,
        storage_key=storage_key,
        size_bytes=len(content),
        sha256=sha256,
        extracted_text=extracted.text,
        extraction_status=extracted.status,
        extraction_error=extracted.error,
    )
    db.add(document)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        delete_candidate_file(settings.candidate_documents_dir, storage_key)
        raise HTTPException(status_code=409, detail="This document is already attached") from exc
    db.refresh(document)
    return document


@candidate.patch(
    "/{request_id}/documents/{document_id}",
    response_model=EquivalenceDocumentOut,
)
def correct_document_text(
    request_id: uuid.UUID,
    document_id: uuid.UUID,
    payload: EquivalenceDocumentCorrection,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceDocument:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    document = db.get(EquivalenceDocument, document_id)
    if document is None or document.equivalence_request_id != request.id:
        raise HTTPException(status_code=404, detail="Equivalence document not found")
    document.corrected_text = payload.corrected_text.strip() if payload.corrected_text else None
    db.commit()
    db.refresh(document)
    return document


@candidate.post(
    "/{request_id}/documents/{document_id}/retry-extraction",
    response_model=EquivalenceDocumentOut,
)
def retry_document_extraction(
    request_id: uuid.UUID,
    document_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EquivalenceDocument:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    document = db.get(EquivalenceDocument, document_id)
    if document is None or document.equivalence_request_id != request.id:
        raise HTTPException(status_code=404, detail="Equivalence document not found")
    try:
        content = read_candidate_file(
            settings.candidate_documents_dir,
            document.storage_key,
            settings.candidate_document_max_bytes,
        )
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Stored document is unavailable") from exc
    extracted = extract_document(document.original_filename, content)
    document.extracted_text = extracted.text
    document.extraction_status = extracted.status
    document.extraction_error = extracted.error
    db.commit()
    db.refresh(document)
    return document


@candidate.delete("/{request_id}/documents/{document_id}", status_code=204)
def delete_document(
    request_id: uuid.UUID,
    document_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Response:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    document = db.get(EquivalenceDocument, document_id)
    if document is None or document.equivalence_request_id != request.id:
        raise HTTPException(status_code=404, detail="Equivalence document not found")
    storage_key = document.storage_key
    db.delete(document)
    db.commit()
    delete_candidate_file(settings.candidate_documents_dir, storage_key)
    return Response(status_code=204)


@candidate.post(
    "/{request_id}/subjects",
    response_model=EquivalenceSubjectOut,
    status_code=201,
)
def add_subject(
    request_id: uuid.UUID,
    payload: EquivalenceSubjectCreate,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceSubject:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    if payload.source_document_id is not None:
        source = db.get(EquivalenceDocument, payload.source_document_id)
        if source is None or source.equivalence_request_id != request.id:
            raise HTTPException(status_code=404, detail="Equivalence document not found")
    subject = EquivalenceSubject(
        equivalence_request_id=request.id, **payload.model_dump(mode="python")
    )
    db.add(subject)
    _commit_conflict(db, "A subject already exists at this position")
    db.refresh(subject)
    return subject


@candidate.patch(
    "/{request_id}/subjects/{subject_id}",
    response_model=EquivalenceSubjectOut,
)
def patch_subject(
    request_id: uuid.UUID,
    subject_id: uuid.UUID,
    payload: EquivalenceSubjectPatch,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceSubject:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    subject = db.get(EquivalenceSubject, subject_id)
    if subject is None or subject.equivalence_request_id != request.id:
        raise HTTPException(status_code=404, detail="Equivalence subject not found")
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="At least one field must be provided")
    if "title" in changes and changes["title"] is None:
        raise HTTPException(status_code=422, detail="Title cannot be null")
    for field, value in changes.items():
        setattr(subject, field, value)
    subject.updated_at = datetime.now(timezone.utc)
    _commit_conflict(db, "A subject already exists at this position")
    db.refresh(subject)
    return subject


@candidate.delete("/{request_id}/subjects/{subject_id}", status_code=204)
def delete_subject(
    request_id: uuid.UUID,
    subject_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> Response:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    _editable(request)
    subject = db.get(EquivalenceSubject, subject_id)
    if subject is None or subject.equivalence_request_id != request.id:
        raise HTTPException(status_code=404, detail="Equivalence subject not found")
    db.delete(subject)
    db.commit()
    return Response(status_code=204)


@candidate.post("/{request_id}/submit", response_model=EquivalenceRequestOut)
def submit_request(
    request_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> EquivalenceRequest:
    request = _candidate_request(db, identity.user.id, request_id, for_update=True)
    if request.status not in EDITABLE_REQUEST_STATUSES:
        raise HTTPException(
            status_code=409, detail="Only a draft or requested-information case can be submitted"
        )
    documents = list(
        db.scalars(
            select(EquivalenceDocument).where(
                EquivalenceDocument.equivalence_request_id == request.id
            )
        )
    )
    if not documents or any(
        doc.extraction_status == "FAILED" and not (doc.corrected_text or "").strip()
        for doc in documents
    ):
        raise HTTPException(
            status_code=422, detail="Attach documents and resolve failed text extraction first"
        )
    if not db.scalar(
        select(EquivalenceSubject.id)
        .where(EquivalenceSubject.equivalence_request_id == request.id)
        .limit(1)
    ):
        raise HTTPException(status_code=422, detail="Add at least one corrected subject")
    _published_engineering_program(db, request.target_program_id)
    request.status = "SUBMITTED"
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return request


@staff.get("", response_model=list[EquivalenceRequestOut])
def list_staff_requests(
    status_filter: str | None = Query(default=None, alias="status"),
    identity: StaffIdentity = Depends(academic_reviewer),
    db: Session = Depends(get_db),
) -> list[EquivalenceRequest]:
    statement = select(EquivalenceRequest).join(
        Program, Program.id == EquivalenceRequest.target_program_id
    )
    if identity.user.institution_id is not None:
        statement = statement.where(Program.institution_id == identity.user.institution_id)
    if status_filter is not None:
        if status_filter not in {
            "DRAFT",
            "SUBMITTED",
            "IN_REVIEW",
            "INFO_REQUESTED",
            "ACCEPTED",
            "REFUSED",
        }:
            raise HTTPException(status_code=422, detail="Invalid equivalence status")
        statement = statement.where(EquivalenceRequest.status == status_filter)
    statement = statement.order_by(EquivalenceRequest.created_at.desc()).limit(100)
    return list(db.scalars(statement))


@staff.get("/{request_id}", response_model=EquivalenceRequestDetailOut)
def get_staff_request(
    request_id: uuid.UUID,
    identity: StaffIdentity = Depends(academic_reviewer),
    db: Session = Depends(get_db),
) -> dict:
    request = _staff_request(db, identity, request_id)
    return _detail(db, request)


@staff.post("/{request_id}/compare", response_model=EquivalenceComparisonReportOut)
def create_comparison_report(
    request_id: uuid.UUID,
    identity: StaffIdentity = Depends(academic_reviewer),
    db: Session = Depends(get_db),
) -> EquivalenceComparisonReport:
    request = _staff_request(db, identity, request_id, for_update=True)
    if request.status not in {"SUBMITTED", "IN_REVIEW"}:
        raise HTTPException(status_code=409, detail="Only a submitted request can be compared")
    try:
        report = compare_equivalence_request(db, request)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    request.status = "IN_REVIEW"
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(report)
    return report


@staff.post("/{request_id}/request-information", response_model=EquivalenceRequestOut)
def request_information(
    request_id: uuid.UUID,
    payload: EquivalenceInformationRequest,
    identity: StaffIdentity = Depends(academic_reviewer),
    db: Session = Depends(get_db),
) -> EquivalenceRequest:
    request = _staff_request(db, identity, request_id, for_update=True)
    if request.status not in {"SUBMITTED", "IN_REVIEW"}:
        raise HTTPException(
            status_code=409, detail="Additional information cannot be requested now"
        )
    request.status = "INFO_REQUESTED"
    request.decision_note = payload.decision_note
    request.reviewed_by = identity.user.id
    request.reviewed_at = datetime.now(timezone.utc)
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return request


@staff.post("/{request_id}/decision", response_model=EquivalenceRequestOut)
def decide_equivalence(
    request_id: uuid.UUID,
    payload: EquivalenceDecision,
    identity: StaffIdentity = Depends(academic_reviewer),
    db: Session = Depends(get_db),
) -> EquivalenceRequest:
    request = _staff_request(db, identity, request_id, for_update=True)
    if request.status != "IN_REVIEW":
        raise HTTPException(
            status_code=409, detail="A reviewed comparison is required before decision"
        )
    request.status = payload.status
    request.decision_note = payload.decision_note
    request.reviewed_by = identity.user.id
    request.reviewed_at = datetime.now(timezone.utc)
    request.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(request)
    return request
