"""Compare embedding models on a small French / Arabic / derja / arabizi probe (Sprint 2, SA-45/46).

Usage (Ollama running, models pulled):
    ollama pull bge-m3
    ollama pull nomic-embed-text
    python scripts/compare_embeddings.py --base-url http://127.0.0.1:11434 --model bge-m3 --model nomic-embed-text

For each model it prints the vector dimension, the time, and for each language the share of
queries whose expected passage is ranked 1st (top1) or in the first 3 (top3).
The probe is tiny (14 queries): it only filters out unusable models; it does not prove quality.
Pick the model, then write the pgvector migration with that dimension.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.rag.embeddings import EmbeddingError, OllamaEmbedder, cosine  # noqa: E402

PROBE = Path(__file__).resolve().parents[1] / "evaluation" / "embedding_probe.json"


def run(base_url: str, model: str, probe: dict) -> dict:
    embedder = OllamaEmbedder(base_url, model)
    start = time.perf_counter()
    passages = probe["passages"]
    queries = probe["queries"]
    p_vecs = embedder.embed([p["text"] for p in passages])
    q_vecs = embedder.embed([q["text"] for q in queries])
    elapsed = time.perf_counter() - start
    per_lang = defaultdict(lambda: [0, 0, 0])
    for query, qv in zip(queries, q_vecs):
        ranked = sorted(range(len(passages)), key=lambda i: cosine(qv, p_vecs[i]), reverse=True)
        ids = [passages[i]["id"] for i in ranked]
        stats = per_lang[query["lang"]]
        stats[0] += 1
        stats[1] += ids[0] == query["expected"]
        stats[2] += query["expected"] in ids[:3]
    return {"model": model, "dimension": len(p_vecs[0]), "seconds": round(elapsed, 1), "per_lang": dict(per_lang)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434")
    parser.add_argument("--model", action="append", required=True)
    parser.add_argument("--output", type=Path, help="optional JSON file for the results")
    args = parser.parse_args()
    probe = json.loads(PROBE.read_text(encoding="utf-8"))
    results = []
    for model in args.model:
        try:
            result = run(args.base_url, model, probe)
        except EmbeddingError as exc:
            print(f"{model}: ECHEC ({exc}). Verifie : ollama list (modele present ?), ollama --version.")
            continue
        results.append(result)
        total = [sum(v[i] for v in result["per_lang"].values()) for i in range(3)]
        print(f"\n{model}  dimension={result['dimension']}  duree={result['seconds']} s  top1={total[1]}/{total[0]}  top3={total[2]}/{total[0]}")
        for lang, (n, top1, top3) in result["per_lang"].items():
            print(f"   {lang:8s} top1 {top1}/{n}   top3 {top3}/{n}")
    if args.output:
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if results else 1


if __name__ == "__main__":
    raise SystemExit(main())
