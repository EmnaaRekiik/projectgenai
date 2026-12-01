"""T12: scénarios de dialogue avec le LLM via l'API de chat.

Aucune vraie inférence : le modèle est simulé (objet de test) ou le transport HTTP est
remplacé par httpx.MockTransport. Les tests vérifient le contrat de l'API (statuts HTTP,
historique conservé, verrou libéré), pas la qualité des réponses du modèle (voir T10/T11).
"""

import httpx
import pytest

from app.core.config import get_settings
from app.llm import provider as model_provider
from app.llm.provider import GeneratedReply, LLMUpstreamTimeout, get_llm_client
from app.main import app
from tests.test_chat import StubLLM, chat, connected, history, new_session


class ScriptedLLM:
    """Modèle de test : une étape par appel, soit un texte, soit une exception à lever."""

    def __init__(self, steps):
        self.steps = list(steps)
        self.calls = []

    def generate(self, messages, settings):
        self.calls.append(messages)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return GeneratedReply(content=step, model="scripted-in-tests-only")


def wire_http(monkeypatch, handler):
    """Utilise le vrai client HTTP du fournisseur, avec un serveur simulé."""
    original_client = httpx.Client
    monkeypatch.setattr(
        model_provider.httpx,
        "Client",
        lambda **kw: original_client(transport=httpx.MockTransport(handler), **kw),
    )


# --- Scénario multi-tours (6 messages) ---------------------------------------------


def test_three_turn_scenario_keeps_order_and_full_context(client):
    fake = connected(
        client,
        ScriptedLLM(
            [
                "Marhba! Chnowa el bac mte3ek?",
                "Behi. Chnowa el matiere elli t7ebha?",
                "Tadhbat: l'informatique.",
            ]
        ),
    )
    session = new_session(client)
    questions = [
        "Salem, 3andi bac info",
        "Nheb nkamel fi l'informatique",
        "Rappelle-moi ce que j'ai dit",
    ]
    for question in questions:
        assert chat(client, session, question).status_code == 201

    saved = history(client, session)
    assert [m["sequence"] for m in saved] == [1, 2, 3, 4, 5, 6]
    assert [m["role"] for m in saved] == ["user", "assistant"] * 3
    assert [m["content"] for m in saved][::2] == questions
    third_prompt = fake.calls[2]
    assert third_prompt[0].role == "system"
    assert [(m.role, m.content) for m in third_prompt[1:]] == [
        ("user", questions[0]),
        ("assistant", "Marhba! Chnowa el bac mte3ek?"),
        ("user", questions[1]),
        ("assistant", "Behi. Chnowa el matiere elli t7ebha?"),
        ("user", questions[2]),
    ]


# --- Questions ambiguës ------------------------------------------------------------


@pytest.mark.parametrize(
    "message",
    [
        "ok",
        "Chnowa a7sen?",
        "؟",
        "Tnajem t3awenni? je sais pas",
        "نحب حاجة كيما هذيكا",
    ],
)
def test_ambiguous_message_reaches_model_unchanged_and_is_stored(client, message):
    fake = connected(client)
    session = new_session(client)
    assert chat(client, session, message).status_code == 201
    assert fake.calls[0][-1].content == message
    assert history(client, session)[0]["content"] == message


# --- Questions hors corpus : l'API ne doit rien inventer ---------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Quel est le prix exact de la licence en 2027 ?",
        "9addech frais d inscription IIT 2027?",
        "شنية شروط القبول الرسمية في ISB؟",
    ],
)
def test_out_of_corpus_question_gets_no_invented_source(client, question):
    fake = connected(client)
    session = new_session(client)
    response = chat(client, session, question)
    assert response.status_code == 201
    assert response.json()["catalogue_sources"] == []
    system = fake.calls[0][0].content
    assert "Aucun programme" in system
    assert "données vérifiées" in system.lower()
    assert "http" not in system


# --- Indisponibilité simulée par le transport HTTP réel ----------------------------


@pytest.mark.parametrize(
    ("mode", "expected_status"),
    [
        (500, 502),
        (429, 502),
        (503, 502),
        ("timeout", 504),
        ("connect", 502),
        ("bad_json", 502),
        ("no_choices", 502),
        ("empty_text", 502),
    ],
)
def test_model_unavailability_maps_to_clean_error_and_leaves_no_trace(
    client, monkeypatch, mode, expected_status
):
    connected(client)
    app.dependency_overrides.pop(get_llm_client)  # chemin de production
    state = {"mode": mode}

    def handler(request):
        current = state["mode"]
        if current == "timeout":
            raise httpx.ReadTimeout("too slow", request=request)
        if current == "connect":
            raise httpx.ConnectError("down", request=request)
        if isinstance(current, int):
            return httpx.Response(current, text="secret-key-abc")
        if current == "bad_json":
            return httpx.Response(200, text="not json")
        if current == "no_choices":
            return httpx.Response(200, json={"choices": []})
        if current == "empty_text":
            return httpx.Response(200, json={"choices": [{"message": {"content": "  "}}]})
        return httpx.Response(
            200, json={"model": "mock", "choices": [{"message": {"content": "Réponse OK"}}]}
        )

    wire_http(monkeypatch, handler)
    session = new_session(client)

    failed = chat(client, session, "première question")
    assert failed.status_code == expected_status
    assert "secret-key-abc" not in failed.text
    assert history(client, session) == []

    state["mode"] = None  # le modèle revient : le verrou doit être libre
    recovered = chat(client, session, "première question")
    assert recovered.status_code == 201
    assert [m["sequence"] for m in history(client, session)] == [1, 2]


def test_failure_in_the_middle_of_a_scenario_does_not_pollute_history(client):
    question = "deuxième question"
    fake = connected(
        client,
        ScriptedLLM(["Marhba", LLMUpstreamTimeout("timeout"), "Behi, 3awedt"]),
    )
    session = new_session(client)
    assert chat(client, session, "première question").status_code == 201
    assert chat(client, session, question).status_code == 504
    assert len(history(client, session)) == 2
    assert chat(client, session, question).status_code == 201
    assert [m["sequence"] for m in history(client, session)] == [1, 2, 3, 4]
    retried_prompt = fake.calls[2]
    assert [m.content for m in retried_prompt if m.content == question] == [question]


def test_message_limit_is_reported_before_calling_the_model(client):
    fake = connected(client, StubLLM())
    app.dependency_overrides[get_settings]().visitor_max_messages = 2
    session = new_session(client)
    assert chat(client, session, "un").status_code == 201
    assert chat(client, session, "deux").status_code == 409
    assert len(fake.calls) == 1
