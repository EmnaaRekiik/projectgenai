"""SA-57/58 - measure document retrieval quality on a small fictional corpus.

What it does (no LLM call, so it is fast and repeatable):
  1. creates a temporary institution RAGEVAL with the documents of evaluation/rag/corpus (PUBLISHED),
  2. for each chunk size, indexes them with the chosen embedding model,
  3. asks every question of evaluation/rag/questions.jsonl and checks whether a passage that contains the
     expected sentence is ranked first (hit@1) or in the first 3 (hit@3),
  4. for questions the corpus cannot answer, checks that no passage passes the score threshold,
  5. removes everything it created.

Usage (PowerShell, database published on 127.0.0.1:55432, Ollama running with bge-m3):
    python scripts/rag_eval.py --base-url http://127.0.0.1:11434 --model bge-m3
The database address is read from the environment variable DATABASE_URL if set, otherwise built from POSTGRES_USER,
POSTGRES_PASSWORD, POSTGRES_DB and POSTGRES_HOST_PORT in .env (never printed).
Dry run without Ollama (mechanics only, the numbers mean nothing): add --fake
Only rows tagged RAGEVAL are created and deleted; your real data is never touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app.models import Document, DocumentChunk, DocumentVersion, Institution  # noqa: E402
from app.models.document import EMBEDDING_DIMENSIONS  # noqa: E402
from app.rag.chunking import TextBlock  # noqa: E402
from app.rag.embeddings import EmbeddingError, FakeEmbedder, OllamaEmbedder  # noqa: E402
from app.rag.indexing import IndexingError, index_version, search_passages  # noqa: E402
from app.rag.query import expand_query  # noqa: E402

CORPUS = ROOT / "evaluation" / "rag" / "corpus"
QUESTIONS = ROOT / "evaluation" / "rag" / "questions.jsonl"
CODE = "RAGEVAL"
THRESHOLDS = [0.0, 0.2, 0.3, 0.4, 0.5, 0.6]
HEADING = re.compile(r"^##\s*Page\s+(\d+)\s*\|\s*(.+)$")


def load_blocks(path: Path) -> tuple[str, list[TextBlock]]:
    title, blocks, current = path.stem.replace("_", " "), [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        match = HEADING.match(line)
        if match:
            if current:
                blocks.append(current)
            current = {"page": int(match.group(1)), "section": match.group(2).strip(), "text": []}
        elif current is not None:
            current["text"].append(line)
    if current:
        blocks.append(current)
    return title, [TextBlock("\n".join(b["text"]).strip(), b["page"], b["section"]) for b in blocks]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace(" ", " ")).strip()


def cleanup(db) -> None:
    inst = db.scalar(select(Institution).where(Institution.code == CODE))
    if inst is None:
        return
    doc_ids = select(Document.id).where(Document.institution_id == inst.id)
    ver_ids = select(DocumentVersion.id).where(DocumentVersion.document_id.in_(doc_ids))
    db.execute(delete(DocumentChunk).where(DocumentChunk.document_version_id.in_(ver_ids)))
    db.execute(delete(DocumentVersion).where(DocumentVersion.document_id.in_(doc_ids)))
    db.execute(delete(Document).where(Document.institution_id == inst.id))
    db.execute(delete(Institution).where(Institution.id == inst.id))
    db.commit()


def index_corpus(db, embedder, max_chars: int, overlap: int):
    cleanup(db)
    inst = Institution(code=CODE, name="Evaluation RAG (temporaire)")
    db.add(inst)
    db.flush()
    chunks = 0
    for path in sorted(CORPUS.glob("*.md")):
        title, blocks = load_blocks(path)
        doc = Document(title=title, institution_id=inst.id, status="PUBLISHED", doc_type="OTHER", language="fr")
        db.add(doc)
        db.flush()
        ver = DocumentVersion(document_id=doc.id, version_number=1, storage_path=f"rageval/{path.name}",
                              original_filename=path.name, mime_type="text/markdown", size_bytes=max(1, path.stat().st_size),
                              sha256=hashlib.sha256(path.read_bytes()).hexdigest(), is_current=True)
        db.add(ver)
        db.flush()
        chunks += index_version(db, embedder, ver.id, blocks, max_chars=max_chars, overlap_chars=overlap)
    db.commit()
    return inst, chunks


def evaluate(db, embedder, inst, questions, expand=False):
    rows = []
    for q in questions:
        text = expand_query(q["q"]) if expand else q["q"]
        hits = search_passages(db, embedder, text, institution_id=inst.id, limit=5, min_score=0.0)
        rank = None
        if q["expect"]:
            for i, hit in enumerate(hits, start=1):
                if all(norm(e) in norm(hit.content) for e in q["expect"]):
                    rank = i
                    break
        rows.append({"id": q["id"], "lang": q["lang"], "answerable": bool(q["expect"]), "rank": rank,
                     "top_score": hits[0].score if hits else 0.0})
    return rows


def summarise(rows):
    detail = [{"id": r["id"], "lang": r["lang"], "answerable": r["answerable"], "rank": r["rank"],
               "top_score": round(r["top_score"], 3)} for r in rows]
    answerable = [r for r in rows if r["answerable"]]
    by_lang = defaultdict(list)
    for r in answerable:
        by_lang[r["lang"]].append(r)
    summary = {"hit1": sum(r["rank"] == 1 for r in answerable), "hit3": sum(r["rank"] is not None and r["rank"] <= 3
                                                                           for r in answerable),
               "answerable": len(answerable), "rows": detail, "by_lang": {
        lang: [len(v), sum(r["rank"] == 1 for r in v), sum(r["rank"] is not None and r["rank"] <= 3 for r in v)]
        for lang, v in by_lang.items()}, "thresholds": []}
    unanswerable = [r for r in rows if not r["answerable"]]
    for t in THRESHOLDS:
        answered = sum(r["rank"] is not None and r["rank"] <= 3 and r["top_score"] >= t for r in answerable)
        refused = sum(r["top_score"] < t for r in unanswerable)
        summary["thresholds"].append({"min_score": t, "answerable_kept": answered, "unanswerable_refused": refused,
                                      "answerable": len(answerable), "unanswerable": len(unanswerable)})
    return summary


_VARIABLE = re.compile(r"\$\$|\$\{(\w+)(?::?-([^}]*))?\}|\$(\w+)")


def compose_interpolate(value: str, values: dict[str, str]) -> str:
    """Same rule as Docker Compose: $$ is a literal $, $NAME / ${NAME} are replaced (empty when unknown)."""
    def replace(match: re.Match) -> str:
        if match.group(0) == "$$":
            return "$"
        name, default = match.group(1) or match.group(3), match.group(2)
        return values.get(name) or os.environ.get(name) or (default or "")
    return _VARIABLE.sub(replace, value)


def database_url(env_file: Path) -> str | None:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if not env_file.exists():
        return None
    values = {}
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip('"').strip("'")
    values = {k: compose_interpolate(v, values) for k, v in values.items()}
    user, password, name = values.get("POSTGRES_USER"), values.get("POSTGRES_PASSWORD"), values.get("POSTGRES_DB")
    if not (user and password and name):
        return None
    port = values.get("POSTGRES_HOST_PORT", "55432")
    return f"postgresql+psycopg://{quote(user, safe='')}:{quote(password, safe='')}@127.0.0.1:{port}/{quote(name, safe='')}"


def show(title: str, summary: dict) -> None:
    print(f"\n--- {title} : hit@1 {summary['hit1']}/{summary['answerable']}  hit@3 {summary['hit3']}/{summary['answerable']}")
    for lang, (n, h1, h3) in summary["by_lang"].items():
        print(f"   {lang:8s} hit@1 {h1}/{n}   hit@3 {h3}/{n}")
    missed = [r for r in summary["rows"] if r["answerable"] and (r["rank"] is None or r["rank"] > 1)]
    if missed:
        print("   Pas en 1re position : " + ", ".join(
            f"{r['id']}({r['lang']}, " + ("absent" if r["rank"] is None else f"rang {r['rank']}") + f", {r['top_score']:.2f})"
            for r in missed))
    off = sorted((r for r in summary["rows"] if not r["answerable"]), key=lambda r: -r["top_score"])
    print("   Hors-sujet, meilleur score : " + ", ".join(f"{r['id']}={r['top_score']:.2f}" for r in off))
    print("   seuil  réponses gardées  hors-sujet refusés")
    for t in summary["thresholds"]:
        print(f"   {t['min_score']:.2f}   {t['answerable_kept']:>2}/{t['answerable']:<2}            "
              f"{t['unanswerable_refused']}/{t['unanswerable']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", default="bge-m3")
    parser.add_argument("--fake", action="store_true", help="hash-based fake embeddings: mechanics only")
    parser.add_argument("--chunk-sizes", default="500,900,1400")
    parser.add_argument("--questions", type=Path, default=QUESTIONS,
                        help="questions file (evaluation/rag/questions_holdout.jsonl = unseen questions)")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation" / "results" / "rag")
    args = parser.parse_args()
    url = database_url(args.env_file)
    if not url:
        print("Adresse de la base introuvable : définis DATABASE_URL ou renseigne POSTGRES_USER, POSTGRES_PASSWORD "
              "et POSTGRES_DB dans .env.")
        return 2
    embedder = FakeEmbedder(EMBEDDING_DIMENSIONS) if args.fake else OllamaEmbedder(args.base_url, args.model, timeout_seconds=180)
    questions = [json.loads(line) for line in args.questions.read_text(encoding="utf-8").splitlines() if line.strip()]
    engine = create_engine(url, pool_pre_ping=True)
    report = {"model": embedder.model, "date": datetime.now().isoformat(timespec="seconds"), "runs": []}
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        try:
            for size in [int(s) for s in args.chunk_sizes.split(",")]:
                overlap = min(120, size // 5)
                inst, chunks = index_corpus(db, embedder, size, overlap)
                plain = summarise(evaluate(db, embedder, inst, questions))
                widened = summarise(evaluate(db, embedder, inst, questions, expand=True))
                for summary in (plain, widened):
                    summary.update({"max_chars": size, "overlap": overlap, "chunks": chunks})
                report["runs"].append({"max_chars": size, "overlap": overlap, "chunks": chunks,
                                       "plain": plain, "glossary": widened})
                print(f"\n=== Taille {size} (chevauchement {overlap}, {chunks} passages) ===")
                show("Recherche simple", plain)
                show("Recherche avec glossaire derja/arabizi", widened)
        except (EmbeddingError, IndexingError) as exc:
            print(f"ECHEC embeddings : {exc}")
            db.rollback()
            cleanup(db)
            return 1
        except OperationalError as exc:
            print("ECHEC base de données : connexion refusée ou identifiants incorrects.")
            print("Vérifie que `docker compose ps` montre la base « healthy » sur le port 55432 et que .env est le bon.")
            print(str(exc.orig).splitlines()[0] if exc.orig else "")
            return 1
        else:
            db.rollback()
            cleanup(db)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out = args.output_dir / f"rag_{datetime.now():%Y%m%d_%H%M%S}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nRésultats écrits dans {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
