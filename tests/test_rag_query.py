"""Query widening for derja / arabizi (search side only)."""
from app.rag.query import expand_query


def test_french_question_is_unchanged():
    q = "Quels sont les frais de scolarité ?"
    assert expand_query(q) == q


def test_derja_words_add_french_keywords_and_keep_the_question():
    assert expand_query("قداش تدوم القراية") == "قداش تدوم القراية combien durée années études"  # no "prix": it pulls the fees
    out = expand_query("قداش الفلوس اللي لازم نخلصهم في العام؟")
    assert out.startswith("قداش الفلوس")
    assert "combien" in out and "frais" in out and "payer" in out and "année" in out


def test_arabic_definite_article_is_ignored():
    assert "bibliothèque" in expand_query("المكتبة")


def test_arabizi_digits_are_matched():
    out = expand_query("9adeh el frais mta3 el 9raya fil 3am?")
    assert "combien" in out and "études" in out and "année" in out


def test_no_duplicate_keywords_and_unknown_words_are_left_alone():
    out = expand_query("9adeh 9deh bla bla")
    assert out.count("combien") == 1 and out == "9adeh 9deh bla bla combien"
