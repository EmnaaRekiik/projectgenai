"""SA-48: one ingestion job per change (add, update, delete), so the index can follow the documents.

Jobs are only recorded here. The worker (SA-49) executes them. Recording the same change twice does
not create a second active job.
"""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IngestionJob

ACTIVE = ("PENDING", "RUNNING")


def enqueue_job(db: Session, document_id: uuid.UUID, action: str,
                version_id: uuid.UUID | None = None) -> IngestionJob:
    """Add a PENDING job unless an identical one is already waiting or running. Does not commit."""
    stmt = select(IngestionJob).where(
        IngestionJob.document_id == document_id,
        IngestionJob.action == action,
        IngestionJob.status.in_(ACTIVE),
    )
    stmt = stmt.where(IngestionJob.document_version_id == version_id) if version_id else stmt.where(
        IngestionJob.document_version_id.is_(None))
    existing = db.scalars(stmt).first()
    if existing is not None:
        return existing
    job = IngestionJob(document_id=document_id, document_version_id=version_id, action=action, status="PENDING")
    db.add(job)
    db.flush()
    return job
