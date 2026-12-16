"""API contract tests, run in SQLite for fast local feedback or PostgreSQL in CI.

Set TEST_DATABASE_URL to a migrated, disposable PostgreSQL database for real-dialect tests.
"""

import os
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, event, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.passwords import hash_password
from app.auth.tokens import digest_token
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import (
    AcademicProfile,
    Appointment,
    AppointmentSlot,
    CandidateConversation,
    CandidateEmailToken,
    CandidateMessage,
    CandidateSession,
    CandidateUser,
    ConversationMessage,
    Document,
    DocumentChunk,
    DocumentVersion,
    EquivalenceComparisonReport,
    EquivalenceDocument,
    EquivalenceRequest,
    EquivalenceSubject,
    IngestionJob,
    Institution,
    InterviewAnswer,
    InterviewQuestion,
    InterviewResult,
    Preregistration,
    Program,
    ProgramAdmissionRule,
    ProgramCourse,
    ProgramPaymentTerm,
    ProgramSpecialization,
    ProgramTuition,
    RateLimitBucket,
    StaffRole,
    StaffSession,
    StaffUser,
    VisitorSession,
)

TEST_KEY = "test-key-not-for-production-12345678901234567890"
TEST_TOKEN = "test-staff-token-not-for-production-1"
TEST_PASSWORD_HASH = hash_password("TestOnly-StrongPass_987654321")


@pytest.fixture(scope="session")
def test_engine():
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        if not url.startswith("postgresql+psycopg://"):
            raise RuntimeError("TEST_DATABASE_URL must be PostgreSQL")
        engine = create_engine(url, pool_pre_ping=True)
        inspector = inspect(engine)
        assert inspector.has_table("institutions"), "Apply the Alembic migration before testing"
        assert inspector.has_table("programs"), "Apply the Alembic migration before testing"
        assert inspector.has_table("visitor_sessions"), (
            "Apply the Alembic 0002 migration before testing"
        )
        assert inspector.has_table("conversation_messages"), (
            "Apply the Alembic 0002 migration before testing"
        )
        assert "chat_request_id" in [
            c["name"] for c in inspector.get_columns("visitor_sessions")
        ], "Apply Alembic 0003 before testing"
        assert inspector.has_table("staff_users"), "Apply Alembic 0004 before testing"
        assert inspector.has_table("staff_sessions"), "Apply Alembic 0004 before testing"
        for name in (
            "program_specializations",
            "program_courses",
            "program_admission_rules",
            "program_tuition",
            "program_payment_terms",
            "candidate_users",
            "candidate_sessions",
            "candidate_email_tokens",
            "rate_limit_buckets",
            "preregistrations",
            "equivalence_requests",
            "appointments",
            "appointment_slots",
            "interview_results",
            "interview_questions",
            "interview_answers",
            "academic_profiles",
            "candidate_conversations",
            "candidate_messages",
            "documents",
            "document_versions",
            "document_chunks",
            "ingestion_jobs",
            "equivalence_documents",
            "equivalence_subjects",
            "equivalence_comparison_reports",
        ):
            assert inspector.has_table(name), (
                f"Apply Alembic migrations through 0016 before testing: missing {name}"
            )
    else:
        engine = create_engine(
            "sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )

        @event.listens_for(engine, "connect")
        def _enable_foreign_keys(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def client(test_engine):
    with test_engine.begin() as conn:
        conn.execute(delete(IngestionJob))
        conn.execute(delete(EquivalenceComparisonReport))
        conn.execute(delete(EquivalenceSubject))
        conn.execute(delete(EquivalenceDocument))
        conn.execute(delete(DocumentChunk))
        conn.execute(delete(DocumentVersion))
        conn.execute(delete(Document))
        conn.execute(delete(CandidateMessage))
        conn.execute(delete(CandidateConversation))
        conn.execute(delete(AcademicProfile))
        conn.execute(delete(InterviewAnswer))
        conn.execute(delete(InterviewResult))
        conn.execute(delete(InterviewQuestion))
        conn.execute(delete(Appointment))
        conn.execute(delete(AppointmentSlot))
        conn.execute(delete(EquivalenceRequest))
        conn.execute(delete(Preregistration))
        conn.execute(delete(CandidateEmailToken))
        conn.execute(delete(CandidateSession))
        conn.execute(delete(CandidateUser))
        conn.execute(delete(RateLimitBucket))
        conn.execute(delete(ProgramCourse))
        conn.execute(delete(ProgramSpecialization))
        conn.execute(delete(ProgramAdmissionRule))
        conn.execute(delete(ProgramTuition))
        conn.execute(delete(ProgramPaymentTerm))
        conn.execute(delete(StaffSession))
        conn.execute(delete(StaffUser))
        conn.execute(delete(ConversationMessage))
        conn.execute(delete(VisitorSession))
        conn.execute(delete(Program))
        conn.execute(delete(Institution))
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    with factory() as session:
        admin = StaffUser(
            email="admin@example.org",
            display_name="Test Admin",
            password_hash=TEST_PASSWORD_HASH,
            role=StaffRole.PLATFORM_ADMIN.value,
            is_active=True,
            failed_login_count=0,
        )
        session.add(admin)
        session.flush()
        session.add(
            StaffSession(
                user_id=admin.id,
                token_hash=digest_token(TEST_TOKEN),
                expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
            )
        )
        session.commit()

    def override_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = lambda: Settings(
        database_url="postgresql+psycopg://test:test@localhost/not_used",
        admin_api_key=TEST_KEY,
    )
    try:
        with TestClient(app) as http:
            yield http
    finally:
        app.dependency_overrides.clear()


@pytest.fixture
def headers():
    return {"Authorization": f"Bearer {TEST_TOKEN}"}


@pytest.fixture
def institution(client, headers):
    response = client.post(
        "/api/v1/institutions",
        json={"code": "IIT", "name": "Institut International de Technologie"},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def draft(client, headers, institution):
    response = client.post(
        "/api/v1/admin/programs",
        json={
            "institution_id": institution["id"],
            "code": "DEMO-LIC-1",
            "title": "Formation fictive pour tests uniquement",
            "level": "LICENCE",
            "duration_years": 3,
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def storage(tmp_path):
    """Document files go to a temporary folder, never to the real storage."""
    from app.api.routers.documents import get_storage
    from app.documents.storage import LocalFileStorage

    store = LocalFileStorage(tmp_path)
    app.dependency_overrides[get_storage] = lambda: store
    return store


@pytest.fixture
def make(client, headers, institution, storage):
    """Create a document (a real PDF with the section ADMISSION); published unless publish=False."""
    from tests.helpers_documents import pdf

    def create(data=None, publish=True):
        data = data or pdf("ADMISSION", "Le dossier doit etre depose avant le 30 juin pour la licence.")
        document = client.post("/api/v1/admin/documents", data={"title": "Brochure", "institution_id": institution["id"]},
                               files={"file": ("b.pdf", data)}, headers=headers).json()
        if publish:
            client.post(f"/api/v1/admin/documents/{document['id']}/publish", headers=headers)
        return document

    return create
