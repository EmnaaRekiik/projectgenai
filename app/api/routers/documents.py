"""SA-41: management of official documents (upload, versions, publication, withdrawal).

Only authorised staff can use these routes: reading needs a catalogue reader role, every change a
catalogue editor role, and a person tied to one institution only sees that institution's documents.
Nothing here touches the search index: each change records an ingestion job (SA-48) that the worker
(SA-49) executes.
"""
import uuid
from datetime import datetime, timezone

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import StaffIdentity, require_catalogue_editor, require_catalogue_reader
from app.db.session import get_db
from app.documents.extraction import ExtractionError, extract_blocks
from app.documents.jobs import enqueue_job
from app.documents.storage import InvalidDocumentFile, LocalFileStorage, clean_filename
from app.models import Document, DocumentVersion, IngestionJob, Institution, Program, StaffRole
from app.schemas.document import (
    DocStatus,
    DocType,
    DocumentOut,
    DocumentPatch,
    ExtractionPreview,
    IngestionJobOut,
)
from app.schemas.program import Page

router = APIRouter(prefix="/admin/documents", tags=["Documents officiels"])
WIDE_ROLES = {StaffRole.PLATFORM_ADMIN.value, StaffRole.DIRECTION.value}


def get_storage(settings: Settings = Depends(get_settings)) -> LocalFileStorage:
    return LocalFileStorage(settings.document_storage_dir)


def _visible(identity: StaffIdentity, institution_id: uuid.UUID) -> bool:
    return identity.user.role in WIDE_ROLES or identity.user.institution_id == institution_id


def _document_or_404(db: Session, identity: StaffIdentity, document_id: uuid.UUID) -> Document:
    document = db.get(Document, document_id)
    # Same answer for "missing", "deleted" and "other institution": nothing is disclosed.
    if document is None or document.deleted_at is not None or not _visible(identity, document.institution_id):
        raise HTTPException(status_code=404, detail="Document not found")
    return document


def _versions(db: Session, document_id: uuid.UUID) -> list[DocumentVersion]:
    return list(db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == document_id)
        .order_by(DocumentVersion.version_number.desc())))


def _out(db: Session, document: Document) -> DocumentOut:
    data = {c: getattr(document, c) for c in (
        "id", "title", "doc_type", "institution_id", "program_id", "language", "status", "created_at", "updated_at")}
    return DocumentOut(**data, versions=_versions(db, document.id))


def _check_program(db: Session, institution_id: uuid.UUID, program_id: uuid.UUID | None) -> None:
    if program_id is None:
        return
    program = db.get(Program, program_id)
    if program is None or program.institution_id != institution_id:
        raise HTTPException(status_code=422, detail="Programme not found in this institution")


def _read_upload(file: UploadFile, settings: Settings) -> bytes:
    data = file.file.read(settings.document_max_bytes + 1)  # never loads more than the limit + 1 byte
    if len(data) > settings.document_max_bytes:
        raise HTTPException(status_code=413, detail="The file is too large")
    return data


def _store(storage: LocalFileStorage, data: bytes, document: Document, number: int, settings: Settings):
    try:
        return storage.save(data, document.institution_id, document.id, number, settings.document_max_bytes)
    except InvalidDocumentFile as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED,
             summary="Add a document (first version, as a draft)")
