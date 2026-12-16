"""SA-50: retry of failed jobs, consistency check of the index, repair without duplicates."""
import uuid

from sqlalchemy import delete, null, select, update
from sqlalchemy.orm import Session

from app.models import DocumentChunk, DocumentVersion, IngestionJob
from app.rag.chunking import TextBlock
from app.rag.indexing import index_version
from tests.helpers_documents import blank_pdf, pdf
from tests.test_documents_worker import BASE, EMBEDDER, chunks, jobs, work
from tests.test_staff_auth import headers_for, new_staff

ING = "/api/v1/admin/ingestion"


def kinds(client, headers):
    report = client.get(f"{ING}/consistency", headers=headers).json()
    return sorted(i["kind"] for i in report["issues"]), report


def test_a_fresh_indexed_index_is_healthy(client, headers, make, test_engine, storage):
    make()
    work(test_engine, storage)
    found, report = kinds(client, headers)
    assert found == [] and report["healthy"] and report["published_documents"] == 1


def test_a_published_document_whose_worker_has_not_run_yet_is_not_an_error(client, headers, make):
    make()  # an ADD job is waiting: the gap is expected, not a fault
    assert kinds(client, headers)[0] == []


def test_missing_passages_are_found_then_repaired_once(client, headers, make, test_engine, storage):
    document = make()
    work(test_engine, storage)
    with Session(test_engine) as db:  # something wiped the passages
        db.execute(delete(DocumentChunk))
        db.commit()
    assert kinds(client, headers)[0] == ["MISSING_PASSAGES"]
    first = client.post(f"{ING}/repair", headers=headers).json()
    second = client.post(f"{ING}/repair", headers=headers).json()  # the repair is already queued: nothing more
    assert first["jobs_recorded"] == 1 and second["jobs_recorded"] == 0
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 1), ("ADD", "SUCCEEDED", 1)]  # one original, one repair
    assert kinds(client, headers)[0] == [] and len(chunks(test_engine, document["id"])) == 1


def test_missing_passages_report_the_reason_of_the_last_failure(client, headers, make, test_engine, storage):
    make(blank_pdf())
    work(test_engine, storage)  # scan: the job fails for good
    _, report = kinds(client, headers)
    issue = report["issues"][0]
    assert issue["kind"] == "MISSING_PASSAGES" and "scan" in issue["detail"]


def test_incomplete_embeddings_are_found_and_rebuilt(client, headers, make, test_engine, storage):
    document = make()
    work(test_engine, storage)
    with Session(test_engine) as db:
        db.execute(update(DocumentChunk).values(embedding=null(), embedded_at=null(), embedding_model=null()))
        db.commit()
    assert kinds(client, headers)[0] == ["INCOMPLETE_EMBEDDINGS"]
    client.post(f"{ING}/repair", headers=headers)
    work(test_engine, storage)
    assert chunks(test_engine, document["id"]) == [(1, 1, "ADMISSION", True)]


def test_orphan_passages_of_a_withdrawn_document_are_found_and_removed(client, headers, make, test_engine, storage):
    document = make()
    work(test_engine, storage)
    client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)
    assert kinds(client, headers)[0] == []  # its DELETE job is waiting: expected
    with Session(test_engine) as db:  # the job was lost
        db.execute(delete(IngestionJob).where(IngestionJob.action == "DELETE"))
        db.commit()
    assert kinds(client, headers)[0] == ["ORPHAN_PASSAGES"]
    client.post(f"{ING}/repair", headers=headers)
    work(test_engine, storage)
    assert chunks(test_engine, document["id"]) == [] and kinds(client, headers)[0] == []


def test_passages_of_an_old_version_are_found_and_removed(client, headers, make, test_engine, storage):
    document = make(publish=False)
    client.post(f"{BASE}/{document['id']}/versions", headers=headers, files={"file": ("v2.pdf", pdf("FRAIS", "Les frais de scolarite sont de 4500 dinars par an."))})
    client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    work(test_engine, storage)
    with Session(test_engine) as db:  # an old version gets passages by mistake
        old = db.scalars(select(DocumentVersion).where(DocumentVersion.is_current.is_(False))).one()
        index_version(db, EMBEDDER, old.id, [TextBlock("Ancien texte du document sans valeur", 1, "ANCIEN")])
        db.commit()
    assert kinds(client, headers)[0] == ["STALE_VERSION_PASSAGES"]
    client.post(f"{ING}/repair", headers=headers)
    work(test_engine, storage)
    assert {c[0] for c in chunks(test_engine, document["id"])} == {2} and kinds(client, headers)[0] == []


def test_retry_puts_the_same_failed_job_back_without_a_duplicate(client, headers, make, test_engine, storage):
    make()
    with Session(test_engine) as db:
        db.execute(update(IngestionJob).values(status="FAILED", attempts=3, error_message="Ollama down"))
        db.commit()
    listed = client.get(f"{ING}/jobs", headers=headers).json()
    assert [j["status"] for j in listed] == ["FAILED"] and listed[0]["error_message"] == "Ollama down"
    retried = client.post(f"{ING}/jobs/{listed[0]['id']}/retry", headers=headers)
    assert retried.status_code == 200 and retried.json()["status"] == "PENDING" and retried.json()["attempts"] == 0
    assert retried.json()["error_message"] is None
    assert client.post(f"{ING}/jobs/{listed[0]['id']}/retry", headers=headers).status_code == 409  # no longer failed
    work(test_engine, storage)
    assert jobs(test_engine) == [("ADD", "SUCCEEDED", 1)]  # one row, one run


def test_retry_refuses_when_an_identical_job_is_already_active(client, headers, make, test_engine):
    document = make()
    with Session(test_engine) as db:
        failed = db.scalars(select(IngestionJob)).one()
        failed.status, failed.error_message = "FAILED", "boom"
        db.add(IngestionJob(document_id=failed.document_id, document_version_id=failed.document_version_id,
                            action="ADD", status="PENDING"))
        db.commit()
        failed_id = failed.id
    assert client.post(f"{ING}/jobs/{failed_id}/retry", headers=headers).status_code == 409
    assert document["id"]


def test_permissions_and_institution_scope(client, headers, institution, make, test_engine):
    make()
    with Session(test_engine) as db:
        db.execute(update(IngestionJob).values(status="FAILED", error_message="x"))
        db.commit()
        job_id = db.scalar(select(IngestionJob.id))
    assert client.get(f"{ING}/consistency").status_code == 401
    assert client.post(f"{ING}/repair").status_code == 401
    assert new_staff(client, role="INTERVIEW_MANAGER", email="i@example.org").status_code == 201
    assert client.get(f"{ING}/jobs", headers=headers_for(client, "i@example.org")).status_code == 403
    isb = client.post("/api/v1/institutions", json={"code": "ISB", "name": "Institut Superieur"}, headers=headers).json()
    assert new_staff(client, role="ACADEMIC_ISB", email="isb@example.org", institution_id=isb["id"]).status_code == 201
    other = headers_for(client, "isb@example.org")
    assert client.get(f"{ING}/jobs", headers=other).json() == []
    assert client.post(f"{ING}/jobs/{job_id}/retry", headers=other).status_code == 404
    assert client.get(f"{ING}/consistency", headers=other).json()["checked_documents"] == 0
    assert new_staff(client, role="DIRECTION", email="d@example.org").status_code == 201
    direction = headers_for(client, "d@example.org")
    assert client.get(f"{ING}/consistency", headers=direction).status_code == 200
    assert client.post(f"{ING}/repair", headers=direction).status_code == 403  # may read, not change
    assert uuid.UUID(str(job_id))
