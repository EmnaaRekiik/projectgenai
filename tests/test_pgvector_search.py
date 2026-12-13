"""Real pgvector behaviour: store 1024-dimension vectors and rank by cosine distance.

Runs only on PostgreSQL (TEST_DATABASE_URL); skipped on SQLite where the column is plain text.
"""
import hashlib
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.models import Document, DocumentChunk, DocumentVersion, Institution
from app.models.document import EMBEDDING_DIMENSIONS


def unit(index):
    vec = [0.0] * EMBEDDING_DIMENSIONS
    vec[index] = 1.0
    return vec


@pytest.fixture
def pg(client, test_engine):
    if test_engine.dialect.name != "postgresql":
        pytest.skip("pgvector needs PostgreSQL (set TEST_DATABASE_URL)")
    with sessionmaker(bind=test_engine, expire_on_commit=False)() as session:
        yield session


def test_nearest_chunk_by_cosine_distance(pg):
    inst = Institution(code=f"I{uuid.uuid4().hex[:6]}", name="Institute")
    pg.add(inst)
    pg.flush()
    doc = Document(title="Brochure", institution_id=inst.id, status="PUBLISHED")
    pg.add(doc)
    pg.flush()
    ver = DocumentVersion(document_id=doc.id, version_number=1, storage_path="d/1.pdf", original_filename="b.pdf",
                          mime_type="application/pdf", size_bytes=10, sha256=hashlib.sha256(b"v").hexdigest(),
                          is_current=True)
    pg.add(ver)
    pg.flush()
    for i, text in enumerate(["frais", "admission", "durée"]):
        pg.add(DocumentChunk(document_version_id=ver.id, chunk_index=i, content=text,
                             content_hash=hashlib.sha256(text.encode()).hexdigest(),
                             embedding=unit(i), embedding_model="bge-m3"))
    pg.commit()
    query = unit(1)
    nearest = pg.execute(
        select(DocumentChunk.content).where(DocumentChunk.document_version_id == ver.id)
        .order_by(DocumentChunk.embedding.cosine_distance(query)).limit(1)).scalar_one()
    assert nearest == "admission"