def create_document(
    title: str = Form(min_length=2, max_length=220),
    institution_id: uuid.UUID = Form(),
    doc_type: DocType = Form(default="OTHER"),
    program_id: uuid.UUID | None = Form(default=None),
    language: str | None = Form(default=None, min_length=2, max_length=10),
    file: UploadFile = File(),
    db: Session = Depends(get_db),
    identity: StaffIdentity = Depends(require_catalogue_editor),
    storage: LocalFileStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> DocumentOut:
    if not _visible(identity, institution_id):
        raise HTTPException(status_code=404, detail="Institution not found")
    if db.get(Institution, institution_id) is None:
        raise HTTPException(status_code=404, detail="Institution not found")
    _check_program(db, institution_id, program_id)
    data = _read_upload(file, settings)
    document = Document(title=title, doc_type=doc_type, institution_id=institution_id, program_id=program_id,
                        language=language, status="DRAFT", created_by=identity.user.id)
    db.add(document)
    db.flush()
    stored = _store(storage, data, document, 1, settings)
    db.add(DocumentVersion(
        document_id=document.id, version_number=1, storage_path=stored.storage_path,
        original_filename=clean_filename(file.filename), mime_type=stored.mime_type,
        size_bytes=stored.size_bytes, sha256=stored.sha256, is_current=True, uploaded_by=identity.user.id))
    try:
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(stored.storage_path)  # no orphan file when the database refuses the row
        raise
    db.refresh(document)
    return _out(db, document)


@router.get("", response_model=Page[DocumentOut], summary="List documents")
def list_documents(
    status_filter: DocStatus | None = Query(default=None, alias="status"),
    institution_id: uuid.UUID | None = None,
    program_id: uuid.UUID | None = None,
    doc_type: DocType | None = None,
    q: str | None = Query(default=None, min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    identity: StaffIdentity = Depends(require_catalogue_reader),
) -> Page[DocumentOut]:
    stmt = select(Document).where(Document.deleted_at.is_(None))
    if identity.user.role not in WIDE_ROLES:
        stmt = stmt.where(Document.institution_id == identity.user.institution_id)
    for column, value in ((Document.status, status_filter), (Document.institution_id, institution_id),
                          (Document.program_id, program_id), (Document.doc_type, doc_type)):
        if value is not None:
            stmt = stmt.where(column == value)
    if q is not None:
        stmt = stmt.where(or_(Document.title.icontains(q, autoescape=True)))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = db.scalars(stmt.order_by(Document.created_at.desc(), Document.id).limit(limit).offset(offset))
    return Page[DocumentOut](items=[_out(db, d) for d in items], total=total, limit=limit, offset=offset)


@router.get("/{document_id}", response_model=DocumentOut, summary="Read a document and its versions")
def get_document(document_id: uuid.UUID, db: Session = Depends(get_db),
                 identity: StaffIdentity = Depends(require_catalogue_reader)) -> DocumentOut:
    return _out(db, _document_or_404(db, identity, document_id))


@router.patch("/{document_id}", response_model=DocumentOut, summary="Edit the information of a document")
def patch_document(document_id: uuid.UUID, payload: DocumentPatch, db: Session = Depends(get_db),
                   identity: StaffIdentity = Depends(require_catalogue_editor)) -> DocumentOut:
    document = _document_or_404(db, identity, document_id)
    changes = payload.model_dump(exclude_unset=True)
    if changes.get("title", "x") is None or changes.get("doc_type", "x") is None:
        raise HTTPException(status_code=422, detail="Required field cannot be null")
    if "program_id" in changes:
        _check_program(db, document.institution_id, changes["program_id"])
    for field, value in changes.items():
        setattr(document, field, value)
    document.updated_at = datetime.now(timezone.utc)
    db.commit()
    return _out(db, document)


@router.post("/{document_id}/versions", response_model=DocumentOut, status_code=status.HTTP_201_CREATED,
             summary="Upload a new version")
def add_version(
    document_id: uuid.UUID,
    file: UploadFile = File(),
    change_note: str | None = Form(default=None, max_length=1000),
    db: Session = Depends(get_db),
    identity: StaffIdentity = Depends(require_catalogue_editor),
    storage: LocalFileStorage = Depends(get_storage),
    settings: Settings = Depends(get_settings),
) -> DocumentOut:
    """A draft's new version is current at once. A published document keeps serving its current version
    until the worker has indexed the new one, then switches both in one transaction (no gap, no duplicate)."""
    document = _document_or_404(db, identity, document_id)
    if document.status == "ARCHIVED":
        raise HTTPException(status_code=409, detail="Publish the document again before adding a version")
    data = _read_upload(file, settings)
    existing = _versions(db, document.id)
    number = (existing[0].version_number if existing else 0) + 1
    stored = _store(storage, data, document, number, settings)
    same = next((v for v in existing if v.sha256 == stored.sha256), None)
    if same is not None:
        raise HTTPException(status_code=409, detail=f"This file is already version {same.version_number}")
    published = document.status == "PUBLISHED"
    if not published:
        for old in existing:
            old.is_current = False
        db.flush()
    version = DocumentVersion(
        document_id=document.id, version_number=number, storage_path=stored.storage_path,
        original_filename=clean_filename(file.filename), mime_type=stored.mime_type, size_bytes=stored.size_bytes,
        sha256=stored.sha256, is_current=not published, change_note=change_note, uploaded_by=identity.user.id)
    db.add(version)
    db.flush()
    if published:
        enqueue_job(db, document.id, "UPDATE", version.id)
    document.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        storage.delete(stored.storage_path)
        raise HTTPException(status_code=409, detail="Version already exists") from exc
    return _out(db, document)


@router.post("/{document_id}/publish", response_model=DocumentOut, summary="Publish a document")
def publish_document(document_id: uuid.UUID, db: Session = Depends(get_db),
                     identity: StaffIdentity = Depends(require_catalogue_editor)) -> DocumentOut:
    document = _document_or_404(db, identity, document_id)
    if document.status == "PUBLISHED":
        return _out(db, document)  # repeating the call changes nothing
    current = next((v for v in _versions(db, document.id) if v.is_current), None)
    if current is None:
        raise HTTPException(status_code=409, detail="The document has no current version")
    document.status = "PUBLISHED"
    document.updated_at = datetime.now(timezone.utc)
    enqueue_job(db, document.id, "ADD", current.id)
    db.commit()
    return _out(db, document)


@router.post("/{document_id}/unpublish", response_model=DocumentOut, summary="Withdraw a document from the assistant")
def unpublish_document(document_id: uuid.UUID, db: Session = Depends(get_db),
                       identity: StaffIdentity = Depends(require_catalogue_editor)) -> DocumentOut:
    document = _document_or_404(db, identity, document_id)
    if document.status == "ARCHIVED":
        return _out(db, document)
    document.status = "ARCHIVED"  # search ignores it immediately; the worker then removes its passages
    document.updated_at = datetime.now(timezone.utc)
    enqueue_job(db, document.id, "DELETE")
    db.commit()
    return _out(db, document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a document (soft delete)")
def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db),
                    identity: StaffIdentity = Depends(require_catalogue_editor)) -> Response:
    document = _document_or_404(db, identity, document_id)
    document.status = "ARCHIVED"
    document.deleted_at = datetime.now(timezone.utc)
    enqueue_job(db, document.id, "DELETE")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{document_id}/versions/{version_number}/file", summary="Download the original file of a version")
def download_version(document_id: uuid.UUID, version_number: int, db: Session = Depends(get_db),
                     identity: StaffIdentity = Depends(require_catalogue_reader),
                     storage: LocalFileStorage = Depends(get_storage)) -> FileResponse:
    document = _document_or_404(db, identity, document_id)
    version = db.scalar(select(DocumentVersion).where(
        DocumentVersion.document_id == document.id, DocumentVersion.version_number == version_number))
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    path = storage.path_of(version.storage_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing from storage")
    return FileResponse(path, media_type=version.mime_type, filename=version.original_filename)


@router.get("/{document_id}/versions/{version_number}/extraction", response_model=ExtractionPreview,
            summary="Check what text can be read from a version (before publishing)")
def preview_extraction(document_id: uuid.UUID, version_number: int, db: Session = Depends(get_db),
                       identity: StaffIdentity = Depends(require_catalogue_reader),
                       storage: LocalFileStorage = Depends(get_storage)) -> ExtractionPreview:
    document = _document_or_404(db, identity, document_id)
    version = db.scalar(select(DocumentVersion).where(
        DocumentVersion.document_id == document.id, DocumentVersion.version_number == version_number))
    if version is None:
        raise HTTPException(status_code=404, detail="Version not found")
    path = storage.path_of(version.storage_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing from storage")
    try:
        result = extract_blocks(path.read_bytes(), version.mime_type)
    except ExtractionError as exc:
        return ExtractionPreview(status="FAILED", pages=None, block_count=0, characters=0,
                                 warnings=[], error=str(exc), sample=[])
    return ExtractionPreview(status=result.status, pages=result.pages, block_count=len(result.blocks),
                             characters=result.characters, warnings=result.warnings, error=None,
                             sample=[b.text[:200] for b in result.blocks[:3]])


@router.get("/{document_id}/ingestion", response_model=list[IngestionJobOut],
            summary="Follow the processing of a document (pending, running, done, failed)")
def list_ingestion_jobs(document_id: uuid.UUID, db: Session = Depends(get_db),
                        identity: StaffIdentity = Depends(require_catalogue_reader)) -> list[IngestionJob]:
    document = _document_or_404(db, identity, document_id)
    return list(db.scalars(select(IngestionJob).where(IngestionJob.document_id == document.id)
                           .order_by(IngestionJob.created_at.desc(), IngestionJob.id)))
