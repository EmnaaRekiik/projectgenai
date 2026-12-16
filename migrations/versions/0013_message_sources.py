"""Sourced chat answers: references of the documents used, stored with the assistant message (additive).

Revision ID: 0013_message_sources
Revises: 0012_pgvector_embeddings
"""
import sqlalchemy as sa
from alembic import op

revision = "0013_message_sources"
down_revision = "0012_pgvector_embeddings"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("conversation_messages", sa.Column("sources", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("conversation_messages") as batch:
        batch.drop_column("sources")
