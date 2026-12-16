"""SA-41 / SA-42 / SA-48: management of official documents, their files and their ingestion jobs."""
import io
import zipfile

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routers.documents import get_storage
from app.core.config import Settings, get_settings
from app.documents.storage import LocalFileStorage
from app.main import app
from app.models import IngestionJob
from tests.conftest import TEST_KEY
from tests.test_staff_auth import headers_for, new_staff

BASE = "/api/v1/admin/documents"


def pdf(text="Programme", extra=b""):
    return b"%PDF-1.4\n" + text.encode() + b"\n%%EOF\n" + extra


def docx(text="Frais"):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", f"<w:document>{text}</w:document>")
    return buffer.getvalue()


@pytest.fixture
def store(tmp_path):
    storage = LocalFileStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: storage
    return storage


def upload(client, headers, institution, data=None, name="programme.pdf", **form):
    fields = {"title": "Brochure fictive", "institution_id": institution["id"], "doc_type": "BROCHURE", **form}
    return client.post(BASE, data=fields, files={"file": (name, pdf() if data is None else data, "application/pdf")}, headers=headers)


def jobs(test_engine):
    with Session(test_engine) as db:
        return [(j.action, j.status) for j in db.scalars(select(IngestionJob).order_by(IngestionJob.created_at))]


def test_create_stores_file_and_starts_as_draft(client, headers, institution, store):
    response = upload(client, headers, institution)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "DRAFT" and len(body["versions"]) == 1
    version = body["versions"][0]
    assert version["version_number"] == 1 and version["is_current"] and version["mime_type"] == "application/pdf"
    assert len(version["sha256"]) == 64 and "storage_path" not in version  # server paths are never exposed
    download = client.get(f"{BASE}/{body['id']}/versions/1/file", headers=headers)
    assert download.status_code == 200 and download.content == pdf()


def test_docx_is_accepted(client, headers, institution, store):
    response = upload(client, headers, institution, data=docx(), name="frais.docx")
    assert response.status_code == 201
    assert response.json()["versions"][0]["mime_type"].endswith("wordprocessingml.document")


@pytest.mark.parametrize("data", [b"", b"just some text", b"PK\x03\x04 not really a zip"])
def test_rejects_empty_or_unknown_formats(client, headers, institution, store, data):
    assert upload(client, headers, institution, data=data).status_code == 422


def test_zip_without_word_document_is_rejected(client, headers, institution, store):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes.txt", "hello")
    assert upload(client, headers, institution, data=buffer.getvalue(), name="a.docx").status_code == 422


def test_too_large_file_is_refused(client, headers, institution, store):
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql+psycopg://test:test@localhost/not_used", admin_api_key=TEST_KEY,
        document_max_bytes=1024)
    assert upload(client, headers, institution, data=pdf(extra=b"x" * 2000)).status_code == 413


def test_hostile_file_name_cannot_escape_storage(client, headers, institution, store, tmp_path):
    response = upload(client, headers, institution, name="../../../etc/passwd.pdf")
    assert response.status_code == 201
    assert response.json()["versions"][0]["original_filename"] == "passwd.pdf"
    assert all(path.resolve().is_relative_to(tmp_path.resolve()) for path in tmp_path.rglob("*"))


def test_authentication_and_roles(client, headers, institution, store):
    assert client.get(BASE).status_code == 401
    assert client.post(BASE, data={"title": "x1", "institution_id": institution["id"]},
                       files={"file": ("a.pdf", pdf())}).status_code == 401
    assert new_staff(client, role="INTERVIEW_MANAGER", email="interview@example.org").status_code == 201
    other = headers_for(client, "interview@example.org")
    assert client.get(BASE, headers=other).status_code == 403
    assert upload(client, other, institution).status_code == 403
    assert new_staff(client, role="DIRECTION", email="direction@example.org").status_code == 201
    direction = headers_for(client, "direction@example.org")
    assert client.get(BASE, headers=direction).status_code == 200  # may read
    assert upload(client, direction, institution).status_code == 403  # may not write


def test_staff_of_another_institution_sees_nothing(client, headers, institution, store):
    isb = client.post("/api/v1/institutions", json={"code": "ISB", "name": "Institut Superieur"}, headers=headers).json()
    document = upload(client, headers, institution).json()
    assert new_staff(client, role="ACADEMIC_ISB", email="isb@example.org", institution_id=isb["id"]).status_code == 201
    isb_headers = headers_for(client, "isb@example.org")
    assert client.get(BASE, headers=isb_headers).json()["total"] == 0
    assert client.get(f"{BASE}/{document['id']}", headers=isb_headers).status_code == 404
    assert client.post(f"{BASE}/{document['id']}/publish", headers=isb_headers).status_code == 404
    assert upload(client, isb_headers, institution).status_code == 404  # cannot create for the other institution
    assert upload(client, isb_headers, isb).status_code == 201


