"""SA-45/46/50/53: indexing contract with the ingestion worker, and visibility-filtered search."""
import hashlib
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.models import Document, DocumentChunk, DocumentVersion, Institution
from app.models.document import EMBEDDING_DIMENSIONS
from app.rag.chunking import TextBlock
from app.rag.embeddings import FakeEmbedder
from app.rag.indexing import (
    IndexingError,
    delete_document_passages,
    index_version,
    replace_version_passages,
    search_passages,
)

EMB = FakeEmbedder(dimensions=EMBEDDING_DIMENSIONS)
FEES = [TextBlock("Les frais de scolarité annuels sont payables en dinars tunisiens en deux tranches.", page=3, section="Frais")]
ADMISSION = [TextBlock("L'admission se fait sur dossier puis entretien oral devant le jury.", page=1, section="Admission")]


@pytest.fixture
def db(client, test_engine):
    with sessionmaker(bind=test_engine, expire_on_commit=False)() as session:
        yield session


@pytest.fixture
def inst(db):
    inst = Institution(code=f"I{uuid.uuid4().hex[:6]}", name="Institute")
    db.add(inst)
    db.commit()
    return inst


def make_doc(db, inst, status="PUBLISHED", title="Brochure"):
    doc = Document(title=title, institution_id=inst.id, status=status)
    db.add(doc)
    db.flush()
    return doc


def make_version(db, doc, n=1, current=True):
    ver = DocumentVersion(document_id=doc.id, version_number=n, storage_path=f"d/{doc.id}/{n}.pdf", original_filename="b.pdf",
                          mime_type="application/pdf", size_bytes=10, sha256=hashlib.sha256(f"{doc.id}{n}".encode()).hexdigest(),
                          is_current=current)
    db.add(ver)
    db.flush()
    return ver


def count(db, version=None):
    stmt = select(func.count()).select_from(DocumentChunk)
    if version is not None:
        stmt = stmt.where(DocumentChunk.document_version_id == version.id)
    return db.scalar(stmt)


def test_index_version_writes_passages_with_source_and_model(db, inst):
    ver = make_version(db, make_doc(db, inst))
    assert index_version(db, EMB, ver.id, FEES) == 1
    chunk = db.scalars(select(DocumentChunk).where(DocumentChunk.document_version_id == ver.id)).one()
    assert (chunk.page_number, chunk.section_title, chunk.embedding_model) == (3, "Frais", "fake-hash")
    assert chunk.embedded_at is not None and len(chunk.embedding) == EMBEDDING_DIMENSIONS


def test_running_twice_creates_no_duplicates(db, inst):
    ver = make_version(db, make_doc(db, inst))
    index_version(db, EMB, ver.id, FEES + ADMISSION)
    assert index_version(db, EMB, ver.id, FEES + ADMISSION) == 0
    assert count(db, ver) == 2


def test_changed_text_replaces_the_passages_of_the_version(db, inst):
    ver = make_version(db, make_doc(db, inst))
    index_version(db, EMB, ver.id, FEES + ADMISSION)
    assert index_version(db, EMB, ver.id, ADMISSION) == 1
    assert count(db, ver) == 1


def test_wrong_dimension_is_rejected_and_leaves_index_unchanged(db, inst):
    ver = make_version(db, make_doc(db, inst))
    index_version(db, EMB, ver.id, FEES)
    with pytest.raises(IndexingError, match="1024"):
        index_version(db, FakeEmbedder(dimensions=64), ver.id, ADMISSION)
    assert count(db, ver) == 1


def test_unknown_version_is_rejected(db):
    with pytest.raises(IndexingError):
        index_version(db, EMB, uuid.uuid4(), FEES)


def test_delete_document_passages_removes_every_version(db, inst):
    doc = make_doc(db, inst)
    v1, v2 = make_version(db, doc, 1, current=False), make_version(db, doc, 2)
    index_version(db, EMB, v1.id, FEES)
    index_version(db, EMB, v2.id, ADMISSION)
    other = make_version(db, make_doc(db, inst, title="Autre"))
    index_version(db, EMB, other.id, FEES)
    assert delete_document_passages(db, doc.id) == 2
    assert count(db) == 1 and count(db, other) == 1


def test_replace_version_drops_old_passages_and_keeps_new(db, inst):
    doc = make_doc(db, inst)
    v1 = make_version(db, doc, 1, current=False)
    index_version(db, EMB, v1.id, FEES)
    v2 = make_version(db, doc, 2)
    assert replace_version_passages(db, EMB, doc.id, v2.id, ADMISSION) == 1
    assert count(db, v1) == 0 and count(db, v2) == 1


def test_replace_version_rejects_a_version_of_another_document(db, inst):
    doc, other = make_doc(db, inst), make_doc(db, inst, title="Autre")
    ver = make_version(db, other)
    with pytest.raises(IndexingError):
        replace_version_passages(db, EMB, doc.id, ver.id, FEES)


# ---- search: needs pgvector (PostgreSQL) ----------------------------------------------------------

@pytest.fixture
def pg(db, test_engine):
    if test_engine.dialect.name != "postgresql":
        pytest.skip("pgvector needs PostgreSQL (set TEST_DATABASE_URL)")
    return db


def index(db, inst, blocks, **doc_kw):
    doc = make_doc(db, inst, **doc_kw)
    ver = make_version(db, doc)
    index_version(db, EMB, ver.id, blocks)
    return doc, ver


def test_search_returns_best_passage_with_source(pg, inst):
    index(pg, inst, FEES, title="Frais")
    index(pg, inst, ADMISSION, title="Admission")
    hits = search_passages(pg, EMB, "frais de scolarité en dinars tunisiens", institution_id=inst.id)
    assert hits[0].document_title == "Frais" and hits[0].page_number == 3 and hits[0].section_title == "Frais"
    assert hits[0].score > hits[1].score


def test_search_never_returns_unpublished_deleted_or_superseded(pg, inst):
    from datetime import datetime, timezone
    index(pg, inst, FEES, title="Brouillon", status="DRAFT")
    index(pg, inst, FEES, title="Archive", status="ARCHIVED")
    gone, _ = index(pg, inst, FEES, title="Supprime")
    gone.deleted_at = datetime.now(timezone.utc)
    doc, old = index(pg, inst, FEES, title="Ancienne version")
    old.is_current = False
    pg.flush()
    assert search_passages(pg, EMB, "frais de scolarité", institution_id=inst.id) == []


def test_search_filters_by_institution_and_removes_duplicates(pg, inst):
    other = Institution(code=f"O{uuid.uuid4().hex[:6]}", name="Autre")
    pg.add(other)
    pg.flush()
    index(pg, inst, FEES, title="A")
    index(pg, inst, FEES, title="B (meme texte)")
    index(pg, other, FEES, title="Autre etablissement")
    hits = search_passages(pg, EMB, "frais de scolarité", institution_id=inst.id, limit=5)
    assert len(hits) == 1  # same text twice in the institution -> once


def test_search_empty_question_and_min_score(pg, inst):
    index(pg, inst, FEES)
    assert search_passages(pg, EMB, "   ") == []
    assert search_passages(pg, EMB, "rendez-vous entretien", institution_id=inst.id, min_score=0.9) == []
