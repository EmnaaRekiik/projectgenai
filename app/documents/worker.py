"""SA-49: background worker that keeps the search index in line with the documents.

It takes `ingestion_jobs` one at a time and calls the indexing functions of app/rag/indexing.py.

Rules the worker keeps (docs/SPRINT2_CONTRAT.md):
* **One transaction per job.** The passages, the version switch and the job's final state are
  committed together, so a failure never leaves the index half-modified.
* **The document's real state decides.** A job is only a hint: before acting, the worker checks that
  the document is still in the state the job assumed (an ADD for a document unpublished meanwhile
  is cancelled). The index therefore converges to what the staff last asked for, whatever the order.
* **Safe to repeat.** Running a job twice leaves the same passages (index_version is idempotent).
* **Crash recovery.** A claimed job holds a lease; if the worker dies, the lease expires and the job
  is taken again. Several workers can run: a claimed row is skipped by the others.
* **Failures.** An unreadable file fails at once (retrying cannot fix a scan); a temporary problem
  (embedding service down) is retried later, up to `max_attempts`, then marked FAILED with its reason.
"""
import logging
import signal
import socket
import threading
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_session_factory
from app.documents.extraction import ExtractionError, extract_blocks
from app.documents.storage import LocalFileStorage
from app.models import Document, DocumentVersion, IngestionJob
from app.rag.embeddings import Embedder, OllamaEmbedder
from app.rag.indexing import delete_document_passages, index_version, replace_version_passages

log = logging.getLogger("ingestion")
WORKER_ID = f"{socket.gethostname()}-{uuid.uuid4().hex[:6]}"


