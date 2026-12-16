from fastapi import FastAPI

from app.api.routers import (
    appointments,
    auth,
    candidate_conversations,
    candidates,
    catalogue_details,
    chat,
    equivalence,
    documents,
    health,
    ingestion,
    institutions,
    interviews,
    preregistrations,
    programs,
    rag,
    staff,
    visitors,
)


def create_app() -> FastAPI:
    app = FastAPI(
        title="SmartCampus AI — Backend API",
        version="0.5.0",
        description=(
            "Backend API for IIT/ISB university orientation. "
            "Public catalogue exposes only published programmes and independently verified details. "
            "Staff and candidate identities use separate bearer sessions and role permissions. "
            "Anonymous visitor chat remains available without an account. "
            "Full RAG and voice are not yet implemented; equivalence and interview decisions "
            "remain human-reviewed."
        ),
    )
    app.include_router(health.router, prefix="/api/v1")
    app.include_router(institutions.router, prefix="/api/v1")
    app.include_router(programs.router, prefix="/api/v1")
    app.include_router(programs.admin_router, prefix="/api/v1")
    app.include_router(visitors.router, prefix="/api/v1")
    app.include_router(chat.router, prefix="/api/v1")
    app.include_router(rag.router, prefix="/api/v1")
    app.include_router(documents.router, prefix="/api/v1")
    app.include_router(ingestion.router, prefix="/api/v1")
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(appointments.candidate, prefix="/api/v1")
    app.include_router(appointments.staff, prefix="/api/v1")
    app.include_router(appointments.staff_appointments, prefix="/api/v1")
    app.include_router(interviews.staff_questions, prefix="/api/v1")
    app.include_router(interviews.staff_interviews, prefix="/api/v1")
    app.include_router(interviews.candidate_interviews, prefix="/api/v1")
    app.include_router(staff.router, prefix="/api/v1")
    app.include_router(catalogue_details.public, prefix="/api/v1")
    app.include_router(catalogue_details.admin, prefix="/api/v1")
    app.include_router(candidates.router, prefix="/api/v1")
    app.include_router(candidate_conversations.router, prefix="/api/v1")
    app.include_router(equivalence.candidate, prefix="/api/v1")
    app.include_router(equivalence.staff, prefix="/api/v1")
    app.include_router(preregistrations.router, prefix="/api/v1")
    return app


app = create_app()
