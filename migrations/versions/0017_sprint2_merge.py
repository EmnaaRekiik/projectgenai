"""Join Sprint 2 migration histories without rewriting any existing revision.

A merge revision reconciles graph topology; database validation is still required.
"""

revision = "0017_sprint2_merge"
down_revision = ("0012_pgvector_embeddings", "0013_agent_member3", "0016_interview_workflow")
branch_labels = None
depends_on = None


def upgrade():
    pass


def downgrade():
    pass
