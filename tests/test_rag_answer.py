"""SA-54/55: answer from passages with references; no passage -> explicit no-information reply."""
import uuid

import pytest

from app.api.routers import rag as rag_router
from app.core.config import get_settings
from app.llm.provider import GeneratedReply, LLMUpstreamError, LLMUpstreamTimeout, get_llm_client
from app.main import app
from app.rag import answer as answer_module
from app.rag.answer import (
    NO_INFO_AR,
    NO_INFO_FR,
    answer_question,
    cited_indexes,
    is_refusal,
    language_directive,
    passages_block,
)
from app.rag.embeddings import FakeEmbedder
from app.rag.indexing import SearchHit

BASE = "/api/v1/visitor/sessions"


def hit(title="Brochure", page=3, text="Les frais sont de 9 000 DT par an.", score=0.8):
    return SearchHit(uuid.uuid4(), uuid.uuid4(), title, 2, page, "Frais", text, score)


class StubLLM:
    def __init__(self, answer="Les frais sont de 9 000 DT par an [1]."):
        self.answer, self.calls, self.error = answer, [], None

    def generate(self, messages, settings):
        self.calls.append(messages)
        if self.error:
            raise self.error
        return GeneratedReply(content=self.answer, model="stub-in-tests-only")


class Settings:
    rag_max_passages, rag_min_score = 5, 0.40


class FakeDB:
    def rollback(self):
        pass

    def execute(self, *a, **k):
        class R:
            def all(self):
                return []
        return R()


def run(question, hits, llm=None):
    llm = llm or StubLLM()
    return answer_question(FakeDB(), FakeEmbedder(), llm, Settings(), question, [],
                           searcher=lambda *a, **k: hits), llm


def test_answer_with_passages_returns_cited_sources():
    result, llm = run("Quels sont les frais ?", [hit(), hit(title="Autre", text="Autre texte")])
    assert result.grounded and result.model == "stub-in-tests-only"
    assert [s.cited for s in result.sources] == [True, False]
    assert result.sources[0].page_number == 3 and result.sources[0].title == "Brochure"
    system = llm.calls[0][0].content
    assert "[1] Brochure" in system and "UNIQUEMENT" in system


def test_no_passage_means_no_model_call_and_no_source():
    result, llm = run("Quelle est la capitale du Japon ?", [])
    assert (result.grounded, result.sources, result.model) == (False, [], None)
    assert result.answer == NO_INFO_FR and llm.calls == []


def test_arabic_question_gets_arabic_no_info_message():
    assert run("ما هي شروط القبول؟", [])[0].answer == NO_INFO_AR
    assert run("chnowa chorout el 9bol?", [])[0].answer == NO_INFO_FR  # arabizi -> French (T11)


def test_invalid_citation_numbers_are_ignored():
    assert cited_indexes("A [1] B [7] C [2] D [0]", 2) == {1, 2}


def test_passages_block_numbers_and_locates_each_passage():
    block = passages_block([hit(page=3), hit(title="B", page=None)])
    assert "[1] Brochure (version 2, page 3" in block and "[2] B (version 2, section" in block


def test_reply_without_citations_keeps_sources_but_marks_them_not_cited():
    result, _ = run("Frais ?", [hit()], StubLLM("Je ne sais pas."))
    assert result.grounded and [s.cited for s in result.sources] == [False]


# ---- HTTP endpoint (search replaced: pgvector is covered by test_rag_indexing on PostgreSQL) ----

def connected(client, llm=None, hits=()):
    base = app.dependency_overrides[get_settings]()
    base.llm_base_url, base.llm_model = "http://127.0.0.1:11434/v1", "test-model"
    app.dependency_overrides[get_settings] = lambda: base
    llm = llm or StubLLM()
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[rag_router.get_embedder] = lambda: FakeEmbedder()
    return llm


@pytest.fixture
def patched_search(monkeypatch):
    holder = {"hits": []}
    monkeypatch.setattr(answer_module, "search_passages", lambda *a, **k: holder["hits"])
    return holder


def ask(client, session, question="Quels sont les frais ?"):
    return client.post(f"{BASE}/{session['id']}/ask", headers={"X-Visitor-Token": session["token"]},
                       json={"question": question})


def test_endpoint_returns_answer_and_references(client, patched_search):
    connected(client)
    patched_search["hits"] = [hit()]
    session = client.post(BASE).json()
    response = ask(client, session)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["grounded"] is True and body["sources"][0]["cited"] is True
    assert body["sources"][0]["title"] == "Brochure" and "[1]" in body["answer"]


