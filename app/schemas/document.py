import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

DocType = Literal["BROCHURE", "FAQ", "REGULATION", "TUITION_GRID", "PROGRAM_SHEET", "OTHER"]
DocStatus = Literal["DRAFT", "PUBLISHED", "ARCHIVED"]


class DocumentVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    version_number: int
    original_filename: str
    mime_type: str
    size_bytes: int
    sha256: str
    is_current: bool
    change_note: str | None
    created_at: datetime


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    doc_type: DocType
    institution_id: uuid.UUID
    program_id: uuid.UUID | None
    language: str | None
    status: DocStatus
    created_at: datetime
    updated_at: datetime
    versions: list[DocumentVersionOut]


class DocumentPatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=220)
    doc_type: DocType | None = None
    program_id: uuid.UUID | None = None
    language: str | None = Field(default=None, min_length=2, max_length=10)


class ExtractionPreview(BaseModel):
    """What the text extraction found in one version, shown to staff before publication."""

    status: Literal["OK", "PARTIAL", "FAILED"]
    pages: int | None
    block_count: int
    characters: int
    warnings: list[str]
    error: str | None
    sample: list[str]


class IngestionJobOut(BaseModel):
    """State of the background processing that keeps the assistant up to date with a document."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    action: Literal["ADD", "UPDATE", "DELETE"]
    status: Literal["PENDING", "RUNNING", "SUCCEEDED", "FAILED", "CANCELLED"]
    document_version_id: uuid.UUID | None
    attempts: int
    max_attempts: int
    error_message: str | None
    created_at: datetime
    finished_at: datetime | None


IssueKind = Literal["MISSING_PASSAGES", "INCOMPLETE_EMBEDDINGS", "STALE_VERSION_PASSAGES", "ORPHAN_PASSAGES"]


class ConsistencyIssueOut(BaseModel):
    kind: IssueKind
    document_id: uuid.UUID
    title: str
    detail: str
    repair_action: Literal["ADD", "UPDATE", "DELETE"]


class ConsistencyReportOut(BaseModel):
    healthy: bool
    checked_documents: int
    published_documents: int
    issues: list[ConsistencyIssueOut]


class RepairOut(BaseModel):
    jobs_recorded: int
    jobs: list[IngestionJobOut]
