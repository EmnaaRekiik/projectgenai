"""Read-only, policy-scoped bridge from the agent to the existing RAG engine."""

import math
import re
import time
from dataclasses import asdict

from sqlalchemy import select

from app.agent.registry import allowed, configuration
from app.llm.provider import LLMUpstreamTimeout
from app.models.institution import Institution
from app.rag.answer import answer_question, no_info_message
from app.rag.embeddings import OllamaEmbedder
from app.rag.indexing import IndexingError, search_passages

TOOL_NAME = "ask_official_documents"


class BudgetProvider:
    """Share the existing chat deadline rather than granting every call a new timeout."""

    def __init__(self, provider, deadline):
        self.provider = provider
        self.deadline = deadline

    def remaining(self):
        seconds = math.floor(self.deadline - time.monotonic())
        if seconds < 5:
            raise LLMUpstreamTimeout("No time remains in this chat turn")
        return seconds

    def generate(self, messages, settings):
        result = self.provider.generate(
            messages,
            settings.model_copy(
                update={"llm_timeout_seconds": min(settings.llm_timeout_seconds, self.remaining())}
            ),
        )
        self.remaining()
        return result


def _result(status, text, data=None):
    return {"status": status, "text": text, "data": data or {}, "action": None}


def run_rag(db, provider, settings, messages, authorize, *, candidate, demo, deadline):
    """Use the real current user question, never a model-supplied query or identity."""
    conf = configuration(db, TOOL_NAME)
    if not allowed(conf, candidate=candidate, demo=demo):
        return _result("denied", "Cette source documentaire n’est pas disponible.")
    conversation = [m for m in messages if m.role in {"user", "assistant"}]
    if not conversation or conversation[-1].role != "user":
        return _result("clarification", "Quelle information officielle recherchez-vous ?")
    question = conversation[-1].content
    codes = set(conf["institutions"]) & {"IIT", "ISB"}
    mentioned = set(re.findall(r"\b(?:IIT|ISB)\b", question.upper()))
    if mentioned - codes:
        return _result("denied", "Cet établissement n’est pas autorisé pour cette source.")
    if mentioned:
        codes &= mentioned
    if not codes:
        return _result("denied", "Aucun établissement n’est autorisé pour cette source.")
    institution_ids = tuple(db.scalars(select(Institution.id).where(Institution.code.in_(codes))))
    if not institution_ids:
        return _result("no_data", no_info_message(question), {"grounded": False, "sources": []})

    bounded = BudgetProvider(provider, deadline)
    base = (settings.embedding_base_url or settings.llm_base_url or "").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    if not base:
        return _result("unavailable", "Le service documentaire n’est pas configuré.")
    embedder = OllamaEmbedder(
        base,
        settings.embedding_model,
        timeout_seconds=min(settings.embedding_timeout_seconds, bounded.remaining()),
    )

    # The search uses the authoritative allowlist in SQL, before ordering and LIMIT.
    # The existing answer_question is reused without its unrelated global catalogue context.
    def scoped_search(db, embedder, question, **kwargs):
        embedder.timeout_seconds = min(settings.embedding_timeout_seconds, bounded.remaining())
        return search_passages(db, embedder, question, institution_ids=institution_ids, **kwargs)

    try:
        answer = answer_question(
            db,
            embedder,
            bounded,
            settings,
            question,
            conversation[:-1],
            searcher=scoped_search,
            catalogue_context="",
        )
    except IndexingError:
        db.rollback()
        authorize()
        return _result("unavailable", "Le service documentaire est temporairement indisponible.")
    # RAG releases its read transaction before inference; recheck identity AND policy.
    db.rollback()
    authorize()
    latest = configuration(db, TOOL_NAME)
    if not allowed(latest, candidate=candidate, demo=demo) or not codes.issubset(
        set(latest["institutions"])
    ):
        return _result("denied", "La source documentaire n’est plus autorisée.")
    cited = [source for source in answer.sources if source.cited]
    references = {int(n) for n in re.findall(r"\[(\d+)\]", answer.answer)}
    if (
        not answer.grounded
        or not cited
        or not references
        or not references.issubset({source.index for source in cited})
    ):
        return _result("no_data", no_info_message(question), {"grounded": False, "sources": []})
    # Persist human-readable references in the ordinary conversation, and expose structured ones.
    lines = []
    sources = []
    for source in cited:
        entry = asdict(source)
        entry["document_id"] = str(source.document_id)
        sources.append(entry)
        page = f", p. {source.page_number}" if source.page_number is not None else ""
        lines.append(f"[{source.index}] {source.title} (v{source.version_number}{page})")
    text = answer.answer.strip() + "\n\nSources documentaires :\n" + "\n".join(lines)
    if len(text) > settings.llm_max_response_chars:
        return _result("no_data", no_info_message(question), {"grounded": False, "sources": []})
    return _result("answered", text, {"grounded": True, "sources": sources})