class JobCancelled(Exception):
    """The job no longer matches the document's state: nothing to do, not an error."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def claim_next_job(db: Session, settings: Settings, worker_id: str = WORKER_ID) -> IngestionJob | None:
    """Take the oldest job that is waiting, or whose worker disappeared. Commits the claim at once."""
    now = _now()
    while True:
        stmt = (
            select(IngestionJob)
            .where(or_(
                (IngestionJob.status == "PENDING") & (IngestionJob.scheduled_at <= now),
                (IngestionJob.status == "RUNNING") & (IngestionJob.locked_until < now),
            ))
            .order_by(IngestionJob.scheduled_at, IngestionJob.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)  # PostgreSQL: another worker's row is skipped, never shared
        )
        job = db.scalars(stmt).first()
        if job is None:
            db.rollback()
            return None
        if job.attempts >= job.max_attempts:  # it already crashed its worker the maximum number of times
            job.status, job.finished_at = "FAILED", now
            job.error_message = "The worker stopped before finishing, too many times"
            job.locked_by = job.locked_until = None
            db.commit()
            continue
        job.status, job.attempts = "RUNNING", job.attempts + 1
        job.locked_by, job.locked_until, job.started_at = worker_id, now + timedelta(seconds=settings.worker_lease_seconds), now
        db.commit()
        return job


def _read_blocks(version: DocumentVersion, storage: LocalFileStorage):
    path = storage.path_of(version.storage_path)
    if not path.is_file():
        raise ExtractionError("The stored file is missing")
    return extract_blocks(path.read_bytes(), version.mime_type).blocks


def _run(db: Session, job: IngestionJob, embedder: Embedder, storage: LocalFileStorage) -> str:
    document = db.get(Document, job.document_id)
    if document is None:
        raise JobCancelled("The document no longer exists")
    live = document.status == "PUBLISHED" and document.deleted_at is None

    if job.action == "DELETE":
        if live:
            raise JobCancelled("The document was published again: its passages must stay")
        return f"{delete_document_passages(db, document.id)} passage(s) removed"

    if not live:
        raise JobCancelled("The document is no longer published")
    version = db.get(DocumentVersion, job.document_version_id) if job.document_version_id else None
    if version is None or version.document_id != document.id:
        raise JobCancelled("The version no longer exists")
    newest = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document.id)
                       .order_by(DocumentVersion.version_number.desc()))
    if newest is not None and newest.version_number > version.version_number and not version.is_current:
        raise JobCancelled("A newer version exists")  # its own job will index it

    blocks = _read_blocks(version, storage)
    if job.action == "ADD":
        if not version.is_current:
            raise JobCancelled("The version is not the current one")
        return f"{index_version(db, embedder, version.id, blocks)} passage(s) written"

    # UPDATE: index the new version, drop the old passages and switch the current version in ONE transaction,
    # so a visitor always finds exactly one version, never none and never both.
    written = replace_version_passages(db, embedder, document.id, version.id, blocks)
    if not version.is_current:
        for other in db.scalars(select(DocumentVersion).where(
                DocumentVersion.document_id == document.id, DocumentVersion.is_current.is_(True))):
            other.is_current = False
        db.flush()  # unique index: only one current version per document
        version.is_current = True
    return f"{written} passage(s) written, version {version.version_number} is now current"


def _finish(db: Session, job_id: uuid.UUID, status: str, **values) -> None:
    db.execute(update(IngestionJob).where(IngestionJob.id == job_id).values(
        status=status, locked_by=None, locked_until=None, **values))
    db.commit()


def process_job(db: Session, job: IngestionJob, embedder: Embedder, storage: LocalFileStorage,
                settings: Settings) -> str:
    """Run a claimed job. Returns its final status: SUCCEEDED, CANCELLED, FAILED, or PENDING (retry later)."""
    job_id, action, attempts, maximum = job.id, job.action, job.attempts, job.max_attempts
    try:
        summary = _run(db, job, embedder, storage)
        db.execute(update(IngestionJob).where(IngestionJob.id == job_id).values(
            status="SUCCEEDED", locked_by=None, locked_until=None, finished_at=_now(), error_message=None))
        db.commit()  # passages + version switch + job state together
        log.info("job %s %s: %s", job_id, action, summary)
        return "SUCCEEDED"
    except JobCancelled as reason:
        db.rollback()
        _finish(db, job_id, "CANCELLED", finished_at=_now(), error_message=str(reason))
        log.info("job %s cancelled: %s", job_id, reason)
        return "CANCELLED"
    except ExtractionError as problem:  # retrying cannot make a scan readable
        db.rollback()
        _finish(db, job_id, "FAILED", finished_at=_now(), error_message=str(problem)[:1000])
        log.warning("job %s failed for good: %s", job_id, problem)
        return "FAILED"
    except Exception as problem:  # noqa: BLE001 - embedding service down, database hiccup...
        db.rollback()
        message = f"{type(problem).__name__}: {problem}"[:1000]
        if attempts >= maximum:
            _finish(db, job_id, "FAILED", finished_at=_now(), error_message=message)
            log.error("job %s failed after %s attempts: %s", job_id, attempts, message)
            return "FAILED"
        delay = settings.worker_retry_delay_seconds * attempts
        _finish(db, job_id, "PENDING", scheduled_at=_now() + timedelta(seconds=delay), error_message=message)
        log.warning("job %s will be retried in %ss: %s", job_id, delay, message)
        return "PENDING"


def run_pending(db: Session, embedder: Embedder, storage: LocalFileStorage, settings: Settings,
                limit: int = 100) -> int:
    """Process every job that is ready now. Returns how many were handled."""
    handled = 0
    while handled < limit:
        job = claim_next_job(db, settings)
        if job is None:
            break
        process_job(db, job, embedder, storage, settings)
        handled += 1
    return handled


def build_embedder(settings: Settings) -> Embedder:
    base = (settings.embedding_base_url or settings.llm_base_url or "").rstrip("/")
    base = base[:-3] if base.endswith("/v1") else base
    if not base:
        raise RuntimeError("Set EMBEDDING_BASE_URL (or LLM_BASE_URL) so the worker can compute embeddings")
    return OllamaEmbedder(base, settings.embedding_model, timeout_seconds=settings.embedding_timeout_seconds)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    settings = get_settings()
    embedder, storage = build_embedder(settings), LocalFileStorage(settings.document_storage_dir)
    factory = get_session_factory()
    log.info("Ingestion worker %s starting: poll every %ss", WORKER_ID, settings.worker_poll_seconds)
    while not stop.is_set():
        try:
            with factory() as db:
                if run_pending(db, embedder, storage, settings):
                    continue  # more may be waiting: look again before sleeping
        except Exception:  # noqa: BLE001 - never let one bad cycle stop the worker
            log.exception("Worker cycle failed; will retry")
        stop.wait(settings.worker_poll_seconds)
    log.info("Ingestion worker shut down")


if __name__ == "__main__":
    main()
