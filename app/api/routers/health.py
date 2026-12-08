from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", summary="Check whether the API process is alive")
def live() -> dict[str, str]:
    return {"status": "alive"}


@router.get("/ready", summary="Verify database connection and required schemas")
def ready(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
        inspector = inspect(db.get_bind())
        from app.db.base import Base

        for table in Base.metadata.sorted_tables:
            if not inspector.has_table(table.name):
                raise RuntimeError(f"Missing table {table.name}")
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            if not set(table.columns.keys()).issubset(existing):
                raise RuntimeError(f"Missing columns in {table.name}")
        if db.get_bind().dialect.name == "postgresql":
            heads = set(db.execute(text("SELECT version_num FROM alembic_version")).scalars())
            if heads != {"0012_s1_stabilization"}:
                raise RuntimeError("Unexpected migration head")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database or schema not ready") from exc
    return {
        "status": "ready",
        "database": "connected",
        "schema": "catalogue-v2",
        "visitor_schema": "visitor-v2",
        "auth_schema": "staff-and-candidate-v1",
    }
