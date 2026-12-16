"""SA-50: follow, retry and verify the processing that keeps the assistant up to date with the documents."""
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import StaffIdentity, require_catalogue_editor, require_catalogue_reader
from app.db.session import get_db
from app.documents.consistency import check_index, repair_index
from app.models import Document, IngestionJob, StaffRole
from app.schemas.document import ConsistencyReportOut, IngestionJobOut, RepairOut

router = APIRouter(prefix="/admin/ingestion", tags=["Traitement des documents"])
WIDE_ROLES = {StaffRole.PLATFORM_ADMIN.value, StaffRole.DIRECTION.value}


def _scope(identity: StaffIdentity) -> uuid.UUID | None:
    return None if identity.user.role in WIDE_ROLES else identity.user.institution_id


def _job_or_404(db: Session, identity: StaffIdentity, job_id: uuid.UUID) -> IngestionJob:
    job = db.get(IngestionJob, job_id)
    document = db.get(Document, job.document_id) if job else None
    scope = _scope(identity)
    if job is None or document is None or (scope is not None and document.institution_id != scope):
        raise HTTPException(status_code=404, detail="Job not found")  # same answer for "other institution"
    return job


@router.get("/jobs", response_model=list[IngestionJobOut], summary="List processing jobs (failed ones by default)")
def list_jobs(status_filter: str = Query(default="FAILED", alias="status", pattern="^(PENDING|RUNNING|SUCCEEDED|FAILED|CANCELLED)$"),
              limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db),
              identity: StaffIdentity = Depends(require_catalogue_reader)) -> list[IngestionJob]:
    stmt = select(IngestionJob).join(Document, Document.id == IngestionJob.document_id).where(IngestionJob.status == status_filter)
    scope = _scope(identity)
    if scope is not None:
        stmt = stmt.where(Document.institution_id == scope)
    return list(db.scalars(stmt.order_by(IngestionJob.created_at.desc(), IngestionJob.id).limit(limit)))


@router.post("/jobs/{job_id}/retry", response_model=IngestionJobOut, summary="Retry a failed job")
def retry_job(job_id: uuid.UUID, db: Session = Depends(get_db),
              identity: StaffIdentity = Depends(require_catalogue_editor)) -> IngestionJob:
    """The same job is put back in the queue (no second row), so a retry can never create a duplicate."""
    job = _job_or_404(db, identity, job_id)
    if job.status != "FAILED":
        raise HTTPException(status_code=409, detail=f"Only a failed job can be retried (this one is {job.status})")
    job.status, job.attempts, job.error_message = "PENDING", 0, None
    job.scheduled_at, job.finished_at, job.locked_by, job.locked_until = datetime.now(timezone.utc), None, None, None
    try:
        db.commit()
    except IntegrityError as exc:  # an identical job is already waiting or running
        db.rollback()
        raise HTTPException(status_code=409, detail="The same job is already waiting or running") from exc
    return job


@router.get("/consistency", response_model=ConsistencyReportOut, summary="Compare published documents with the search index")
def consistency(db: Session = Depends(get_db), identity: StaffIdentity = Depends(require_catalogue_reader)) -> ConsistencyReportOut:
    report = check_index(db, _scope(identity))
    return ConsistencyReportOut(healthy=report.healthy, checked_documents=report.checked_documents,
                                published_documents=report.published_documents,
                                issues=[i.__dict__ for i in report.issues])


@router.post("/repair", response_model=RepairOut, summary="Queue the jobs that fix every inconsistency found")
def repair(db: Session = Depends(get_db), identity: StaffIdentity = Depends(require_catalogue_editor)) -> RepairOut:
    jobs = repair_index(db, _scope(identity))
    db.commit()  # the worker then does the actual work, with its usual guarantees
    return RepairOut(jobs_recorded=len(jobs), jobs=jobs)
