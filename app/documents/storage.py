"""SA-42: store the uploaded files of official documents on disk.

The database keeps only metadata and a relative `storage_path`. Paths are built by the server
(never from the client file name), so a hostile name such as "../../etc/passwd" cannot escape the
storage folder. A file is accepted only if its first bytes match its real format (PDF or DOCX).
"""
import hashlib
import io
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
EXTENSIONS = {PDF_MIME: "pdf", DOCX_MIME: "docx"}


class InvalidDocumentFile(ValueError):
    """The file is empty, too large or neither a PDF nor a DOCX."""


@dataclass(frozen=True)
class StoredFile:
    storage_path: str  # relative to the storage root
    sha256: str
    size_bytes: int
    mime_type: str


def detect_mime(data: bytes) -> str:
    """Decide the format from the content, not from the name or the declared type."""
    if data.startswith(b"%PDF-"):
        return PDF_MIME
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                if "word/document.xml" in archive.namelist():
                    return DOCX_MIME
        except zipfile.BadZipFile:
            pass
    raise InvalidDocumentFile("Only PDF and DOCX files are accepted")


def clean_filename(name: str | None) -> str:
    """Keep only a harmless display name (no folders, no control characters)."""
    base = (name or "document").replace("\\", "/").rsplit("/", 1)[-1]
    base = "".join(ch for ch in base if ch.isprintable()).strip()
    return (base or "document")[:255]


class LocalFileStorage:
    def __init__(self, root: str | Path):
        self.root = Path(root)

    def _resolve(self, storage_path: str) -> Path:
        target = (self.root / storage_path).resolve()
        if not target.is_relative_to(self.root.resolve()):
            raise InvalidDocumentFile("Invalid storage path")
        return target

    def save(self, data: bytes, institution_id: uuid.UUID, document_id: uuid.UUID,
             version_number: int, max_bytes: int) -> StoredFile:
        if not data:
            raise InvalidDocumentFile("The file is empty")
        if len(data) > max_bytes:
            raise InvalidDocumentFile(f"The file is larger than {max_bytes} bytes")
        mime = detect_mime(data)
        digest = hashlib.sha256(data).hexdigest()
        relative = f"{institution_id}/{document_id}/v{version_number}-{digest[:12]}.{EXTENSIONS[mime]}"
        target = self._resolve(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(target.suffix + ".part")
        temporary.write_bytes(data)
        temporary.replace(target)  # atomic: never a half-written file under the final name
        return StoredFile(relative, digest, len(data), mime)

    def path_of(self, storage_path: str) -> Path:
        return self._resolve(storage_path)

    def read(self, storage_path: str) -> bytes:
        return self._resolve(storage_path).read_bytes()

    def delete(self, storage_path: str) -> None:
        self._resolve(storage_path).unlink(missing_ok=True)
