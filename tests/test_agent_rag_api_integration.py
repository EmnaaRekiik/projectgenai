"""Real pgvector retrieval and persisted visitor chat, with deterministic model/embedding doubles."""

import hashlib
import uuid

import pytest
from sqlalchemy.orm import Session

from app.agent import rag_tool
from app.llm.provider import GeneratedReply
from app.models import Document, DocumentChunk, DocumentVersion, Institution
from app.models.document import EMBEDDING_DIMENSIONS
from tests import test_agent_member3 as agent_helpers
from tests.test_agent_member3 import BASE, turn, visitor

planner = agent_helpers.planner


def test_agent_rag_cited_turn_persists(client, institution, planner, monkeypatch, test_engine):
    if test_engine.dialect.name != "postgresql":
        pytest.skip("Integration retrieval requires PostgreSQL/pgvector")
    vector = [1.0] + [0.0] * (EMBEDDING_DIMENSIONS - 1)
    with Session(test_engine) as db:
        other = Institution(code="ISB", name="Other test institution")
        db.add(other)
        db.flush()
        for inst, title, content in [
            (uuid.UUID(institution["id"]), "Reglement test IIT", "Le délai est de deux semaines."),
            (other.id, "Reglement test ISB", "Le délai est de huit semaines."),
        ]:
            doc = Document(title=title, institution_id=inst, status="PUBLISHED")
            db.add(doc)
            db.flush()
            if inst == uuid.UUID(institution["id"]):
                document_id = doc.id
            ver = DocumentVersion(
                document_id=doc.id,
                version_number=1,
                storage_path=f"{doc.id}/1.pdf",
                original_filename="test.pdf",
                mime_type="application/pdf",
                size_bytes=10,
                sha256=hashlib.sha256(title.encode()).hexdigest(),
                is_current=True,
            )
            db.add(ver)
            db.flush()
            db.add(
                DocumentChunk(
                    document_version_id=ver.id,
                    chunk_index=0,
                    content=content,
                    content_hash=hashlib.sha256(content.encode()).hexdigest(),
                    embedding=vector,
                    embedding_model="bge-m3",
                )
            )
        db.commit()

    class Embedder:
        model = "bge-m3"

        def __init__(self, *args, **kwargs):
            self.timeout_seconds = 30

        def embed(self, texts):
            return [vector for _ in texts]

    monkeypatch.setattr(rag_tool, "OllamaEmbedder", Embedder)
    original = planner.generate

    def generate(messages, settings):
        if "Outils autorisés" in messages[0].content:
            return original(messages, settings)
        context = " ".join(m.content for m in messages)
        assert "deux semaines" in context
        assert "huit semaines" not in context
        return GeneratedReply("Deux semaines [1].", "test-model")

    monkeypatch.setattr(planner, "generate", generate)
    path, headers = visitor(client)
    r = turn(
        client, path, headers, planner, "ask_official_documents", question="Quel est le délai IIT ?"
    )
    assert r["status"] == "answered"
    assert r["action"] is None
    assert r["data"]["sources"][0]["document_id"] == str(document_id)
    session_id = r["reply"]["session_id"]
    result = client.get(BASE + f"/visitor/sessions/{session_id}/messages", headers=headers)
    assert result.status_code == 200, result.text
    messages = result.json()["items"]
    assert len(messages) == 2
    assert "Reglement test IIT" in messages[-1]["content"]
