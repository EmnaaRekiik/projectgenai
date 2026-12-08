"""Private PDF/DOCX storage and bounded text extraction for candidate submissions."""

import hashlib
import io
import os
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from docx import Document as WordDocument
from docx.opc.exceptions import PackageNotFoundError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

MAX_EXTRACTED_CHARS = 250_000
MAX_DOCUMENT_PAGES = 500
MAX_DOCX_UNCOMPRESSED_BYTES = 25_000_000


class DocumentExtractionError(ValueError):
    """A supported document could not be safely parsed."""


@dataclass(frozen=True)
class ExtractedDocument:
    content_type: str
    extension: Literal["pdf", "docx"]
    text: str | None
    status: Literal["SUCCEEDED", "INCOMPLETE", "FAILED"]
    error: str | None


def _docx_text(content: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if "word/document.xml" not in archive.namelist():
                raise DocumentExtractionError("The DOCX document content is missing")
            if sum(item.file_size for item in archive.infolist()) > MAX_DOCX_UNCOMPRESSED_BYTES:
                raise DocumentExtractionError("The DOCX document expands beyond the safe limit")
        document = WordDocument(io.BytesIO(content))
    except (zipfile.BadZipFile, PackageNotFoundError) as exc:
        raise DocumentExtractionError("The DOCX document is unreadable") from exc

    segments: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if text:
            style = paragraph.style.name if paragraph.style else ""
            prefix = f"{style}: " if style.startswith("Heading") else ""
            segments.append(prefix + text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                segments.append(" | ".join(cells))
    return "\n".join(segments)[:MAX_EXTRACTED_CHARS]


def _pdf_text(content: bytes) -> tuple[str, bool]:
    try:
        reader = PdfReader(io.BytesIO(content), strict=True)
        if reader.is_encrypted:
            raise DocumentExtractionError("Encrypted PDFs cannot be extracted")
        if len(reader.pages) > MAX_DOCUMENT_PAGES:
            raise DocumentExtractionError("The PDF exceeds the page limit")
        pages: list[str] = []
        incomplete = False
        remaining = MAX_EXTRACTED_CHARS
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = (page.extract_text() or "").strip()
            if not page_text:
                incomplete = True
                continue
            if remaining <= 0:
                incomplete = True
                break
            page_text = page_text[:remaining]
            pages.append(f"[Page {page_number}]\n{page_text}")
            remaining -= len(page_text)
        return "\n\n".join(pages), incomplete
    except PdfReadError as exc:
        raise DocumentExtractionError("The PDF document is unreadable") from exc


def extract_document(filename: str, content: bytes) -> ExtractedDocument:
    suffix = Path(filename).suffix.casefold()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        try:
            text, incomplete = _pdf_text(content)
        except DocumentExtractionError as exc:
            return ExtractedDocument("application/pdf", "pdf", None, "FAILED", str(exc))
        if not text.strip():
            return ExtractedDocument(
                "application/pdf",
                "pdf",
                None,
                "INCOMPLETE",
                "No text could be extracted; the PDF may be scanned.",
            )
        return ExtractedDocument(
            "application/pdf",
            "pdf",
            text,
            "INCOMPLETE" if incomplete else "SUCCEEDED",
            "Some pages contain no extractable text or the text was truncated."
            if incomplete
            else None,
        )
    if suffix == ".docx" and content.startswith(b"PK"):
        try:
            text = _docx_text(content)
        except DocumentExtractionError as exc:
            return ExtractedDocument(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "docx",
                None,
                "FAILED",
                str(exc),
            )
        if not text.strip():
            return ExtractedDocument(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "docx",
                None,
                "INCOMPLETE",
                "No text could be extracted from the DOCX document.",
            )
        return ExtractedDocument(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "docx",
            text,
            "SUCCEEDED",
            None,
        )
    raise DocumentExtractionError("Only valid PDF and DOCX files are accepted")


def save_candidate_file(
    directory: str, request_id: uuid.UUID, extension: str, content: bytes
) -> str:
    root = Path(directory).resolve()
    folder = root / str(request_id)
    folder.mkdir(parents=True, exist_ok=True)
    storage_key = f"{request_id}/{uuid.uuid4().hex}.{extension}"
    target = (root / storage_key).resolve()
    if root not in target.parents:
        raise RuntimeError("Candidate document storage path escaped its root")
    temporary = target.with_name(target.name + ".tmp")
    try:
        with open(temporary, "xb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        target.unlink(missing_ok=True)
        raise
    return storage_key


def delete_candidate_file(directory: str, storage_key: str) -> None:
    root = Path(directory).resolve()
    path = (root / storage_key).resolve()
    if root not in path.parents:
        raise RuntimeError("Candidate document storage path escaped its root")
    path.unlink(missing_ok=True)


def read_candidate_file(directory: str, storage_key: str, max_bytes: int) -> bytes:
    root = Path(directory).resolve()
    path = (root / storage_key).resolve()
    if root not in path.parents:
        raise RuntimeError("Candidate document storage path escaped its root")
    content = path.read_bytes()
    if len(content) > max_bytes:
        raise RuntimeError("Stored candidate document exceeds the configured size limit")
    return content


def content_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
