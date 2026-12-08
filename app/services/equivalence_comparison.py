"""Explainable, indicative comparison of candidate subjects to verified programme courses."""

import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    EquivalenceComparisonReport,
    EquivalenceRequest,
    EquivalenceSubject,
    Program,
    ProgramCourse,
)

ALGORITHM_VERSION = "text-credit-v1"
MATCH_THRESHOLD = 0.35


def _normalize(value: str | None) -> str:
    if not value:
        return ""
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def _text_score(left: str, right: str) -> float:
    left_norm, right_norm = _normalize(left), _normalize(right)
    if not left_norm or not right_norm:
        return 0.0
    sequence = SequenceMatcher(None, left_norm, right_norm).ratio()
    left_tokens, right_tokens = set(left_norm.split()), set(right_norm.split())
    overlap = len(left_tokens & right_tokens) / len(left_tokens | right_tokens)
    return max(sequence, overlap)


def _pair_score(subject: EquivalenceSubject, course: ProgramCourse) -> dict:
    text_score = _text_score(
        f"{subject.title} {subject.description or ''}",
        f"{course.title} {course.description or ''}",
    )
    credits_score = None
    if subject.credits is not None and course.credits is not None:
        left, right = float(subject.credits), float(course.credits)
        credits_score = 1.0 if left == right == 0 else min(left, right) / max(left, right)
        score = 0.75 * text_score + 0.25 * credits_score
    else:
        score = text_score
    return {
        "score": score,
        "text_score": text_score,
        "credits_score": credits_score,
    }


def compare_equivalence_request(
    db: Session, request: EquivalenceRequest
) -> EquivalenceComparisonReport:
    program = db.get(Program, request.target_program_id)
    if program is None or program.status != "PUBLISHED":
        raise ValueError("The target programme is no longer published")
    subjects = list(
        db.scalars(
            select(EquivalenceSubject)
            .where(EquivalenceSubject.equivalence_request_id == request.id)
            .order_by(EquivalenceSubject.position, EquivalenceSubject.id)
        )
    )
    now = datetime.now(timezone.utc)
    courses = list(
        db.scalars(
            select(ProgramCourse)
            .where(
                ProgramCourse.program_id == program.id,
                ProgramCourse.official_source_url.like("https://%"),
                ProgramCourse.verified_at.is_not(None),
                ProgramCourse.verified_at <= now,
            )
            .order_by(ProgramCourse.semester, ProgramCourse.code, ProgramCourse.id)
        )
    )
    if not subjects:
        raise ValueError("Add at least one corrected subject before comparison")
    if not courses:
        raise ValueError("No verified programme courses are available for comparison")

    pairs = []
    for subject in subjects:
        for course in courses:
            parts = _pair_score(subject, course)
            pairs.append((parts["score"], subject, course, parts))
    pairs.sort(key=lambda item: (-item[0], item[1].position, item[2].semester, item[2].code))

    used_subjects: set[uuid.UUID] = set()
    used_courses: set[uuid.UUID] = set()
    matches = []
    for score, subject, course, parts in pairs:
        if score < MATCH_THRESHOLD:
            break
        if subject.id in used_subjects or course.id in used_courses:
            continue
        used_subjects.add(subject.id)
        used_courses.add(course.id)
        matches.append(
            {
                "candidate_subject": {
                    "id": str(subject.id),
                    "title": subject.title,
                    "credits": str(subject.credits) if subject.credits is not None else None,
                    "contact_hours": (
                        str(subject.contact_hours) if subject.contact_hours is not None else None
                    ),
                },
                "programme_course": {
                    "id": str(course.id),
                    "code": course.code,
                    "title": course.title,
                    "semester": course.semester,
                    "credits": course.credits,
                },
                "score": round(score * 100, 2),
                "text_score": round(parts["text_score"] * 100, 2),
                "credits_score": (
                    round(parts["credits_score"] * 100, 2)
                    if parts["credits_score"] is not None
                    else None
                ),
                "contact_hours_comparable": False,
            }
        )
    denominator = max(len(subjects), len(courses))
    indicative_score = sum(item["score"] for item in matches) / denominator if denominator else 0.0
    result = {
        "indicative_only": True,
        "human_decision_required": True,
        "programme": {"id": str(program.id), "title": program.title, "code": program.code},
        "formula": (
            "One-to-one greedy matching; text similarity contributes 75% and credits 25% "
            "when both credit values exist. Pairs below 35% are not matched. "
            "The mean is divided by the larger list size."
        ),
        "contact_hours_note": "Official programme course hours are not available in the current catalogue schema.",
        "matches": matches,
        "unmatched_candidate_subjects": [
            {"id": str(subject.id), "title": subject.title}
            for subject in subjects
            if subject.id not in used_subjects
        ],
        "unmatched_programme_courses": [
            {"id": str(course.id), "code": course.code, "title": course.title}
            for course in courses
            if course.id not in used_courses
        ],
    }
    report = db.scalar(
        select(EquivalenceComparisonReport).where(
            EquivalenceComparisonReport.equivalence_request_id == request.id
        )
    )
    if report is None:
        report = EquivalenceComparisonReport(
            equivalence_request_id=request.id,
            algorithm_version=ALGORITHM_VERSION,
            indicative_score=Decimal(f"{indicative_score:.2f}"),
            result=result,
        )
        db.add(report)
    else:
        report.algorithm_version = ALGORITHM_VERSION
        report.indicative_score = Decimal(f"{indicative_score:.2f}")
        report.result = result
        report.generated_at = now
    return report
