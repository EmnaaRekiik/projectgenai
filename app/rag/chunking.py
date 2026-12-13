"""SA-45 - split extracted text into coherent passages that keep their source.

Input: blocks produced by the extraction step (text + page + section title when known).
Output: passages shaped like the columns of ``document_chunks`` (migration 0010):
chunk_index, content, content_hash (sha256), page_number, section_title, token_count.
The function is pure and deterministic: the same blocks always give the same passages and
the same hashes, which lets a re-run detect unchanged passages and avoid duplicates (SA-50).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

DEFAULT_MAX_CHARS = 900
DEFAULT_OVERLAP_CHARS = 120
_SENTENCE_END = re.compile(r"(?<=[.!?؟;])\s+")
_BLANK_LINES = re.compile(r"\n\s*\n")


@dataclass(frozen=True)
class TextBlock:
    """One piece of extracted text: a page, or a section of a page."""

    text: str
    page: int | None = None
    section: str | None = None


@dataclass(frozen=True)
class Passage:
    chunk_index: int
    content: str
    content_hash: str
    page_number: int | None
    section_title: str | None
    token_count: int


def estimate_tokens(text: str) -> int:
    """Rough estimate (about 4 characters per token). Good enough for sizing, not billing."""
    return max(1, len(text) // 4)


def _normalise(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t ]+", " ", text)
    return text.strip()


def _hard_split(text: str, max_chars: int) -> list[str]:
    parts, current = [], ""
    for word in text.split(" "):
        if len(word) > max_chars:  # a single huge token (URL, table row): cut it
            if current:
                parts.append(current)
                current = ""
            parts.extend(word[i:i + max_chars] for i in range(0, len(word), max_chars))
            continue
        candidate = f"{current} {word}".strip()
        if len(candidate) > max_chars:
            parts.append(current)
            current = word
        else:
            current = candidate
    if current:
        parts.append(current)
    return parts


def _units(text: str, max_chars: int) -> list[str]:
    """Paragraphs first; paragraphs that are too long fall back to sentences, then words."""
    units: list[str] = []
    for paragraph in _BLANK_LINES.split(text):
        paragraph = " ".join(paragraph.split("\n")).strip()
        if not paragraph:
            continue
        if len(paragraph) <= max_chars:
            units.append(paragraph)
            continue
        for sentence in _SENTENCE_END.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            units.extend([sentence] if len(sentence) <= max_chars else _hard_split(sentence, max_chars))
    return units


def _tail(text: str, overlap_chars: int) -> str:
    if overlap_chars <= 0 or len(text) <= overlap_chars:
        return ""
    cut = text[-overlap_chars:]
    space = cut.find(" ")
    return cut[space + 1:] if space != -1 else cut


def chunk_blocks(
    blocks: list[TextBlock],
    max_chars: int = DEFAULT_MAX_CHARS,
    overlap_chars: int = DEFAULT_OVERLAP_CHARS,
) -> list[Passage]:
    """Cut blocks into passages of at most ``max_chars`` characters.

    Rules: a passage never mixes two sections; it keeps the page of the block it starts in;
    consecutive passages of the same block share a short overlap so an answer cut at a
    boundary can still be found; empty blocks produce nothing.
    """
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100")
    if not 0 <= overlap_chars < max_chars // 2:
        raise ValueError("overlap_chars must be between 0 and max_chars/2")

    passages: list[Passage] = []

    def emit(text: str, page: int | None, section: str | None) -> None:
        text = text.strip()
        if not text:
            return
        passages.append(Passage(
            chunk_index=len(passages),
            content=text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            page_number=page,
            section_title=section[:220] if section else None,
            token_count=estimate_tokens(text),
        ))

    for block in blocks:
        text = _normalise(block.text)
        if not text:
            continue
        current = ""
        for unit in _units(text, max_chars - overlap_chars):
            candidate = f"{current}\n{unit}".strip() if current else unit
            if len(candidate) <= max_chars:
                current = candidate
                continue
            emit(current, block.page, block.section)
            current = f"{_tail(current, overlap_chars)} {unit}".strip()
        emit(current, block.page, block.section)
    return passages
