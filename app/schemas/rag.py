"""Public contract of the document-grounded answer endpoint (SA-55)."""
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=4000)
    institution_id: uuid.UUID | None = None
    program_id: uuid.UUID | None = None

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Question cannot be blank")
        return stripped


class SourceOut(BaseModel):
    index: int = Field(description="Number used as [n] in the answer text")
    document_id: uuid.UUID
    title: str
    version_number: int
    page_number: int | None
    section_title: str | None
    excerpt: str
    score: float
    cited: bool = Field(description="True when the answer text points to this passage with [n]")


class AskResponse(BaseModel):
    answer: str
    grounded: bool = Field(description="False when no reliable passage was found; sources is then empty")
    model: str | None
    sources: list[SourceOut]
    truncated_history: bool = False
