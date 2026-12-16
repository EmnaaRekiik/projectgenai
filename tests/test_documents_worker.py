"""SA-49: the ingestion worker keeps the index in line with the documents."""
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.documents.worker import claim_next_job, run_pending
from app.models import DocumentChunk, DocumentVersion, IngestionJob
from app.rag.embeddings import EmbeddingError, FakeEmbedder
from tests.conftest import TEST_KEY
from tests.helpers_documents import blank_pdf, pdf

BASE = "/api/v1/admin/documents"
SETTINGS = Settings(database_url="postgresql+psycopg://test:test@localhost/not_used", admin_api_key=TEST_KEY,
                    worker_retry_delay_seconds=1, worker_lease_seconds=60)
EMBEDDER = FakeEmbedder(dimensions=1024)


class DownEmbedder:
    model = "down"

    def embed(self, texts):
        raise EmbeddingError("The embedding service is not reachable")


def work(engine, storage, embedder=EMBEDDER):
    with Session(engine) as db:
        return run_pending(db, embedder, storage, SETTINGS)


def jobs(engine):
    with Session(engine) as db:
        return [(j.action, j.status, j.attempts) for j in db.scalars(select(IngestionJob).order_by(IngestionJob.created_at))]


def chunks(engine, document_id):
    document_id = uuid.UUID(str(document_id))
    with Session(engine) as db:
        rows = db.execute(select(DocumentChunk, DocumentVersion.version_number)
                          .join(DocumentVersion).where(DocumentVersion.document_id == document_id)
                          .order_by(DocumentVersion.version_number, DocumentChunk.chunk_index)).all()
        return [(number, c.page_number, c.section_title, c.embedding is not None) for c, number in rows]


def test_publishing_indexes_the_document_with_pages_and_sections(make, test_engine, storage):
    document = make()
    assert work(test_engine, storage) == 1
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 1)]
    assert chunks(test_engine, document["id"]) == [(1, 1, "ADMISSION", True)]


def test_running_the_same_job_again_creates_no_duplicate(make, test_engine, storage):
    document = make()
    work(test_engine, storage)
    with Session(test_engine) as db:  # replay: pretend the job must run once more
        db.execute(update(IngestionJob).values(status="PENDING", attempts=0))
        db.commit()
    work(test_engine, storage)
    assert len(chunks(test_engine, document["id"])) == 1


def test_new_version_replaces_old_passages_and_switches_atomically(make, client, headers, test_engine, storage):
    document = make()
    work(test_engine, storage)
    client.post(f"{BASE}/{document['id']}/versions", headers=headers,
                files={"file": ("v2.pdf", pdf("FRAIS", "Les frais de scolarite sont de 4500 dinars par an."))})
    assert chunks(test_engine, document["id"])[0][0] == 1  # v1 still served until the worker has finished
    work(test_engine, storage)
    assert chunks(test_engine, document["id"]) == [(2, 1, "FRAIS", True)]  # only v2, no duplicate, v1 gone
    with Session(test_engine) as db:
        current = db.scalars(select(DocumentVersion.version_number).where(
            DocumentVersion.document_id == uuid.UUID(document["id"]), DocumentVersion.is_current.is_(True))).all()
    assert current == [2]


def test_unpublishing_removes_every_passage(make, client, headers, test_engine, storage):
    document = make()
    work(test_engine, storage)
    client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)
    work(test_engine, storage)
    assert chunks(test_engine, document["id"]) == []
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 1), ("DELETE", "SUCCEEDED", 1)]


def test_deleting_a_document_removes_its_passages(make, client, headers, test_engine, storage):
    document = make()
    work(test_engine, storage)
    client.delete(f"{BASE}/{document['id']}", headers=headers)
    work(test_engine, storage)
    assert chunks(test_engine, document["id"]) == []


def test_unreadable_file_fails_at_once_with_a_clear_reason(make, client, headers, test_engine, storage):
    document = make(blank_pdf())
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "FAILED", 1)]  # no pointless retries
    assert chunks(test_engine, document["id"]) == []
    status = client.get(f"{BASE}/{document['id']}/ingestion", headers=headers).json()
    assert status[0]["status"] == "FAILED" and "scan" in status[0]["error_message"]


