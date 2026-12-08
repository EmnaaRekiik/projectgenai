"""Appointment availability and candidate booking contracts."""

import uuid
from datetime import datetime, timezone

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator


class AppointmentSlotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    institution_id: uuid.UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    location_or_link: str | None = Field(default=None, max_length=500)

    @field_validator("starts_at", "ends_at")
    @classmethod
    def normalize_to_utc(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)

    @field_validator("location_or_link")
    @classmethod
    def trim_location(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @model_validator(mode="after")
    def end_after_start(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be later than starts_at")
        return self


class AppointmentSlotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    manager_id: uuid.UUID
    starts_at: datetime
    ends_at: datetime
    location_or_link: str | None
    status: str
    created_at: datetime
    updated_at: datetime


class AppointmentBookingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_id: uuid.UUID
    preregistration_id: uuid.UUID | None = None


class AppointmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slot_id: uuid.UUID | None
    candidate_id: uuid.UUID
    preregistration_id: uuid.UUID | None
    manager_id: uuid.UUID | None
    starts_at: datetime
    ends_at: datetime
    status: str
    location_or_link: str | None
    created_at: datetime
    updated_at: datetime
