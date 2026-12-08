"""Ground explicit browse scope and programme-code references in the current user turn."""

import re
import unicodedata

from pydantic import ValidationError

from app.agent.contracts import Plan, ProgrammeArgs, SearchArgs


def normalized(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).casefold()
    return " ".join(
        re.findall(r"[^\W_]+", "".join(c for c in text if not unicodedata.combining(c)))
    )


# Only whole-utterance general catalogue requests are canonicalized. Never
# discard a specific field, level, budget or other constraint from a user turn.
_BROWSE = re.compile(
    r"(?:liste(?:z| moi)?|affiche(?:z| moi)?|montre(?:z| moi)?|donne(?:z| moi)?|quelles sont) "
    r"(?:(?:toutes les|tous les|les) )?(?:formations|programmes)"
    r"(?: officiels| officielles)?"
    r"(?: (?:de l|de|a l|a|du|chez) (?P<institution>iit|isb))?"
    r"(?: tous niveaux et domaines confondus| tous niveaux confondus| tous domaines confondus)?"
)


def normalize_browse(plan: Plan, question: str) -> Plan:
    if plan.tool != "search_programmes":
        return plan
    try:
        args = SearchArgs.model_validate(plan.arguments)
    except ValidationError:
        return plan  # do not launder invalid or unauthorized arguments
    match = _BROWSE.fullmatch(normalized(question))
    if not match:
        return plan
    inst = match.group("institution")
    # The explicit request is authoritative, not hallucinated planner filters.
    return Plan(
        tool=plan.tool,
        arguments=SearchArgs(
            institution=inst.upper() if inst else None, limit=args.limit
        ).model_dump(exclude_none=True),
    )


def explicit_code_args(plan: Plan, question: str, visible_records: list[dict]) -> Plan:
    """Use a uniquely mentioned, actually visible code for read-only details.

    Do not guess on ambiguous codes, invalid arguments or institution mismatch.
    No action, confirmation or profile tool can enter this path.
    """
    if plan.tool not in {
        "get_programme_details",
        "get_tuition",
        "get_payment_terms",
        "get_admission_requirements",
    }:
        return plan
    try:
        ProgrammeArgs.model_validate(plan.arguments)
    except ValidationError:
        return plan
    mentioned_institutions = set(re.findall(r"\b(?:iit|isb)\b", normalized(question)))
    if len(mentioned_institutions) > 1:
        return plan
    matches = [
        r
        for r in visible_records
        if re.search(
            r"(?<![\w-])" + re.escape(r["code"]) + r"(?![\w-])", question, flags=re.IGNORECASE
        )
        and (not mentioned_institutions or r["institution"].lower() in mentioned_institutions)
    ]
    if len(matches) != 1:
        return plan
    r = matches[0]
    return Plan(
        tool=plan.tool, arguments={"programme_id": r["id"], "institution": r["institution"]}
    )
