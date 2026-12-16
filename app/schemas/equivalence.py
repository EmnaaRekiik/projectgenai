import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EquivalenceRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_program_id: uuid.UUID
    origin_diploma: str = Field(min_length=2, max_length=180)
    origin_institution: str = Field(min_length=2, max_length=180)
    origin_country: str | None = Field(default=None, max_length=80)

    @field_validator("origin_diploma", "origin_institution")
    @classmethod
    def trim_required(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Value must contain at least 2 non-space characters")
        return value


class EquivalenceRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    target_program_id: uuid.UUID
    origin_diploma: str
    origin_institution: str
    origin_country: str | None
    status: str
    decision_note: str | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class EquivalenceRequestPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_program_id: uuid.UUID | None = None
    origin_diploma: str | None = Field(default=None, min_length=2, max_length=180)
    origin_institution: str | None = Field(default=None, min_length=2, max_length=180)
    origin_country: str | None = Field(default=None, max_length=80)

    @field_validator("origin_diploma", "origin_institution")
    @classmethod
    def trim_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Value must contain at least 2 non-space characters")
        return value


class EquivalenceDocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    equivalence_request_id: uuid.UUID
    document_type: Literal["TRANSCRIPT", "COURSE_DESCRIPTION"]
    original_filename: str
    content_type: str
    size_bytes: int
    sha256: str
    extracted_text: str | None
    corrected_text: str | None
    extraction_status: Literal["SUCCEEDED", "INCOMPLETE", "FAILED"]
    extraction_error: str | None
    created_at: datetime


class EquivalenceDocumentCorrection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    corrected_text: str | None = Field(default=None, max_length=100_000)


class EquivalenceSubjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_document_id: uuid.UUID | None = None
    position: int = Field(ge=1, le=500)
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=10_000)
    credits: Decimal | None = Field(default=None, ge=0, le=1000, max_digits=7, decimal_places=2)
    contact_hours: Decimal | None = Field(
        default=None, ge=0, le=10000, max_digits=7, decimal_places=2
    )
    grade: str | None = Field(default=None, max_length=40)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Title must contain at least 2 non-space characters")
        return value


class EquivalenceSubjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int | None = Field(default=None, ge=1, le=500)
    title: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=10_000)
    credits: Decimal | None = Field(default=None, ge=0, le=1000, max_digits=7, decimal_places=2)
    contact_hours: Decimal | None = Field(
        default=None, ge=0, le=10000, max_digits=7, decimal_places=2
    )
    grade: str | None = Field(default=None, max_length=40)

    @field_validator("title")
    @classmethod
    def trim_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Title must contain at least 2 non-space characters")
        return value


class EquivalenceSubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    equivalence_request_id: uuid.UUID
    source_document_id: uuid.UUID | None
    position: int
    title: str
    description: str | None
    credits: Decimal | None
    contact_hours: Decimal | None
    grade: str | None
    created_at: datetime
    updated_at: datetime


class EquivalenceComparisonReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    equivalence_request_id: uuid.UUID
    algorithm_version: str
    indicative_score: Decimal
    result: dict
    generated_at: datetime


class EquivalenceRequestDetailOut(BaseModel):
    request: EquivalenceRequestOut
    documents: list[EquivalenceDocumentOut]
    subjects: list[EquivalenceSubjectOut]
    report: EquivalenceComparisonReportOut | None


class EquivalenceDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ACCEPTED", "REFUSED"]
    decision_note: str = Field(min_length=2, max_length=10_000)

    @field_validator("decision_note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("A decision note is required")
        return value


class EquivalenceInformationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision_note: str = Field(min_length=2, max_length=10_000)

    @field_validator("decision_note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("A note is required")
        return value