def test_endpoint_without_relevant_passage_is_explicit(client, patched_search):
    llm = connected(client)
    session = client.post(BASE).json()
    body = ask(client, session).json()
    assert body["grounded"] is False and body["sources"] == [] and body["model"] is None and llm.calls == []


def test_endpoint_requires_the_visitor_token(client):
    connected(client)
    session = client.post(BASE).json()
    assert client.post(f"{BASE}/{session['id']}/ask", json={"question": "x"}).status_code == 401
    wrong = client.post(f"{BASE}/{session['id']}/ask", headers={"X-Visitor-Token": "nope"}, json={"question": "x"})
    assert wrong.status_code == 404


def test_endpoint_maps_model_errors(client, patched_search):
    patched_search["hits"] = [hit()]
    session = client.post(BASE).json()
    for error, code in ((LLMUpstreamTimeout("t"), 504), (LLMUpstreamError("e"), 502)):
        llm = StubLLM()
        llm.error = error
        connected(client, llm)
        assert ask(client, session).status_code == code


def test_endpoint_rejects_blank_and_unknown_fields(client):
    connected(client)
    session = client.post(BASE).json()
    headers = {"X-Visitor-Token": session["token"]}
    assert client.post(f"{BASE}/{session['id']}/ask", headers=headers, json={"question": "  "}).status_code == 422
    assert client.post(f"{BASE}/{session['id']}/ask", headers=headers,
                       json={"question": "ok", "extra": 1}).status_code == 422


def test_endpoint_end_to_end_on_pgvector(client, test_engine):
    """Real search: only the published document answers; the draft is invisible."""
    if test_engine.dialect.name != "postgresql":
        pytest.skip("pgvector needs PostgreSQL (set TEST_DATABASE_URL)")
    from sqlalchemy.orm import sessionmaker

    from app.models import Institution
    from app.models.document import EMBEDDING_DIMENSIONS
    from app.rag.chunking import TextBlock
    from app.rag.indexing import index_version
    from tests.test_rag_indexing import make_doc, make_version

    emb = FakeEmbedder(dimensions=EMBEDDING_DIMENSIONS)
    with sessionmaker(bind=test_engine, expire_on_commit=False)() as db:
        inst = Institution(code=f"E{uuid.uuid4().hex[:6]}", name="Institute")
        db.add(inst)
        db.flush()
        text = [TextBlock("Les frais de scolarité annuels sont payables en dinars tunisiens en deux tranches.", page=3)]
        for status, title in (("PUBLISHED", "Grille publiée"), ("DRAFT", "Grille brouillon")):
            index_version(db, emb, make_version(db, make_doc(db, inst, status=status, title=title)).id, text)
        db.commit()
        inst_id = str(inst.id)
    llm = connected(client)
    app.dependency_overrides[rag_router.get_embedder] = lambda: emb
    session = client.post(BASE).json()
    response = client.post(f"{BASE}/{session['id']}/ask", headers={"X-Visitor-Token": session["token"]},
                           json={"question": "frais de scolarité annuels en dinars tunisiens", "institution_id": inst_id})
    body = response.json()
    assert response.status_code == 200 and body["grounded"] is True
    assert [s["title"] for s in body["sources"]] == ["Grille publiée"] and body["sources"][0]["page_number"] == 3
    assert llm.calls


def test_search_uses_the_widened_question_but_the_model_sees_the_original_words():
    seen = []

    def searcher(db, embedder, text, **kwargs):
        seen.append(text)
        return [hit()]

    question = "قداش الفلوس في العام؟"
    llm = StubLLM()
    answer_question(FakeDB(), FakeEmbedder(), llm, Settings(), question, [], searcher=searcher)
    assert seen[0].startswith(question) and "combien" in seen[0] and "frais" in seen[0]
    assert llm.calls[0][-1].content == question  # unchanged for the chat model


def test_model_marker_gives_standard_refusal_without_sources():
    result, _ = run("Quel est le salaire moyen ?", [hit()], StubLLM("[AUCUNE_INFO]"))
    assert not result.grounded and result.sources == [] and result.answer == NO_INFO_FR
    assert result.model == "stub-in-tests-only"


def test_language_directive_follows_the_script_of_the_question():
    assert "arabe standard" in language_directive("قداش تدوم القراية ؟")
    assert "français" in language_directive("9adeh el frais ?")
    assert language_directive("Quels sont les frais ?") == ""


def test_directive_is_last_in_the_prompt_for_arabic_questions():
    result, llm = run("شحال الفلوس ؟", [hit()])
    assert result.grounded and llm.calls[0][0].content.rstrip().endswith("(IIT, ISB, DT). « stage » se dit تدريب (jamais ترفيه).")


