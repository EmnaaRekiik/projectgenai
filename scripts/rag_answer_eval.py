"""SA-58 - run the whole answer chain (search, prompt, chat model, references) on the 30 test questions.

For each question it records the answer, whether a reliable passage was found, which sources were cited, the
time taken, and two automatic language checks (arabizi must be answered without Arabic letters; Arabic
questions must be answered with Arabic letters). It writes a CSV to review by hand: the automatic columns
cannot tell whether an answer is correct, that is for you to judge.

Usage (Ollama running with bge-m3 AND the chat model, database up):
    python scripts/rag_answer_eval.py --model qwen3.5:4b
    python scripts/rag_answer_eval.py --model qwen3.5:4b --ids Q01,Q18,N02,N03     # a few questions only
Dry run without any model: --fake (stub answers, the content means nothing).
Only rows tagged RAGEVAL are created and deleted.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rag_eval  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.llm.provider import ChatMessage, GeneratedReply, LLMUpstreamError, OpenAICompatibleClient  # noqa: E402
from app.models.document import EMBEDDING_DIMENSIONS  # noqa: E402
from app.rag.answer import answer_question  # noqa: E402
from app.rag.embeddings import EmbeddingError, FakeEmbedder, OllamaEmbedder  # noqa: E402
from app.rag.indexing import IndexingError  # noqa: E402

ARABIC = re.compile(r"[؀-ۿ]")


class FakeLLM:
    def generate(self, messages, settings):
        return GeneratedReply(content="Réponse de test [1].", model="fake-llm")


def language_check(lang: str, answer: str) -> str:
    if re.search(r"[\u0400-\u04ff\u3040-\u30ff\u4e00-\u9fff]", answer):
        return "KO (alphabet étranger)"
    has_arabic = bool(ARABIC.search(answer))
    if lang == "arabizi":
        return "KO (lettres arabes)" if has_arabic else "OK"
    if lang == "ar":
        return "OK" if has_arabic else "KO (pas de lettres arabes)"
    return "OK" if not has_arabic or lang == "derja" else "KO (lettres arabes)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default="http://127.0.0.1:11434", help="Ollama (embeddings and chat)")
    parser.add_argument("--embedding-model", default="bge-m3")
    parser.add_argument("--model", default="qwen3.5:4b", help="chat model")
    parser.add_argument("--fake", action="store_true")
    parser.add_argument("--ids", default="", help="comma-separated question ids")
    parser.add_argument("--min-score", type=float, default=0.30, help="search score below which a passage is ignored")
    parser.add_argument("--no-rewrite", action="store_true", help="do not translate arabizi questions before searching")
    parser.add_argument("--max-passages", type=int, default=5, help="passages sent to the model (try 3 to reduce noise)")
    parser.add_argument("--timeout", type=int, default=240)
    parser.add_argument("--questions", type=Path, default=rag_eval.QUESTIONS,
                        help="questions file (evaluation/rag/questions_holdout.jsonl = unseen questions)")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation" / "results" / "rag")
    args = parser.parse_args()
    url = rag_eval.database_url(args.env_file)
    if not url:
        print("Adresse de la base introuvable : définis DATABASE_URL ou renseigne .env (voir rag_eval.py -h).")
        return 2
    wanted = {i.strip() for i in args.ids.split(",") if i.strip()}
    questions = [json.loads(line) for line in args.questions.read_text(encoding="utf-8").splitlines() if line.strip()]
    questions = [q for q in questions if not wanted or q["id"] in wanted]
    embedder = FakeEmbedder(EMBEDDING_DIMENSIONS) if args.fake else OllamaEmbedder(args.base_url, args.embedding_model, 180)
    provider = FakeLLM() if args.fake else OpenAICompatibleClient()
    settings = Settings(database_url=url, admin_api_key="x" * 40, llm_provider="ollama", llm_base_url=args.base_url,
                        llm_model=args.model, llm_timeout_seconds=args.timeout, rag_min_score=args.min_score,
                        rag_max_passages=args.max_passages, rag_rewrite_arabizi=not args.no_rewrite)
    rows, started = [], datetime.now()
    engine = create_engine(url, pool_pre_ping=True)
    with sessionmaker(bind=engine, expire_on_commit=False)() as db:
        try:
            print("Indexation du corpus (le premier appel charge le modèle d'embeddings : jusqu'à 3 minutes, ne pas interrompre)...",
                  flush=True)
            inst, chunks = rag_eval.index_corpus(db, embedder, 900, 120)
            print(f"{chunks} passages indexés. Questions : {len(questions)} (modèle {args.model}).")
            if not args.fake:  # first call loads the model into memory: do not count it in the timings
                print("Préchauffage du modèle...", end=" ", flush=True)
                t_warm = time.perf_counter()
                try:
                    provider.generate([ChatMessage("user", "Réponds par un mot : bonjour")], settings)
                    print(f"{time.perf_counter() - t_warm:.1f}s")
                except LLMUpstreamError as exc:
                    print(f"échec ({exc})")
            for q in questions:
                t0 = time.perf_counter()
                try:
                    result = answer_question(db, embedder, provider, settings, q["q"], [], institution_id=inst.id)
                    answer, grounded, sources = result.answer, result.grounded, result.sources
                    error = ""
                except LLMUpstreamError as exc:
                    answer, grounded, sources, error = "", False, [], f"LLM: {exc}"
                seconds = round(time.perf_counter() - t0, 1)
                cited = [s.title for s in sources if s.cited]
                rows.append({
                    "id": q["id"], "lang": q["lang"], "answerable": "oui" if q["expect"] else "non", "question": q["q"],
                    "attendu": " | ".join(q["expect"] or []), "recherche_fiable": "oui" if grounded else "non",
                    "sources_citees": " ; ".join(cited), "nb_sources_envoyees": len(sources), "secondes": seconds,
                    "langue_reponse": language_check(q["lang"], answer) if answer else "", "erreur": error,
                    "reponse": answer.replace("\r", " ").replace("\n", " "),
                    "note_exactitude_0_2": "", "refus_correct_oui_non": "", "remarques": ""})
                print(f"  {q['id']:4s} {q['lang']:8s} fiable={'oui' if grounded else 'non'} cité={len(cited)} {seconds}s"
                      + (f"  ERREUR {error}" if error else ""))
        except (EmbeddingError, IndexingError) as exc:
            print(f"ECHEC embeddings : {exc}")
            return 1
        except OperationalError as exc:
            print("ECHEC base de données :", str(exc.orig).splitlines()[0] if exc.orig else "")
            return 1
        finally:
            db.rollback()
            rag_eval.cleanup(db)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out = args.output_dir / f"answers_{started:%Y%m%d_%H%M%S}.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    ans = [r for r in rows if r["answerable"] == "oui"]
    non = [r for r in rows if r["answerable"] == "non"]
    print(f"\nAvec réponse dans le corpus : {sum(r['recherche_fiable'] == 'oui' for r in ans)}/{len(ans)} trouvées, "
          f"{sum(bool(r['sources_citees']) for r in ans)}/{len(ans)} avec une source citée.")
    errors = [r for r in rows if r["erreur"]]
    refused = [r for r in non if r["recherche_fiable"] == "non" and not r["erreur"]]
    print(f"Sans réponse possible : {len(refused)}/{len(non)} refusées proprement (seuil ou modèle).")
    if errors:
        print(f"ATTENTION : {len(errors)}/{len(rows)} question(s) en erreur du modèle (timeout ?) : résultats non exploitables.")
    print(f"Langue : {sum(r['langue_reponse'].startswith('KO') for r in rows)} réponse(s) à vérifier.")
    print(f"\nFichier à relire (Excel, séparateur ;) : {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
