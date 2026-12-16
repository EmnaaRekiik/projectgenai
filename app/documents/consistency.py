"""SA-50: check that the search index matches the documents, and repair it through ordinary jobs.

What must always be true (docs/SPRINT2_CONTRAT.md, section 4):
* a published, non-deleted document has all the passages of its current version, each with an embedding;
* nothing else has passages: no draft, no withdrawn or deleted document, no old version.

`check_index` only reads. `repair_index` never edits the index itself: it records the same ADD / UPDATE /
DELETE jobs the worker already knows how to run safely, so a repair is also atomic and repeatable.
"""
import uuid
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.documents.jobs import ACTIVE, enqueue_job
from app.models import Document, DocumentChunk, DocumentVersion, IngestionJob

MISSING_PASSAGES = "MISSING_PASSAGES"
INCOMPLETE_EMBEDDINGS = "INCOMPLETE_EMBEDDINGS"
STALE_VERSION_PASSAGES = "STALE_VERSION_PASSAGES"
ORPHAN_PASSAGES = "ORPHAN_PASSAGES"


@dataclass
class Issue:
    kind: str
    document_id: uuid.UUID
    title: str
    detail: str
    repair_action: str  # the job that fixes it: ADD, UPDATE or DELETE
    version_id: uuid.UUID | None = None


@dataclass
class ConsistencyReport:
    checked_documents: int = 0
    published_documents: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def healthy(self) -> bool:
        return not self.issues


def check_index(db: Session, institution_id: uuid.UUID | None = None) -> ConsistencyReport:
    documents = select(Document)
    if institution_id is not None:
        documents = documents.where(Document.institution_id == institution_id)
    docs = {d.id: d for d in db.scalars(documents)}
    report = ConsistencyReport(checked_documents=len(docs))
    if not docs:
        return report

    # passages and embeddings per version
    stats = {row[0]: (row[1], row[2]) for row in db.execute(
        select(DocumentChunk.document_version_id, func.count(DocumentChunk.id), func.count(DocumentChunk.embedding))
        .group_by(DocumentChunk.document_version_id))}
    versions: dict[uuid.UUID, list[DocumentVersion]] = {}
    for version in db.scalars(select(DocumentVersion).where(DocumentVersion.document_id.in_(docs))):
        versions.setdefault(version.document_id, []).append(version)
    active = {(j.document_id, j.action) for j in db.scalars(
        select(IngestionJob).where(IngestionJob.status.in_(ACTIVE), IngestionJob.document_id.in_(docs)))}
    last_failure: dict[uuid.UUID, str] = {}
    for job in db.scalars(select(IngestionJob).where(IngestionJob.status == "FAILED", IngestionJob.document_id.in_(docs))
                          .order_by(IngestionJob.created_at)):
        last_failure[job.document_id] = job.error_message or "unknown error"

    for document_id, document in docs.items():
        live = document.status == "PUBLISHED" and document.deleted_at is None
        report.published_documents += live
        own = versions.get(document_id, [])
        current = next((v for v in own if v.is_current), None)
        waiting = {a for (d, a) in active if d == document_id}

        if not live:
            total = sum(stats.get(v.id, (0, 0))[0] for v in own)
            if total and "DELETE" not in waiting:
                report.issues.append(Issue(
                    ORPHAN_PASSAGES, document_id, document.title,
                    f"{total} passage(s) remain although the document is {'deleted' if document.deleted_at else document.status.lower()}",
                    "DELETE"))
            continue
        if current is None:
            continue
        passages, embedded = stats.get(current.id, (0, 0))
        if passages == 0 and not waiting & {"ADD", "UPDATE"}:
            why = f" (last failure: {last_failure[document_id]})" if document_id in last_failure else ""
            report.issues.append(Issue(MISSING_PASSAGES, document_id, document.title,
                                       f"Published but the current version has no passages{why}", "ADD", current.id))
        elif passages and embedded < passages and not waiting & {"ADD", "UPDATE"}:
            report.issues.append(Issue(INCOMPLETE_EMBEDDINGS, document_id, document.title,
                                       f"{passages - embedded} of {passages} passage(s) have no embedding", "ADD", current.id))
        stale = sum(stats.get(v.id, (0, 0))[0] for v in own if not v.is_current)
        if stale and "UPDATE" not in waiting:
            report.issues.append(Issue(STALE_VERSION_PASSAGES, document_id, document.title,
                                       f"{stale} passage(s) belong to an old version", "UPDATE", current.id))
    return report


def repair_index(db: Session, institution_id: uuid.UUID | None = None) -> list[IngestionJob]:
    """Record one job per problem found. Does not commit. Repeating it adds nothing new."""
    return [enqueue_job(db, issue.document_id, issue.repair_action, issue.version_id)
            for issue in check_index(db, institution_id).issues]
