"""SA-45: chunking rules and the embedding helpers (no network, no database)."""
import hashlib

import pytest

from app.rag.chunking import TextBlock, chunk_blocks, estimate_tokens
from app.rag.embeddings import FakeEmbedder, cosine


def test_short_block_gives_one_passage_with_source():
    passages = chunk_blocks([TextBlock("Le cycle ingénieur dure trois ans.", page=2, section="Durée")])
    assert len(passages) == 1
    p = passages[0]
    assert (p.chunk_index, p.page_number, p.section_title) == (0, 2, "Durée")
    assert p.content_hash == hashlib.sha256(p.content.encode()).hexdigest()
    assert len(p.content_hash) == 64 and p.token_count >= 1


def test_empty_and_blank_blocks_are_ignored():
    assert chunk_blocks([TextBlock(""), TextBlock("  \n\n "), TextBlock("\x00")]) == []


def test_long_text_is_split_within_limit_and_keeps_page():
    text = "\n\n".join(f"Paragraphe {i}. " + "mot " * 60 for i in range(12))
    passages = chunk_blocks([TextBlock(text, page=5)], max_chars=500, overlap_chars=60)
    assert len(passages) > 3
    assert all(len(p.content) <= 500 for p in passages)
    assert all(p.page_number == 5 for p in passages)
    assert [p.chunk_index for p in passages] == list(range(len(passages)))


def test_sections_are_never_mixed():
    passages = chunk_blocks([TextBlock("Texte A court.", page=1, section="A"), TextBlock("Texte B court.", page=1, section="B")])
    assert [p.section_title for p in passages] == ["A", "B"]
    assert all("B" not in p.content for p in passages[:1])


def test_overlap_repeats_the_end_of_previous_passage():
    sentences = [f"Phrase numéro {i} sur les frais de scolarité." for i in range(30)]
    passages = chunk_blocks([TextBlock(" ".join(sentences))], max_chars=300, overlap_chars=80)
    assert len(passages) >= 3
    tail = passages[0].content[-30:]
    assert tail.split(" ")[-1] in passages[1].content


def test_giant_word_is_cut():
    passages = chunk_blocks([TextBlock("x" * 1000)], max_chars=200, overlap_chars=0)
    assert all(len(p.content) <= 200 for p in passages) and len(passages) == 5


def test_same_input_gives_same_hashes():
    blocks = [TextBlock("Admission sur dossier et entretien. " * 40, page=1, section="Admission")]
    assert [p.content_hash for p in chunk_blocks(blocks)] == [p.content_hash for p in chunk_blocks(blocks)]


def test_arabic_text_is_split_on_arabic_question_mark():
    text = ("ما هي شروط القبول؟ " * 80).strip()
    passages = chunk_blocks([TextBlock(text)], max_chars=300, overlap_chars=40)
    assert len(passages) > 1 and all(len(p.content) <= 300 for p in passages)


def test_invalid_parameters_are_rejected():
    with pytest.raises(ValueError):
        chunk_blocks([TextBlock("x")], max_chars=50)
    with pytest.raises(ValueError):
        chunk_blocks([TextBlock("x")], max_chars=400, overlap_chars=300)


def test_estimate_tokens_has_a_floor():
    assert estimate_tokens("a") == 1


def test_fake_embedder_is_deterministic_and_similarity_makes_sense():
    emb = FakeEmbedder(dimensions=128)
    a, b, c = emb.embed(["frais de scolarité du cycle ingénieur", "frais de scolarité ingénieur", "rendez-vous entretien oral"])
    assert emb.embed(["frais de scolarité du cycle ingénieur"])[0] == a
    assert cosine(a, b) > cosine(a, c)
    assert len(a) == 128