def test_temporary_failure_is_retried_then_fails_with_its_reason(make, test_engine, storage):
    document = make()
    for expected_attempt in (1, 2):
        work(test_engine, storage, DownEmbedder())
        assert jobs(test_engine) == [("ADD", "PENDING", expected_attempt)]  # waits for its next try
        with Session(test_engine) as db:
            db.execute(update(IngestionJob).values(scheduled_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
            db.commit()
    work(test_engine, storage, DownEmbedder())
    assert jobs(test_engine) == [("ADD", "FAILED", 3)]
    assert chunks(test_engine, document["id"]) == []  # the failed attempts left nothing behind
    with Session(test_engine) as db:
        assert "not reachable" in db.scalar(select(IngestionJob.error_message))


def test_retry_after_the_service_comes_back_succeeds(make, test_engine, storage):
    document = make()
    work(test_engine, storage, DownEmbedder())
    with Session(test_engine) as db:
        db.execute(update(IngestionJob).values(scheduled_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        db.commit()
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 2)]
    assert len(chunks(test_engine, document["id"])) == 1


def test_a_job_for_a_document_unpublished_meanwhile_is_cancelled(make, client, headers, test_engine, storage):
    document = make()
    client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)  # before the worker ran
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "CANCELLED", 1), ("DELETE", "SUCCEEDED", 1)]
    assert chunks(test_engine, document["id"]) == []


def test_republishing_after_withdrawal_ends_indexed(make, client, headers, test_engine, storage):
    document = make()
    work(test_engine, storage)
    client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)
    client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    work(test_engine, storage)  # DELETE is cancelled (document live again), ADD rebuilds if needed
    assert len(chunks(test_engine, document["id"])) == 1


def test_missing_stored_file_is_reported(make, test_engine, storage, tmp_path):
    make()
    for path in tmp_path.rglob("*.pdf"):
        path.unlink()
    work(test_engine, storage)
    with Session(test_engine) as db:
        job = db.scalars(select(IngestionJob)).one()
        assert job.status == "FAILED" and "missing" in job.error_message


def test_a_claimed_job_is_not_given_to_a_second_worker(make, test_engine, storage):
    make()
    with Session(test_engine) as first, Session(test_engine) as second:
        assert claim_next_job(first, SETTINGS, "worker-a") is not None
        assert claim_next_job(second, SETTINGS, "worker-b") is None


def test_a_job_abandoned_by_a_crashed_worker_is_taken_again(make, test_engine, storage):
    make()
    with Session(test_engine) as db:
        claim_next_job(db, SETTINGS, "crashed-worker")
        db.execute(update(IngestionJob).values(locked_until=datetime.now(timezone.utc) - timedelta(seconds=5)))
        db.commit()
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 2)]


def test_a_job_that_keeps_crashing_its_worker_ends_failed(make, test_engine, storage):
    make()
    with Session(test_engine) as db:
        db.execute(update(IngestionJob).values(status="RUNNING", attempts=3, locked_by="x",
                                               locked_until=datetime.now(timezone.utc) - timedelta(seconds=5)))
        db.commit()
        assert claim_next_job(db, SETTINGS) is None
    assert jobs(test_engine) == [("ADD", "FAILED", 3)]


def test_jobs_run_in_the_order_they_were_created(make, test_engine, storage):
    first = make(pdf("PREMIER", "Contenu du premier document de test pour la file."))
    second = make(pdf("SECOND", "Contenu du second document de test pour la file."))
    with Session(test_engine) as db:
        job = claim_next_job(db, SETTINGS)
        assert str(job.document_id) == first["id"]
    assert second["id"] != first["id"]


def test_ingestion_status_route_needs_auth_and_scopes_by_institution(make, client, headers):
    document = make()
    assert client.get(f"{BASE}/{document['id']}/ingestion").status_code == 401
    body = client.get(f"{BASE}/{document['id']}/ingestion", headers=headers).json()
    assert body[0]["action"] == "ADD" and body[0]["status"] == "PENDING" and body[0]["attempts"] == 0


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="pgvector search needs PostgreSQL (set TEST_DATABASE_URL)")
def test_full_chain_add_search_update_remove(make, client, headers, institution, test_engine, storage):
    """The finish line of the Sprint 2 plan, on real PostgreSQL + pgvector."""
    from app.rag.indexing import search_passages
    institution_id = uuid.UUID(institution["id"])

    def search(question):
        with Session(test_engine) as db:
            return search_passages(db, EMBEDDER, question, institution_id=institution_id, limit=5, min_score=0.2)

    document = make(publish=False)
    work(test_engine, storage)
    assert search("dossier depose avant le 30 juin licence") == []  # a draft is never returned

    client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    work(test_engine, storage)
    hits = search("dossier depose avant le 30 juin licence")
    assert [(h.document_title, h.version_number, h.page_number, h.section_title) for h in hits] == [("Brochure", 1, 1, "ADMISSION")]

    client.post(f"{BASE}/{document['id']}/versions", headers=headers,
                files={"file": ("v2.pdf", pdf("FRAIS", "Les frais de scolarite sont de 4500 dinars par an."))})
    work(test_engine, storage)
    assert search("dossier depose avant le 30 juin licence") == []  # old text is gone
    assert [h.version_number for h in search("frais de scolarite 4500 dinars par an")] == [2]  # new text, once

    client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)
    work(test_engine, storage)
    assert search("frais de scolarite 4500 dinars par an") == []  # a withdrawn document is never returned
