"""Unit tests for the bridge. No real LLM, network or database needed."""

import time
import uuid
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.agent import rag_tool
from app.llm.provider import ChatMessage, LLMUpstreamTimeout
from app.rag.answer import RagAnswer, SourceRef


@pytest.fixture
def setup(monkeypatch):
    institution_id = uuid.uuid4()
    db = Mock()
    db.scalars.return_value = [institution_id]
    conf = {"enabled": True, "candidate_only": False, "allow_demo": False, "institutions": ["IIT"]}
    monkeypatch.setattr(rag_tool, "configuration", lambda *args: conf)
    search = Mock(return_value=[])
    monkeypatch.setattr(rag_tool, "search_passages", search)
    settings = SimpleNamespace(
        embedding_base_url=None,
        llm_base_url="http://localhost:11434/v1",
        embedding_model="bge-m3",
        embedding_timeout_seconds=30,
        llm_max_response_chars=8000,
        llm_timeout_seconds=60,
    )
    authorize = Mock()
    provider = Mock()
    doc = SourceRef(1, uuid.uuid4(), "Règlement officiel", 2, 4, None, "Passage", 0.9, True)

    def run(question="Quels sont les délais IIT ?", demo=False):
        return rag_tool.run_rag(
            db,
            provider,
            settings,
            [ChatMessage("user", question)],
            authorize,
            candidate=False,
            demo=demo,
            deadline=time.monotonic() + 60,
        )

    return SimpleNamespace(
        run=run,
        conf=conf,
        doc=doc,
        search=search,
        institution_id=institution_id,
        authorize=authorize,
        db=db,
    )


def test_scoped_grounded_answer(monkeypatch, setup):
    def answer(db, embedder, provider, settings, question, history, *, searcher, catalogue_context):
        assert question == "Quels sont les délais IIT ?"
        assert not history and catalogue_context == ""
        searcher(db, embedder, question, limit=3, min_score=0.3)
        return RagAnswer("Deux semaines [1].", True, "model", [setup.doc])

    monkeypatch.setattr(rag_tool, "answer_question", answer)
    result = setup.run()
    assert result["status"] == "answered"
    assert result["action"] is None
    assert result["data"]["sources"][0]["document_id"] == str(setup.doc.document_id)
    assert "Règlement officiel" in result["text"]
    assert setup.search.call_args.kwargs["institution_ids"] == (setup.institution_id,)
    setup.authorize.assert_called_once()


def test_demo_disabled_and_scope_denied(monkeypatch, setup):
    answer = Mock()
    monkeypatch.setattr(rag_tool, "answer_question", answer)
    assert setup.run(demo=True)["status"] == "denied"
    assert setup.run("Quels sont les délais ISB ?")["status"] == "denied"
    answer.assert_not_called()


@pytest.mark.parametrize(
    "text", ["Deux semaines.", "Deux semaines [99].", "Deux semaines [1] [99]."]
)
def test_reject_missing_or_fabricated_citations(monkeypatch, setup, text):
    monkeypatch.setattr(
        rag_tool, "answer_question", lambda *a, **k: RagAnswer(text, True, "m", [setup.doc])
    )
    result = setup.run()
    assert result["status"] == "no_data"
    assert result["data"]["sources"] == []


def test_policy_changed_during_generation(monkeypatch, setup):
    def answer(*a, **k):
        setup.conf["enabled"] = False
        return RagAnswer("Deux semaines [1].", True, "m", [setup.doc])

    monkeypatch.setattr(rag_tool, "answer_question", answer)
    assert setup.run()["status"] == "denied"
    setup.authorize.assert_called_once()


def test_expired_budget():
    with pytest.raises(LLMUpstreamTimeout):
        rag_tool.BudgetProvider(Mock(), time.monotonic() - 1).remaining()
