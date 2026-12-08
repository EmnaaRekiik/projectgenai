import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class PreregistrationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_id: uuid.UUID


class PreregistrationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    program_id: uuid.UUID


class PreregistrationSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    consent: Literal[True]


class PreregistrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    program_id: uuid.UUID
    status: str
    consent_given_at: datetime | None
    submitted_at: datetime | None
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None
    created_at: datetime
    updated_at: datetime
