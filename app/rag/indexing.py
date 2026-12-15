"""SA-45/46/50/53 - write passages with their embeddings, and search them.

Contract with the ingestion worker (docs/SPRINT2_CONTRAT.md). None of these functions commits:
the worker owns the transaction, so a failure leaves the index unchanged.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.document import EMBEDDING_DIMENSIONS, Document, DocumentChunk, DocumentVersion
from app.rag.chunking import (
    DEFAULT_MAX_CHARS,
    DEFAULT_OVERLAP_CHARS,
    Passage,
    TextBlock,
    chunk_blocks,
)
from app.rag.embeddings import Embedder, EmbeddingError


class IndexingError(Exception):
    pass


@dataclass(frozen=True)
class SearchHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    version_number: int
    page_number: int | None
    section_title: str | None
    content: str
    score: float  # cosine similarity: 1.0 identical, 0.0 unrelated


def _version(db: Session, version_id: uuid.UUID) -> DocumentVersion:
    version = db.get(DocumentVersion, version_id)
    if version is None:
        raise IndexingError("Unknown document version")
    return version


def _embed(embedder: Embedder, texts: list[str]) -> list[list[float]]:
    vectors = embedder.embed(texts)
    if len(vectors) != len(texts):
        raise IndexingError("Embedder returned a wrong number of vectors")
    if any(len(v) != EMBEDDING_DIMENSIONS for v in vectors):
        raise IndexingError(
            f"Embeddings must have {EMBEDDING_DIMENSIONS} dimensions (the database column size)"
        )
    return vectors


def index_version(
    db: Session,
    embedder: Embedder,
    document_version_id: uuid.UUID,
    blocks: list[TextBlock],
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> int:
    """(Re)build the passages of one version. Idempotent: running it twice leaves the same rows.

    Returns the number of passages written, or 0 when nothing had to change.
    """
    version = _version(db, document_version_id)
    passages: list[Passage] = chunk_blocks(blocks, max_chars=max_chars, overlap_chars=overlap_chars)
    existing = list(
        db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version.id)
            .order_by(DocumentChunk.chunk_index)
        )
    )
    unchanged = len(existing) == len(passages) and all(
        c.content_hash == p.content_hash
        and c.embedding is not None
        and c.embedding_model == embedder.model
        for c, p in zip(existing, passages)
    )
    if unchanged:
        return 0
    try:
        vectors = _embed(embedder, [p.content for p in passages]) if passages else []
    except EmbeddingError as exc:
        raise IndexingError(str(exc)) from exc
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_version_id == version.id))
    db.flush()
    now = datetime.now(timezone.utc)
    for passage, vector in zip(passages, vectors):
        db.add(
            DocumentChunk(
                document_version_id=version.id,
                chunk_index=passage.chunk_index,
                content=passage.content,
                content_hash=passage.content_hash,
                page_number=passage.page_number,
                section_title=passage.section_title,
                token_count=passage.token_count,
                embedding=vector,
                embedding_model=embedder.model,
                embedded_at=now,
            )
        )
    db.flush()
    return len(passages)


def delete_document_passages(db: Session, document_id: uuid.UUID) -> int:
    """Remove every passage of a document (all versions). Used when a document is withdrawn."""
    version_ids = select(DocumentVersion.id).where(DocumentVersion.document_id == document_id)
    result = db.execute(
        delete(DocumentChunk).where(DocumentChunk.document_version_id.in_(version_ids))
    )
    db.flush()
    return result.rowcount or 0


def replace_version_passages(
    db: Session,
    embedder: Embedder,
    document_id: uuid.UUID,
    new_version_id: uuid.UUID,
    blocks: list[TextBlock],
) -> int:
    """Index the new version, then drop the passages of the document's older versions."""
    version = _version(db, new_version_id)
    if version.document_id != document_id:
        raise IndexingError("The version does not belong to this document")
    written = index_version(db, embedder, new_version_id, blocks)
    old_versions = select(DocumentVersion.id).where(
        DocumentVersion.document_id == document_id, DocumentVersion.id != new_version_id
    )
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_version_id.in_(old_versions)))
    db.flush()
    return written


def search_passages(
    db: Session,
    embedder: Embedder,
    question: str,
    institution_id: uuid.UUID | None = None,
    program_id: uuid.UUID | None = None,
    limit: int = 5,
    min_score: float = 0.0,
    *,
    institution_ids: tuple[uuid.UUID, ...] | None = None,
) -> list[SearchHit]:
    """Most relevant passages among published documents only (PostgreSQL + pgvector).

    Visibility is applied in the same SQL query as the ranking: a draft, archived, deleted or
    superseded passage can never be returned. Identical passages are returned once.
    """
    if not question.strip() or limit < 1:
        return []
    try:
        query_vector = _embed(embedder, [question])[0]
    except EmbeddingError as exc:
        raise IndexingError(str(exc)) from exc
    distance = DocumentChunk.embedding.cosine_distance(query_vector)
    stmt = (
        select(DocumentChunk, Document, DocumentVersion, distance.label("distance"))
        .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(
            Document.status == "PUBLISHED",
            Document.deleted_at.is_(None),
            DocumentVersion.is_current.is_(True),
            DocumentChunk.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(limit * 4)  # headroom for duplicates removed below
    )
    if institution_ids is not None:
        stmt = stmt.where(Document.institution_id.in_(institution_ids))
    if institution_id is not None:
        stmt = stmt.where(Document.institution_id == institution_id)
    if program_id is not None:
        stmt = stmt.where(Document.program_id == program_id)
    hits, seen = [], set()
    for chunk, document, version, dist in db.execute(stmt):
        score = 1.0 - float(dist)
        if score < min_score or chunk.content_hash in seen:
            continue
        seen.add(chunk.content_hash)
        hits.append(
            SearchHit(
                chunk.id,
                document.id,
                document.title,
                version.version_number,
                chunk.page_number,
                chunk.section_title,
                chunk.content,
                round(score, 4),
            )
        )
        if len(hits) == limit:
            break
    return hits
