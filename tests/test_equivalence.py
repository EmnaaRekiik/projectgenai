"""Candidate equivalence document intake and human review contract."""

from datetime import datetime, timedelta, timezone
from io import BytesIO

from docx import Document as WordDocument
from pypdf import PdfWriter

from app.core.config import Settings, get_settings
from app.main import app

PASSWORD = "Candidate_123456789!"
REQUESTS = "/api/v1/candidates/me/equivalence-requests"
STAFF_REQUESTS = "/api/v1/admin/equivalence-requests"


def _candidate(client, email="equivalence@example.org"):
    created = client.post(
        "/api/v1/candidates/register",
        json={"email": email, "display_name": "Equivalence Candidate", "password": PASSWORD},
    )
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _engineering_program(client, headers, institution):
    created = client.post(
        "/api/v1/admin/programs",
        headers=headers,
        json={
            "institution_id": institution["id"],
            "code": "DEMO-ENG-1",
            "title": "Engineering test programme",
            "level": "ENGINEERING",
        },
    )
    assert created.status_code == 201, created.text
    program_id = created.json()["id"]
    published = client.patch(
        f"/api/v1/admin/programs/{program_id}",
        headers=headers,
        json={
            "status": "PUBLISHED",
            "official_source_url": "https://iit.example.org/engineering",
            "verified_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert published.status_code == 200, published.text
    course = client.post(
        f"/api/v1/admin/programs/{program_id}/courses",
        headers=headers,
        json={
            "code": "ALGO-1",
            "title": "Algorithms and data structures",
            "semester": 1,
            "credits": 6,
            "description": "Algorithm design and data structures",
            "official_source_url": "https://iit.example.org/courses/algo-1",
            "verified_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert course.status_code == 201, course.text
    return published.json(), course.json()


def _docx_bytes():
    document = WordDocument()
    document.add_heading("Academic transcript", level=1)
    document.add_paragraph("Algorithms and data structures, 6 credits, 48 hours")
    stream = BytesIO()
    document.save(stream)
    return stream.getvalue()


def _create_request(client, candidate, program):
    response = client.post(
        REQUESTS,
        headers=candidate,
        json={
            "target_program_id": program["id"],
            "origin_diploma": "Bachelor of Computer Science",
            "origin_institution": "Example University",
            "origin_country": "Tunisia",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _attach_document(client, candidate, request_id, content=None, filename="transcript.docx"):
    return client.post(
        f"{REQUESTS}/{request_id}/documents",
        headers=candidate,
        data={"document_type": "TRANSCRIPT"},
        files={
            "file": (
                filename,
                content if content is not None else _docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )


def _settings_for_documents(tmp_path, max_bytes=10_485_760):
    return Settings(
        database_url="postgresql+psycopg://test:test@localhost/not_used",
        admin_api_key="test-key-not-for-production-12345678901234567890",
        candidate_documents_dir=str(tmp_path),
        candidate_document_max_bytes=max_bytes,
    )


def test_candidate_can_upload_extract_correct_and_delete_private_document(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)

    uploaded = _attach_document(client, candidate, request["id"])
    assert uploaded.status_code == 201, uploaded.text
    body = uploaded.json()
    assert body["extraction_status"] == "SUCCEEDED"
    assert "Algorithms and data structures" in body["extracted_text"]
    assert "storage_key" not in body
    assert body["original_filename"] == "transcript.docx"

    corrected = client.patch(
        f"{REQUESTS}/{request['id']}/documents/{body['id']}",
        headers=candidate,
        json={"corrected_text": "Algorithms and data structures: 6 credits, 48 hours"},
    )
    assert corrected.status_code == 200
    assert corrected.json()["corrected_text"].startswith("Algorithms")
    stored = list(tmp_path.rglob("*.docx"))
    assert len(stored) == 1
    assert stored[0].name != "transcript.docx"

    removed = client.delete(f"{REQUESTS}/{request['id']}/documents/{body['id']}", headers=candidate)
    assert removed.status_code == 204
    assert list(tmp_path.rglob("*.docx")) == []


def test_upload_rejects_invalid_files_and_duplicate_content(client, headers, institution, tmp_path):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)

    invalid = _attach_document(
        client,
        candidate,
        request["id"],
        b"not a docx",
        "bad.docx",
    )
    assert invalid.status_code == 422
    content = _docx_bytes()
    valid = _attach_document(client, candidate, request["id"], content)
    assert valid.status_code == 201, valid.text
    duplicate = _attach_document(client, candidate, request["id"], content)
    assert duplicate.status_code == 409


def test_upload_accepts_pdf_and_reports_unextractable_pages_as_incomplete(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    stream = BytesIO()
    writer.write(stream)

    uploaded = client.post(
        f"{REQUESTS}/{request['id']}/documents",
        headers=candidate,
        data={"document_type": "TRANSCRIPT"},
        files={"file": ("scanned-transcript.pdf", stream.getvalue(), "application/pdf")},
    )
    assert uploaded.status_code == 201, uploaded.text
    assert uploaded.json()["extraction_status"] == "INCOMPLETE"
    assert uploaded.json()["extracted_text"] is None

    encrypted_writer = PdfWriter()
    encrypted_writer.add_blank_page(width=612, height=792)
    encrypted_writer.encrypt("fixture-password")
    encrypted_stream = BytesIO()
    encrypted_writer.write(encrypted_stream)
    encrypted = client.post(
        f"{REQUESTS}/{request['id']}/documents",
        headers=candidate,
        data={"document_type": "TRANSCRIPT"},
        files={
            "file": (
                "encrypted-transcript.pdf",
                encrypted_stream.getvalue(),
                "application/pdf",
            )
        },
    )
    assert encrypted.status_code == 201, encrypted.text
    assert encrypted.json()["extraction_status"] == "FAILED"


def test_upload_enforces_configured_size_limit(client, headers, institution, tmp_path):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(
        tmp_path, max_bytes=1024
    )
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)

    oversized = _attach_document(client, candidate, request["id"], b"x" * 1025)
    assert oversized.status_code == 413


def test_equivalence_comparison_is_indicative_and_decision_is_human(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)
    document = _attach_document(client, candidate, request["id"]).json()
    subject = client.post(
        f"{REQUESTS}/{request['id']}/subjects",
        headers=candidate,
        json={
            "source_document_id": document["id"],
            "position": 1,
            "title": "Algorithms and data structures",
            "description": "Algorithm design and data structures",
            "credits": "6.00",
            "contact_hours": "48.00",
            "grade": "16/20",
        },
    )
    assert subject.status_code == 201, subject.text
    assert client.post(f"{REQUESTS}/{request['id']}/submit", headers=candidate).status_code == 200

    report = client.post(f"{STAFF_REQUESTS}/{request['id']}/compare", headers=headers)
    assert report.status_code == 200, report.text
    assert report.json()["indicative_score"] == "100.00"
    assert report.json()["result"]["indicative_only"] is True
    assert report.json()["result"]["human_decision_required"] is True
    assert report.json()["result"]["matches"][0]["contact_hours_comparable"] is False
    assert (
        client.get(f"{REQUESTS}/{request['id']}", headers=candidate).json()["request"]["status"]
        == "IN_REVIEW"
    )

    denied = client.post(
        f"{STAFF_REQUESTS}/{request['id']}/decision",
        headers=candidate,
        json={"status": "ACCEPTED", "decision_note": "Approved"},
    )
    assert denied.status_code == 401
    decision = client.post(
        f"{STAFF_REQUESTS}/{request['id']}/decision",
        headers=headers,
        json={"status": "ACCEPTED", "decision_note": "Approved after human review"},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["status"] == "ACCEPTED"
    assert decision.json()["reviewed_at"] is not None


def test_candidates_cannot_access_another_equivalence_request(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    first = _candidate(client, "equivalence-one@example.org")
    second = _candidate(client, "equivalence-two@example.org")
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, first, program)

    assert client.get(f"{REQUESTS}/{request['id']}", headers=second).status_code == 404
    assert _attach_document(client, second, request["id"]).status_code == 404


def test_academic_staff_cannot_access_an_equivalence_from_another_institution(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)
    other_institution = client.post(
        "/api/v1/institutions",
        headers=headers,
        json={"code": "ISB", "name": "Institut Supérieur de Bizerte"},
    )
    assert other_institution.status_code == 201, other_institution.text
    password = "EquivalenceReviewer_12345!"
    staff_user = client.post(
        "/api/v1/staff",
        headers=headers,
        json={
            "email": "isb-reviewer@example.org",
            "display_name": "ISB Reviewer",
            "password": password,
            "role": "ACADEMIC_ISB",
            "institution_id": other_institution.json()["id"],
        },
    )
    assert staff_user.status_code == 201, staff_user.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "isb-reviewer@example.org", "password": password},
    )
    assert login.status_code == 200, login.text
    reviewer = {"Authorization": f"Bearer {login.json()['access_token']}"}

    assert client.get(f"{STAFF_REQUESTS}/{request['id']}", headers=reviewer).status_code == 404


def test_deleting_candidate_account_removes_private_equivalence_files(
    client, headers, institution, tmp_path
):
    app.dependency_overrides[get_settings] = lambda: _settings_for_documents(tmp_path)
    candidate = _candidate(client)
    program, _ = _engineering_program(client, headers, institution)
    request = _create_request(client, candidate, program)
    uploaded = _attach_document(client, candidate, request["id"])
    assert uploaded.status_code == 201, uploaded.text
    assert len(list(tmp_path.rglob("*.docx"))) == 1

    deleted = client.delete("/api/v1/candidates/me", headers=candidate)
    assert deleted.status_code == 204
    assert list(tmp_path.rglob("*.docx")) == []
