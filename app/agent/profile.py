"""Reuse the academic profile and candidate account fields. No unconfirmed writes."""

import json
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.agent.catalogue import details, programme_record, visible, words
from app.agent.contracts import Profile
from app.agent.models import AgentOrientationState
from app.agent.registry import allowed, configuration
from app.models.candidate import CandidateUser
from app.models.candidate_data import AcademicProfile

FIELDS = (
    "diploma",
    "education_level",
    "field_of_study",
    "career_goal",
    "interests",
    "constraints_note",
    "preferred_institution",
    "target_level",
    "budget_tnd",
)
REQUIRED = ("diploma", "education_level", "field_of_study", "career_goal")
LABELS = {
    "diploma": "diplôme obtenu (ou en cours)",
    "education_level": "niveau scolaire actuel",
    "field_of_study": "domaine d’études",
    "career_goal": "objectif professionnel",
    "interests": "centres d’intérêt",
    "constraints_note": "préférences et contraintes",
    "preferred_institution": "établissement préféré",
    "target_level": "niveau de formation recherché",
    "budget_tnd": "budget annuel en TND",
}


def read_profile(db, candidate_id):
    if not candidate_id:
        return Profile()
    row = db.scalar(select(AcademicProfile).where(AcademicProfile.candidate_id == candidate_id))
    user = db.get(CandidateUser, candidate_id)
    vals = {}
    for key in FIELDS:
        # The existing candidate account API remains the canonical owner of shared fields.
        val = (
            getattr(user, key, None)
            if key in ("education_level", "career_goal", "interests")
            else getattr(row, key, None)
        )
        if key == "interests" and isinstance(val, str):
            try:
                val = json.loads(val)
            except ValueError:
                val = None
        if val is not None:
            vals[key] = val
    return Profile.model_validate(vals)


def working_profile(
    db, *, visitor_session_id=None, conversation_id=None, demo=False, proposed=None
):
    if (visitor_session_id is None) == (conversation_id is None):
        raise ValueError("Exactly one conversation scope is required")
    stmt = select(AgentOrientationState).where(AgentOrientationState.demo.is_(demo))
    if visitor_session_id:
        stmt = stmt.where(AgentOrientationState.visitor_session_id == visitor_session_id)
    else:
        stmt = stmt.where(AgentOrientationState.candidate_conversation_id == conversation_id)
    row = db.scalar(stmt)
    values = dict(row.data) if row else {}
    if proposed is not None:
        values.update(proposed.model_dump(mode="json", exclude_unset=True))
        Profile.model_validate(values)
        if row is None:
            row = AgentOrientationState(
                visitor_session_id=visitor_session_id,
                candidate_conversation_id=conversation_id,
                demo=demo,
                data=values,
            )
            db.add(row)
        else:
            row.data = values
            row.updated_at = datetime.now(timezone.utc)
        # Same transaction as the chat turn. Flush because the parent chat refreshes ORM state.
        db.flush()
    return Profile.model_validate(values)


def effective_profile(db, candidate_id, proposed, demo):
    base = {}
    if candidate_id and allowed(configuration(db, "get_profile"), candidate=True, demo=demo):
        base = read_profile(db, candidate_id).model_dump(exclude_none=True)
    base.update(proposed.model_dump(exclude_unset=True))
    return Profile.model_validate(base)


def save_profile(db, candidate_id, proposed):
    user = db.scalar(
        select(CandidateUser).where(CandidateUser.id == candidate_id).with_for_update()
    )
    if not user or not user.is_active:
        raise HTTPException(401, "Candidate account unavailable")
    row = db.scalar(
        select(AcademicProfile)
        .where(AcademicProfile.candidate_id == candidate_id)
        .with_for_update()
    )
    if row is None:
        row = AcademicProfile(candidate_id=candidate_id)
        db.add(row)
    for key, value in proposed.model_dump(exclude_unset=True).items():
        if key == "interests":
            value = json.dumps(value or [], ensure_ascii=False)
        setattr(row, key, value)
        if key in ("education_level", "career_goal", "interests"):
            setattr(user, key, value)
    row.updated_at = datetime.now(timezone.utc)
    row.source = "CANDIDATE"
    db.flush()
    return {"profile": read_profile(db, candidate_id).model_dump(mode="json", exclude_none=True)}


