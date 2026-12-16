"""SA-44: read the text of a PDF or DOCX file, with its pages and section titles.

The result is a list of `TextBlock(text, page, section)`, the exact format the indexing functions
(`app/rag/indexing.py`) expect. Nothing is guessed silently:

* a file that cannot be read (corrupt, password-protected, scanned images only) raises `ExtractionError`
  with a message a staff member can understand;
* a file that is read only in part (some pages without text) is returned with `warnings`, so the
  caller can tell the document is incomplete instead of indexing a hollow text without saying so.
"""
import io
import re
import zipfile
from dataclasses import dataclass, field

from docx import Document as WordDocument
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from app.documents.storage import DOCX_MIME, PDF_MIME
from app.rag.chunking import TextBlock

MAX_PAGES = 500
MAX_CHARS = 2_000_000  # protection against a decompression bomb (a small file that unpacks to gigabytes)
MIN_TEXT_PER_PAGE = 20  # fewer characters than this on a page: treated as "no text" (scan, blank, figure only)
_NUMBERED_TITLE = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?|[A-Z][.)]|[IVX]+[.)])\s+\S")


class ExtractionError(Exception):
    """The document cannot be read at all. The message is safe to show to staff."""


@dataclass
class ExtractionResult:
    blocks: list[TextBlock]
    pages: int | None
    warnings: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "PARTIAL" if self.warnings else "OK"

    @property
    def characters(self) -> int:
        return sum(len(b.text) for b in self.blocks)


def _clean(text: str) -> str:
    text = text.replace("\x00", "").replace("\u00a0", " ")
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


def looks_like_title(line: str) -> bool:
    """Heuristic for PDFs, which carry no heading style: a short line in capitals or starting with a number."""
    line = line.strip()
    if not 3 <= len(line) <= 90 or line.endswith((".", ",", ";", ":")):
        return False  # a sentence, not a title
    letters = [c for c in line if c.isalpha()]
    in_capitals = len(letters) >= 4 and all(c.isupper() for c in letters)
    numbered = bool(_NUMBERED_TITLE.match(line)) and len(line.split()) <= 12
    return in_capitals or numbered


def _pdf_blocks(data: bytes) -> ExtractionResult:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("The PDF is password-protected: remove the protection and upload it again")
        total = len(reader.pages)
    except ExtractionError:
        raise
    except (PdfReadError, ValueError, KeyError, OSError, TypeError, AttributeError) as exc:
        raise ExtractionError("The PDF is damaged or unreadable") from exc
    if total == 0:
        raise ExtractionError("The PDF has no pages")
    if total > MAX_PAGES:
        raise ExtractionError(f"The PDF has {total} pages (limit {MAX_PAGES})")

    blocks, warnings, section, chars = [], [], None, 0
    for number, page in enumerate(reader.pages, start=1):
        try:
            text = _clean(page.extract_text() or "")
        except Exception:  # noqa: BLE001 - pypdf can raise many kinds of errors on odd pages
            warnings.append(f"Page {number}: the text could not be read")
            continue
        if len(text) < MIN_TEXT_PER_PAGE:
            warnings.append(f"Page {number}: no text found (scanned image or empty page?)")
            continue
        buffer: list[str] = []
        for line in text.splitlines():
            if looks_like_title(line):
                if buffer:
                    blocks.append(TextBlock("\n".join(buffer).strip(), number, section))
                    buffer = []
                section = line.strip()[:220]
            buffer.append(line)
        if buffer:
            blocks.append(TextBlock("\n".join(buffer).strip(), number, section))
        chars += len(text)
        if chars > MAX_CHARS:
            raise ExtractionError("The extracted text is too large")
    if not blocks:
        raise ExtractionError("No text could be extracted: the PDF looks like a scan. Provide a text-based version")
    return ExtractionResult(blocks, total, warnings)


def _is_heading(paragraph: Paragraph) -> bool:
    name = (paragraph.style.name or "").lower() if paragraph.style is not None else ""
    return name.startswith(("heading", "titre", "title")) and bool(paragraph.text.strip())


def _table_text(table: Table) -> str:
    rows = []
    for row in table.rows:
        cells, seen = [], set()
        for cell in row.cells:
            if id(cell._tc) in seen:  # merged cells repeat; keep each once
                continue
            seen.add(id(cell._tc))
            value = _clean(cell.text).replace("\n", " ")
            if value:
                cells.append(value)
        if cells:
            rows.append(" | ".join(cells))
    return "\n".join(rows)


def _docx_blocks(data: bytes) -> ExtractionResult:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 200 * 1024 * 1024:
                raise ExtractionError("The DOCX unpacks to an unreasonable size")
        document = WordDocument(io.BytesIO(data))
    except ExtractionError:
        raise
    except Exception as exc:  # noqa: BLE001 - python-docx raises several unrelated types on damaged files
        raise ExtractionError("The DOCX is damaged or unreadable") from exc

    blocks, section, buffer, chars = [], None, [], 0

    def flush() -> None:
        nonlocal buffer
        text = "\n".join(buffer).strip()
        if text:
            blocks.append(TextBlock(text, None, section))
        buffer = []

    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            paragraph = Paragraph(child, document)
            text = _clean(paragraph.text)
            if not text:
                continue
            if _is_heading(paragraph):
                flush()
                section = text[:220]
            buffer.append(text)
            chars += len(text)
        elif tag == "tbl":
            text = _table_text(Table(child, document))
            if text:  # a table (for example a tuition grid) stays together in its own block
                flush()
                blocks.append(TextBlock(text, None, section))
                chars += len(text)
        if chars > MAX_CHARS:
            raise ExtractionError("The extracted text is too large")
    flush()
    if not blocks:
        raise ExtractionError("The DOCX contains no text")
    return ExtractionResult(blocks, None)  # a DOCX has no fixed pages: page stays None, which is not a defect


def extract_blocks(data: bytes, mime_type: str) -> ExtractionResult:
    if mime_type == PDF_MIME:
        return _pdf_blocks(data)
    if mime_type == DOCX_MIME:
        return _docx_blocks(data)
    raise ExtractionError("Unsupported file type")