def test_publish_records_one_add_job_even_if_repeated(client, headers, institution, store, test_engine):
    document = upload(client, headers, institution).json()
    first = client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    second = client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    assert first.status_code == second.status_code == 200 and first.json()["status"] == "PUBLISHED"
    assert jobs(test_engine) == [("ADD", "PENDING")]


def test_new_version_of_a_draft_becomes_current(client, headers, institution, store, test_engine):
    document = upload(client, headers, institution).json()
    response = client.post(f"{BASE}/{document['id']}/versions", files={"file": ("v2.pdf", pdf("Nouvelle"))},
                           data={"change_note": "Frais 2027"}, headers=headers)
    assert response.status_code == 201
    versions = {v["version_number"]: v for v in response.json()["versions"]}
    assert versions[2]["is_current"] and not versions[1]["is_current"] and versions[2]["change_note"] == "Frais 2027"
    assert jobs(test_engine) == []  # nothing is indexed for a draft


def test_new_version_of_a_published_document_waits_for_the_worker(client, headers, institution, store, test_engine):
    document = upload(client, headers, institution).json()
    client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    response = client.post(f"{BASE}/{document['id']}/versions", files={"file": ("v2.pdf", pdf("Nouvelle"))}, headers=headers)
    versions = {v["version_number"]: v for v in response.json()["versions"]}
    assert versions[1]["is_current"] and not versions[2]["is_current"]  # visitors keep seeing v1 meanwhile
    assert jobs(test_engine) == [("ADD", "PENDING"), ("UPDATE", "PENDING")]


def test_same_file_cannot_be_uploaded_twice(client, headers, institution, store):
    document = upload(client, headers, institution).json()
    again = client.post(f"{BASE}/{document['id']}/versions", files={"file": ("copy.pdf", pdf())}, headers=headers)
    assert again.status_code == 409 and "version 1" in again.json()["detail"]


def test_unpublish_and_delete_record_delete_jobs(client, headers, institution, store, test_engine):
    document = upload(client, headers, institution).json()
    client.post(f"{BASE}/{document['id']}/publish", headers=headers)
    withdrawn = client.post(f"{BASE}/{document['id']}/unpublish", headers=headers)
    assert withdrawn.json()["status"] == "ARCHIVED"
    assert client.post(f"{BASE}/{document['id']}/unpublish", headers=headers).status_code == 200
    assert client.post(f"{BASE}/{document['id']}/versions", files={"file": ("v2.pdf", pdf("z"))}, headers=headers).status_code == 409
    assert client.delete(f"{BASE}/{document['id']}", headers=headers).status_code == 204
    assert client.get(f"{BASE}/{document['id']}", headers=headers).status_code == 404
    assert [j for j in jobs(test_engine) if j[0] == "DELETE"] == [("DELETE", "PENDING")]  # one, not two


def test_edit_information_and_program_must_belong_to_the_institution(client, headers, institution, draft, store):
    document = upload(client, headers, institution).json()
    ok = client.patch(f"{BASE}/{document['id']}", json={"title": "Titre corrige", "program_id": draft["id"]}, headers=headers)
    assert ok.status_code == 200 and ok.json()["title"] == "Titre corrige" and ok.json()["program_id"] == draft["id"]
    bad = client.patch(f"{BASE}/{document['id']}", json={"program_id": "00000000-0000-0000-0000-000000000001"}, headers=headers)
    assert bad.status_code == 422
    assert client.patch(f"{BASE}/{document['id']}", json={"title": None}, headers=headers).status_code == 422


def test_list_filters_and_pagination(client, headers, institution, store):
    first = upload(client, headers, institution, title="Brochure A").json()
    upload(client, headers, institution, data=pdf("B"), title="Reglement B", doc_type="REGULATION")
    client.post(f"{BASE}/{first['id']}/publish", headers=headers)
    assert client.get(BASE, headers=headers).json()["total"] == 2
    assert client.get(BASE, params={"status": "PUBLISHED"}, headers=headers).json()["total"] == 1
    assert client.get(BASE, params={"doc_type": "REGULATION"}, headers=headers).json()["items"][0]["title"] == "Reglement B"
    assert client.get(BASE, params={"q": "brochure"}, headers=headers).json()["total"] == 1
    assert len(client.get(BASE, params={"limit": 1}, headers=headers).json()["items"]) == 1