def orient(db, candidate_id, proposed, conf, demo):
    profile = effective_profile(db, candidate_id, proposed, demo)
    missing = [LABELS[k] for k in REQUIRED if not getattr(profile, k)]
    data = {
        "profile": profile.model_dump(mode="json", exclude_none=True),
        "missing": missing,
        "recommendations": [],
        "eligibility": "human_review_required",
    }
    if missing:
        return "clarification", f"Pour mieux vous orienter, précisez votre {missing[0]}.", data
    # Use separate policy checks for subordinate read operations. Never infer formal eligibility
    # from free-text admission rules. Show evidence and distinguish preference match from eligibility.
    admission_conf = configuration(db, "get_admission_requirements")
    tuition_conf = configuration(db, "get_tuition")
    admission_ok = allowed(admission_conf, candidate=bool(candidate_id), demo=demo)
    tuition_ok = allowed(tuition_conf, candidate=bool(candidate_id), demo=demo)
    interests = words(
        " ".join(
            [profile.field_of_study or "", profile.career_goal or "", *(profile.interests or [])]
        )
    )
    diploma = words(f"{profile.diploma} {profile.education_level} {profile.field_of_study}")
    ranked = []
    for p, inst in visible(db, conf, demo, profile.preferred_institution, profile.target_level):
        matches = sorted(interests & words(f"{p.title} {p.code} {p.description or ''}"))
        if not matches:
            continue
        rec = programme_record(p, inst)
        rec["matched_interests"] = matches
        ranked.append((len(matches), rec))
    ranked.sort(key=lambda x: (-x[0], x[1]["code"]))
    ranked = ranked[:3]
    for _, rec in ranked:
        rules = (
            details(db, rec, "get_admission_requirements", demo)
            if admission_ok and rec["institution"] in admission_conf["institutions"]
            else []
        )
        fees = (
            details(db, rec, "get_tuition", demo)
            if tuition_ok and rec["institution"] in tuition_conf["institutions"]
            else []
        )
        rule_matches = [
            {
                "rule": r["title"],
                "overlap": sorted(diploma & words(r.get("description", ""))),
                "source": r["source"],
            }
            for r in rules
        ]
        budget_check = "not_provided" if profile.budget_tnd is None else "unknown"
        if profile.budget_tnd is not None:
            from decimal import Decimal

            annual = [
                Decimal(f["amount"])
                for f in fees
                if f.get("currency") == "TND"
                and (
                    "annuel" in f.get("label", "").casefold()
                    or "annual" in f.get("label", "").casefold()
                )
            ]
            if len(annual) == 1:
                budget_check = (
                    "within_budget" if annual[0] <= profile.budget_tnd else "above_budget"
                )
        rec.update(
            {
                "prerequisites": rules,
                "prerequisite_comparison": rule_matches,
                "budget_check": budget_check,
                "fees": fees,
                "eligibility": "not_determined",
            }
        )
    data["recommendations"] = [rec for _, rec in ranked[:3]]
    if not ranked:
        return (
            "no_data",
            "Aucune formation publiée ne correspond aux préférences renseignées. Vous pouvez préciser votre domaine ou vos objectifs.",
            data,
        )
    lines = ["Pistes correspondant à votre profil (pas une décision d’admission) :"]
    for _, rec in ranked[:3]:
        lines.append(
            f"- {rec['title']} ({rec['institution']}) : intérêts communs : {', '.join(rec['matched_interests'])}. Source : {rec['source']}"
        )
        if rec["prerequisites"]:
            for rule, comparison in zip(
                rec["prerequisites"][:3], rec["prerequisite_comparison"][:3]
            ):
                overlap = ", ".join(comparison["overlap"]) or "aucun terme commun détecté"
                lines.append(
                    f"  Condition publiée : {rule.get('description', rule['title'])}. Comparaison indicative : {overlap}. Source : {rule['source']}"
                )
        else:
            lines.append("  Conditions fiables non disponibles ou non autorisées.")
        if rec["budget_check"] != "not_provided":
            label = {
                "unknown": "tarif annuel comparable non établi",
                "within_budget": "tarif annuel publié dans le budget",
                "above_budget": "tarif annuel publié au-dessus du budget",
            }[rec["budget_check"]]
            lines.append(f"  Budget : {label}.")
    lines.append(
        "Les prérequis textuels et votre diplôme doivent être examinés par un responsable. Aucune admissibilité n’est confirmée."
    )
    return "answered", "\n".join(lines), data
