"""SA-57: the RAG evaluation corpus and questions are consistent (no database, no model)."""
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("rag_eval", ROOT / "scripts" / "rag_eval.py")
rag_eval = importlib.util.module_from_spec(spec)
sys.modules["rag_eval"] = rag_eval
spec.loader.exec_module(rag_eval)


def questions():
    return [json.loads(line) for line in rag_eval.QUESTIONS.read_text(encoding="utf-8").splitlines() if line.strip()]


def corpus_text():
    texts = []
    for path in sorted(rag_eval.CORPUS.glob("*.md")):
        _, blocks = rag_eval.load_blocks(path)
        texts.append(" ".join(b.text for b in blocks))
    return rag_eval.norm(" ".join(texts))


def test_every_expected_sentence_exists_in_the_corpus():
    text = corpus_text()
    for q in questions():
        for expected in q["expect"] or []:
            assert rag_eval.norm(expected) in text, f"{q['id']}: '{expected}' not found in the corpus"


def test_question_set_covers_languages_and_unanswerable_cases():
    qs = questions()
    assert len({q["id"] for q in qs}) == len(qs)
    assert {q["lang"] for q in qs} == {"fr", "ar", "derja", "arabizi"}
    assert sum(1 for q in qs if q["expect"] is None) >= 5


def test_corpus_documents_have_pages_and_sections_and_are_marked_fictional():
    for path in rag_eval.CORPUS.glob("*.md"):
        assert "fictives" in path.read_text(encoding="utf-8").splitlines()[0]
        _, blocks = rag_eval.load_blocks(path)
        assert blocks and all(b.page and b.section and b.text for b in blocks)


def test_env_values_are_interpolated_like_docker_compose(monkeypatch):
    monkeypatch.delenv("_", raising=False)  # set by Linux shells, absent on Windows
    interpolate = rag_eval.compose_interpolate
    assert interpolate("ab$_/cd", {}) == "ab/cd"  # "$_" alone is the variable named _
    assert interpolate("ab$$cd", {}) == "ab$cd"
    assert interpolate("p${A}q", {"A": "xx"}) == "pxxq"
    assert interpolate("a${Z:-def}b", {}) == "adefb"
    assert interpolate("plain", {}) == "plain"


def holdout():
    path = rag_eval.QUESTIONS.with_name("questions_holdout.jsonl")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_holdout_questions_are_new_valid_and_unseen_by_the_glossary():
    from app.rag.query import expand_query
    qs, old = holdout(), questions()
    assert 10 <= len(qs) <= 15 and len({q["id"] for q in qs}) == len(qs)
    assert {q["lang"] for q in qs} <= {"derja", "arabizi"}
    assert not {q["q"] for q in qs} & {q["q"] for q in old}
    assert sum(1 for q in qs if q["expect"] is None) >= 2
    text = corpus_text()
    for q in qs:
        assert expand_query(q["q"]) == q["q"], f"{q['id']} uses a glossary word: it would not test unseen vocabulary"
        for expected in q["expect"] or []:
            assert rag_eval.norm(expected) in text, f"{q['id']}: '{expected}' not found in the corpus"
