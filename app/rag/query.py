"""Search-side query widening for Tunisian Arabic (derja) and arabizi.

The documents are written in French, and a multilingual embedding model matches derja and arabizi
less reliably than French. For each known derja / arabizi word this module appends a few French
keywords to the text used FOR SEARCH ONLY: the question sent to the chat model is never changed.
The glossary is small on purpose, written from common usage, and must be reviewed by a native speaker.
"""
from __future__ import annotations

import re

# Arabic-script words (leading "ال" and "و" are stripped before lookup).
DERJA = {
    "تدوم": "durée années", "يدوم": "durée années", "قداش": "combien", "شحال": "combien", "فلوس": "frais prix paiement",
    "مصاريف": "frais prix paiement", "نخلص": "payer paiement", "نخلصهم": "payer paiement",
    "نخلصو": "payer paiement", "خلاص": "paiement", "قراية": "études", "دراسة": "études",
    "عام": "année", "سنة": "année", "سنين": "années", "نسجل": "inscription candidature",
    "تسجيل": "inscription", "ملف": "dossier candidature", "وقتاش": "quand date calendrier",
    "متى": "quand date calendrier", "دار": "hébergement résidence logement", "سكن": "hébergement résidence logement",
    "باك": "baccalauréat", "باكالوريا": "baccalauréat", "ورق": "documents pièces", "وثائق": "documents pièces",
    "نبعث": "déposer envoyer", "نبعثو": "déposer envoyer", "مكتبة": "bibliothèque horaires", "ماكلة": "restaurant repas",
    "مطعم": "restaurant repas", "قبول": "admission", "نقبل": "admission", "شروط": "conditions", "لازم": "conditions",
    "معادلة": "équivalence", "مادة": "matière", "مواد": "matières", "اختصاص": "spécialités", "اختصاصات": "spécialités",
}
# Arabizi (Latin letters and digits: 9 = q, 3 = ain, 7 = ha), lowercase.
ARABIZI = {
    "9adeh": "combien", "9adech": "combien", "9deh": "combien",
    "9adaech": "combien", "chhal": "combien", "flous": "frais prix paiement",
    "flouss": "frais prix paiement", "masarif": "frais prix paiement", "nkhallas": "payer paiement",
    "nkhalles": "payer paiement", "9raya": "études", "9rayti": "études", "3am": "année",
    "sna": "année", "snin": "années", "nesjel": "inscription candidature",
    "nsajel": "inscription candidature", "nnajem": "possible", "tasjil": "inscription", "wra9": "documents pièces",
    "wara9": "documents pièces", "wa9tech": "quand date horaires", "wa9teh": "quand date horaires",
    "dar": "hébergement résidence logement", "foyer": "hébergement résidence logement",
    "bac": "baccalauréat", "chnowa": "quels quel", "chnouwa": "quels quel", "lazem": "conditions",
    "nhottou": "déposer", "nab3eth": "déposer envoyer", "mekla": "restaurant repas", "9bol": "admission",
    "na9bel": "admission", "chorout": "conditions", "mo3adala": "équivalence", "madda": "matière",
}
_TOKEN = re.compile(r"\w+", re.UNICODE)  # letters and digits only: the Arabic question mark is not part of a word
_DIACRITICS = re.compile("[\u064b-\u0652\u0640]")  # short vowels and tatweel


def _arabic_forms(token: str) -> list[str]:
    forms = [token]
    for prefix in ("ال", "و", "ب", "ل"):
        if token.startswith(prefix) and len(token) > len(prefix) + 1:
            forms.append(token[len(prefix):])
    return forms


def expand_query(question: str) -> str:
    """Return the question followed by French keywords for the derja / arabizi words it contains."""
    extra: list[str] = []
    for raw in _TOKEN.findall(_DIACRITICS.sub("", question)):
        token = raw.lower()
        hit = next((DERJA[f] for f in _arabic_forms(token) if f in DERJA), None) or ARABIZI.get(token)
        if hit:
            extra.extend(w for w in hit.split() if w not in extra)
    return f"{question} {' '.join(extra)}" if extra else question