def test_arabizi_question_answered_in_arabic_letters_is_retried_in_french():
    class Seq(StubLLM):
        def generate(self, messages, settings):
            self.calls.append(messages)
            text = "لا توجد معلومات" if len(self.calls) == 1 else "Les frais sont de 9 000 DT par an [1]."
            return GeneratedReply(content=text, model="stub-in-tests-only")

    result, llm = run("9adeh el frais mta3 el 9raya fil 3am?", [hit()], Seq())
    assert len(llm.calls) == 2 and result.answer.startswith("Les frais") and result.sources[0].cited
    assert "FRANÇAIS" in llm.calls[1][-1].content


def test_french_answer_to_arabizi_is_not_retried():
    result, llm = run("9adeh el frais mta3 el 9raya fil 3am?", [hit()])
    assert len(llm.calls) == 1


def test_short_model_refusals_are_recognised_but_real_answers_are_kept():
    assert is_refusal("Aucune information vérifiée concernant un cycle de médecine n'est disponible. [5]")
    assert is_refusal("لا توجد معلومات رسمية حول هذا السؤال.")
    assert not is_refusal("Les frais sont de 9 000 DT par an [1].")
    long_answer = "Les frais sont de 9 000 DT [1]. " * 20 + "Je n'ai pas trouvé les dates."
    assert not is_refusal(long_answer)


def test_refusal_in_own_words_hides_sources():
    result, _ = run("Proposez-vous un cycle de médecine ?", [hit()],
                    StubLLM("Aucune information vérifiée sur la médecine n'est disponible. [1]"))
    assert not result.grounded and result.sources == [] and result.answer == NO_INFO_FR


def test_caveat_at_the_end_of_a_real_answer_is_not_a_refusal():
    reply = "تفتح القبولات من 1 مايو إلى 30 يونيو [1]. النتائج قبل 31 يوليو [1]. لا توجد معلومات أخرى متاحة."
    assert not is_refusal(reply)
    assert not is_refusal("Les candidatures sont ouvertes du 1er mai au 30 juin [1]. Je n'ai pas trouvé d'autre date.")
    assert is_refusal("[1] Les données vérifiées ne contiennent aucune information sur les salaires.")


class RewriteSettings(Settings):
    rag_rewrite_arabizi = True


def test_arabizi_question_is_translated_for_the_search_only():
    seen = []

    class Seq(StubLLM):
        def generate(self, messages, settings):
            self.calls.append(messages)
            if len(self.calls) == 1:
                return GeneratedReply(content="Les frais de dossier sont-ils remboursables ?\nExplication", model="m")
            return GeneratedReply(content="Les frais de dossier ne sont pas remboursables [1].", model="m")

    def searcher(db, embedder, text, **kwargs):
        seen.append(text)
        return [hit()]

    llm = Seq()
    result = answer_question(FakeDB(), FakeEmbedder(), llm, RewriteSettings(), "remboursement lel dossier 9balouch ?", [],
                             searcher=searcher)
    assert "remboursables" in seen[0] and "9balouch" in seen[0] and "Explication" not in seen[0]
    assert "remboursement lel dossier" in llm.calls[1][-1].content  # the model still sees the student's own words
    assert result.grounded and len(llm.calls) == 2


def test_rewrite_failure_or_arabic_output_falls_back_to_the_original_search():
    from app.rag.answer import rewrite_for_search

    class Broken(StubLLM):
        def generate(self, messages, settings):
            raise LLMUpstreamError("down")

    assert rewrite_for_search(Broken(), Settings(), "9adeh el frais ?") == ""
    assert rewrite_for_search(StubLLM("كم الرسوم"), Settings(), "9adeh el frais ?") == ""


def test_derja_in_arabic_letters_is_never_rewritten():
    llm = StubLLM()
    result = answer_question(FakeDB(), FakeEmbedder(), llm, RewriteSettings(), "قداش الفلوس ؟", [],
                             searcher=lambda *a, **k: [hit()])
    assert result.grounded and len(llm.calls) == 1  # no translation call: only the answer call


def test_answer_with_stray_cyrillic_is_regenerated_once():
    class Seq(StubLLM):
        def generate(self, messages, settings):
            self.calls.append(messages)
            text = "يجب أن يكون الملف كاملاً ليعتمده الجюри [1]." if len(self.calls) == 1 else "يجب أن يكون الملف كاملاً [1]."
            return GeneratedReply(content=text, model="stub-in-tests-only")

    result, llm = run("ما هي شروط الملف ؟", [hit()], Seq())
    assert len(llm.calls) == 2 and "ю" not in result.answer and result.sources[0].cited
