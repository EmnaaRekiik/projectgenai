"""Single visibility policy for the public catalogue and LLM context."""

from datetime import datetime, timezone
from urllib.parse import urlsplit

from sqlalchemy import and_, not_, or_, select

from app.models.program import Program


def reserved_source(url: str | None) -> bool:
    host = (urlsplit(url or "").hostname or "").lower().rstrip(".")
    return (
        host == "invalid"
        or host.endswith((".invalid", ".test", ".localhost"))
        or host == "localhost"
    )


def official_source_condition(model):
    # SQL filter for our known synthetic source domain; API validation also checks host.
    url = model.official_source_url
    return not_(
        or_(
            url.ilike("https://demo.invalid%"),
            url.ilike("https://%.invalid/%"),
            url.ilike("https://%.test/%"),
            url.ilike("https://localhost/%"),
            url.ilike("https://%.localhost/%"),
        )
    )


def public_program_conditions(demo: bool = False):
    clauses = [
        Program.status == "PUBLISHED",
        Program.is_demo.is_(demo),
        Program.verified_at.is_not(None),
        Program.verified_at <= datetime.now(timezone.utc),
        Program.official_source_url.like("https://%"),
    ]
    if not demo:
        clauses.append(official_source_condition(Program))
    return clauses


def public_program_visible(db, program_id, demo: bool = False):
    return (
        db.scalar(
            select(Program.id).where(
                and_(Program.id == program_id, *public_program_conditions(demo))
            )
        )
        is not None
    )
