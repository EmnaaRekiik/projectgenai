"""Strict schemas: model-supplied arguments never define identity or permissions."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
InstitutionCode = Literal["IIT", "ISB"]
Level = Literal["LICENCE", "PREPARATORY", "ENGINEERING", "OTHER"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchArgs(Strict):
    query: Short | None = None
    institution: InstitutionCode | None = None
    level: Level | None = None
    limit: int = Field(default=5, ge=1, le=10)


class ProgrammeArgs(Strict):
    programme_id: uuid.UUID | None = None
    query: Short | None = None
    institution: InstitutionCode | None = None

    @model_validator(mode="after")
    def reference(self):
        if (self.programme_id is None) == (self.query is None):
            raise ValueError("Provide exactly one programme_id or query")
        return self


class Profile(Strict):
    diploma: Short | None = None
    education_level: Short | None = None
    field_of_study: Short | None = None
    career_goal: Long | None = None
    interests: list[Short] | None = Field(default=None, max_length=15)
    constraints_note: Long | None = None
    preferred_institution: InstitutionCode | None = None
    target_level: Level | None = None
    budget_tnd: int | None = Field(default=None, ge=0, le=1000000)


class ProfileArgs(Strict):
    profile: Profile = Field(default_factory=Profile)


class SaveProfileArgs(Strict):
    profile: Profile = Field(default_factory=Profile)


class EmptyArgs(Strict):
    pass


class PreregisterArgs(Strict):
    programme: ProgrammeArgs


class SlotsArgs(Strict):
    programme: ProgrammeArgs


class BookArgs(Strict):
    programme: ProgrammeArgs
    slot_id: Short


class Plan(Strict):
    tool: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    arguments: dict = Field(default_factory=dict)


class AgentMessage(Strict):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
    demo: bool = False


class ConfigPatch(Strict):
    enabled: bool
    institutions: list[InstitutionCode] = Field(max_length=2)
    allow_demo: bool = False

    @model_validator(mode="after")
    def unique(self):
        if len(set(self.institutions)) != len(self.institutions):
            raise ValueError("Duplicate institution")
        return self


class Confirmation(Strict):
    confirm: Literal[True]
