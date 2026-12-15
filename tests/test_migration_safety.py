"""Guards against mistakes that SQLite hides but PostgreSQL rejects at startup."""

import re
from pathlib import Path

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.db.base import Base

VERSIONS = Path(__file__).resolve().parents[1] / "migrations" / "versions"


def test_alembic_revision_ids_fit_the_32_character_version_column():
    # alembic_version.version_num is VARCHAR(32): a longer id makes `alembic upgrade` fail on PostgreSQL.
    for path in VERSIONS.glob("*.py"):
        revision = re.search(
            r'^revision = "([^"]+)"', path.read_text(encoding="utf-8"), re.M
        ).group(1)
        assert len(revision) <= 32, (
            f"{path.name}: revision id '{revision}' is {len(revision)} characters"
        )


def test_migration_graph_has_one_root_one_head_and_no_gaps():
    # Branching is expected after integrating independent Sprint 2 histories.
    # Check the entire DAG, including parent existence, cycles and a single head.
    from alembic.script import ScriptDirectory

    script = ScriptDirectory(str(VERSIONS.parent))
    revisions = list(script.walk_revisions())
    ids = {r.revision for r in revisions}
    assert len(ids) == len(revisions)
    assert len(script.get_bases()) == 1
    assert script.get_heads() == ["0017_sprint2_merge"]
    parents = {}
    for r in revisions:
        p = r.down_revision
        parents[r.revision] = (p,) if isinstance(p, str) else tuple(p or ())
        assert set(parents[r.revision]) <= ids
    done, active = set(), set()

    def visit(node):
        assert node not in active, "migration cycle"
        if node in done:
            return
        active.add(node)
        for parent in parents[node]:
            visit(parent)
        active.remove(node)
        done.add(node)

    visit(script.get_current_head())
    assert done == ids, "disconnected migration history"
    assert set(parents[script.get_current_head()]) == {
        "0012_pgvector_embeddings",
        "0013_agent_member3",
        "0016_interview_workflow",
    }


def test_constraint_and_index_names_fit_postgresql_63_character_limit():
    for table in Base.metadata.tables.values():
        names = [c.name for c in table.constraints if c.name] + [
            i.name for i in table.indexes if i.name
        ]
        for name in names:
            assert len(name) <= 63, f"{table.name}: '{name}' exceeds 63 characters"
