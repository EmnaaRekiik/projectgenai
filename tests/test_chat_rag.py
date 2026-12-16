"""Sourced answers inside the stored chat: references are saved with the assistant message.

Disabled by default (RAG_IN_CHAT). When enabled and no passage is relevant, the plain orientation chat answers.
"""
import uuid

from app.api.routers.rag import get_optional_embedder
from app.main import app
from app.rag import answer as answer_module
from app.rag.embeddings import EmbeddingError, FakeEmbedder
from app.rag.indexing import SearchHit
from tests.test_chat import StubLLM, chat, connected, history, new_session


def hit(text="Les frais sont de 9 000 DT par an."):
    return SearchHit(uuid.uuid4(), uuid.uuid4(), "Grille des frais", 1, 2, "Montants", text, 0.8)


def enable_rag(client, monkeypatch, hits=None, error=None, llm_answer="Les frais sont de 9 000 DT par an [1]."):
    fake = connected(client, StubLLM(llm_answer))
    app.dependency_overrides[get_optional_embedder] = lambda: FakeEmbedder()

    def searcher(*args, **kwargs):
        if error:
            raise error
        return hits if hits is not None else []

    monkeypatch.setattr(answer_module, "search_passages", searcher)
    return fake


def test_chat_without_rag_has_no_sources(client):
    connected(client)
    session = new_session(client)
    reply = chat(client, session, "Salem")
    assert reply.status_code == 201, reply.text
    body = reply.json()
    assert body["grounded"] is None and body["assistant_message"]["sources"] is None


def test_sourced_answer_is_saved_with_its_references(client, monkeypatch):
    fake = enable_rag(client, monkeypatch, hits=[hit(), hit("Autre passage")])
    session = new_session(client)
    reply = chat(client, session, "Quels sont les frais ?")
    assert reply.status_code == 201, reply.text
    body = reply.json()
    assert body["grounded"] is True
    sources = body["assistant_message"]["sources"]
    assert [s["cited"] for s in sources] == [True, False] and sources[0]["title"] == "Grille des frais"
    assert body["user_message"]["sources"] is None
    stored = history(client, session)
    assert stored[1]["role"] == "assistant" and stored[1]["sources"][0]["page_number"] == 2
    assert stored[0]["sources"] is None
    assert len(fake.calls) == 1


def test_no_relevant_passage_falls_back_to_the_plain_orientation_chat(client, monkeypatch):
    fake = enable_rag(client, monkeypatch, hits=[], llm_answer="Marhba! Chnowa t7eb ta9ra?")
    session = new_session(client)
    reply = chat(client, session, "Bonjour")
    assert reply.status_code == 201, reply.text
    body = reply.json()
    assert body["assistant_message"]["content"].startswith("Marhba") and body["grounded"] is None
    assert body["assistant_message"]["sources"] is None and len(fake.calls) == 1


def test_model_refusal_stays_a_refusal_and_does_not_fall_back(client, monkeypatch):
    fake = enable_rag(client, monkeypatch, hits=[hit()], llm_answer="[AUCUNE_INFO]")
    session = new_session(client)
    reply = chat(client, session, "Quel est le salaire moyen ?")
    body = reply.json()
    assert reply.status_code == 201, reply.text
    assert body["grounded"] is False and "pas trouvé" in body["assistant_message"]["content"]
    assert body["assistant_message"]["sources"] is None and len(fake.calls) == 1


def test_embedding_outage_falls_back_to_the_plain_chat(client, monkeypatch):
    fake = enable_rag(client, monkeypatch, error=EmbeddingError("down"), llm_answer="Réponse d'orientation")
    session = new_session(client)
    reply = chat(client, session, "Quels sont les frais ?")
    assert reply.status_code == 201, reply.text
    assert reply.json()["assistant_message"]["content"] == "Réponse d'orientation" and len(fake.calls) == 1
