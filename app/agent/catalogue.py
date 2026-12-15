"""Reuse the existing catalogue handlers and publication/validity rules.
Only verified rows are passed to the renderer; never build SQL from model text.
"""

import re
import unicodedata

from sqlalchemy import select

from app.api.routers.catalogue_details import _public_list
from app.core.catalogue_policy import public_program_conditions
from app.models import (
    Institution,
    Program,
    ProgramAdmissionRule,
    ProgramCourse,
    ProgramPaymentTerm,
    ProgramSpecialization,
    ProgramTuition,
)


def words(value):
    s = unicodedata.normalize("NFKD", value or "").casefold()
    s = "".join(c for c in s if not unicodedata.combining(c))
    return set(re.findall(r"[^\W_]{3,}", s)) - {
        "les",
        "des",
        "une",
        "pour",
        "dans",
        "avec",
        "formation",
        "programme",
        "frais",
        "quel",
        "quelle",
        "quels",
        "quelles",
        "est",
        "genie",
    }


def visible(db, conf, demo, institution=None, level=None, programme_id=None):
    # Hard cap; deterministic filtering and ordering, no unbounded prompt context.
    stmt = (
        select(Program, Institution)
        .join(Institution, Program.institution_id == Institution.id)
        .where(*public_program_conditions(demo), Institution.code.in_(conf["institutions"]))
    )
    if institution:
        stmt = stmt.where(Institution.code == institution)
    if level:
        stmt = stmt.where(Program.level == level)
    if programme_id:
        stmt = stmt.where(Program.id == programme_id)
    return db.execute(stmt.order_by(Institution.code, Program.code).limit(500)).all()


def programme_record(p, institution):
    return {
        "id": str(p.id),
        "code": p.code,
        "title": p.title,
        "institution": institution.code,
        "level": p.level,
        "duration_years": p.duration_years,
        "description": (p.description or "")[:500],
        "source": p.official_source_url,
        "demo": p.is_demo,
    }


def search(db, args, conf, demo):
    q = words(args.query)
    rows = visible(db, conf, demo, args.institution, args.level)
    ranked = []
    for p, i in rows:
        exact = bool(args.query and args.query.casefold().strip() == p.code.casefold())
        score = (
            100 if exact else len(q & words(f"{p.title} {p.code} {i.code} {p.description or ''}"))
        )
        if args.query and not score:
            continue
        ranked.append((score, programme_record(p, i)))
    ranked.sort(key=lambda x: (-x[0], x[1]["institution"], x[1]["code"]))
    return [r for _, r in ranked[: args.limit]]


def resolve(db, args, conf, demo):
    if args.programme_id:
        rows = [
            programme_record(p, i)
            for p, i in visible(db, conf, demo, args.institution, programme_id=args.programme_id)
        ]
    else:
        from app.agent.contracts import SearchArgs

        rows = search(
            db, SearchArgs(query=args.query, institution=args.institution, limit=10), conf, demo
        )
        exact = [
            r
            for r in rows
            if args.query.casefold() in {r["title"].casefold(), r["code"].casefold()}
        ]
        if exact:
            rows = exact
    if len(rows) == 1:
        return rows[0], []
    return None, rows


DETAILS = {
    "get_admission_requirements": [(ProgramAdmissionRule, ("kind", "title", "description"))],
    "get_tuition": [(ProgramTuition, ("label", "amount", "currency", "academic_year", "note"))],
    "get_payment_terms": [
        (
            ProgramPaymentTerm,
            (
                "label",
                "academic_year",
                "payment_mode",
                "installments_count",
                "first_payment_percent",
                "schedule_description",
                "note",
            ),
        )
    ],
    "get_programme_details": [
        (ProgramSpecialization, ("title", "description")),
        (ProgramCourse, ("title", "semester", "credits", "description")),
    ],
}


def details(db, programme, tool, demo):
    import uuid

    result = []
    for model, fields in DETAILS[tool]:
        for row in _public_list(db, uuid.UUID(programme["id"]), model, 15, 0, demo=demo):
            item = {f: str(getattr(row, f))[:600] for f in fields if getattr(row, f) is not None}
            item.update(
                {"source": row.official_source_url, "id": str(row.id), "type": model.__tablename__}
            )
            result.append(item)
    return result
