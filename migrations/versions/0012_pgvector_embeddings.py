"""pgvector: embedding column and HNSW cosine index on document chunks (additive, PostgreSQL only).

Revision ID: 0012_pgvector_embeddings
Revises: 0011_payment_terms_validity

The dimension (1024) is the one of bge-m3, chosen with scripts/compare_embeddings.py.
The database image must provide the extension (pgvector/pgvector:pg16), see docs/DECISION_PGVECTOR.md.
Existing chunks keep a NULL embedding until the indexing job fills it.
"""
import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "0012_pgvector_embeddings"
down_revision = "0011_payment_terms_validity"
branch_labels = None
depends_on = None

DIMENSIONS = 1024


def _is_postgres():
    return op.get_bind().dialect.name == "postgresql"


def upgrade():
    if _is_postgres():
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
        column = sa.Column("embedding", Vector(DIMENSIONS))
    else:  # SQLite (unit tests only): same column name, no vector type
        column = sa.Column("embedding", sa.Text())
    op.add_column("document_chunks", column)
    if _is_postgres():
        op.create_index("ix_document_chunk_embedding_hnsw", "document_chunks", ["embedding"],
                        postgresql_using="hnsw", postgresql_ops={"embedding": "vector_cosine_ops"})


def downgrade():
    if _is_postgres():
        op.drop_index("ix_document_chunk_embedding_hnsw", table_name="document_chunks")
    with op.batch_alter_table("document_chunks") as batch:
        batch.drop_column("embedding")
    # The extension is left installed: other objects may use it.
