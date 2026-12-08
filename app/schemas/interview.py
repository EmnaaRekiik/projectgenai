"""Interview question bank, candidate progression and human evaluation contracts."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class InterviewOption(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=24)
    text: str = Field(min_length=1, max_length=1000)

    @field_validator("key", "text")
    @classmethod
    def trim_option(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Option values cannot be blank")
        return value


class InterviewQuestionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_text: str = Field(min_length=5, max_length=5000)
    question_type: Literal["OBJECTIVE", "FREE_TEXT"]
    difficulty: Literal["EASY", "MEDIUM", "HARD"]
    competency: str = Field(min_length=2, max_length=120)
    evaluation_criteria: str = Field(min_length=2, max_length=5000)
    points: Decimal = Field(gt=0, le=100, max_digits=6, decimal_places=2)
    options: list[InterviewOption] | None = Field(default=None, min_length=2, max_length=10)
    answer_key: str | None = Field(default=None, max_length=24)
    reference_answer: str = Field(min_length=2, max_length=5000)

    @field_validator("question_text", "competency", "evaluation_criteria", "reference_answer")
    @classmethod
    def trim_required(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Field must contain at least 2 non-space characters")
        return value

    @field_validator("answer_key")
    @classmethod
    def trim_answer_key(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else None

    @model_validator(mode="after")
    def validate_answer_configuration(self):
        if self.question_type == "OBJECTIVE":
            keys = {option.key for option in self.options or []}
            if self.options is None or self.answer_key not in keys:
                raise ValueError("Objective questions need options and a matching answer_key")
            if len(keys) != len(self.options):
                raise ValueError("Objective option keys must be unique")
        elif self.options is not None or self.answer_key is not None:
            raise ValueError("Free-text questions cannot define options or an answer_key")
        return self


class InterviewQuestionActivate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class InterviewQuestionStaffOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    program_id: uuid.UUID
    question_text: str
    question_type: Literal["OBJECTIVE", "FREE_TEXT"]
    difficulty: Literal["EASY", "MEDIUM", "HARD"]
    competency: str
    evaluation_criteria: str
    points: Decimal
    options: list[InterviewOption] | None
    answer_key: str | None
    reference_answer: str
    is_active: bool
    created_by: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class InterviewPromptOut(BaseModel):
    id: uuid.UUID
    position: int
    question_id: uuid.UUID
    question_text: str
    question_type: Literal["OBJECTIVE", "FREE_TEXT"]
    difficulty: Literal["EASY", "MEDIUM", "HARD"]
    competency: str
    options: list[InterviewOption] | None


class InterviewProgressOut(BaseModel):
    interview_result_id: uuid.UUID
    status: str
    qcm_score: Decimal | None
    current_question: InterviewPromptOut | None
    questions_remaining: int
    complete: bool


class InterviewAnswerSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer_id: uuid.UUID
    answer_text: str = Field(min_length=1, max_length=10_000)

    @field_validator("answer_text")
    @classmethod
    def trim_answer(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Answer cannot be blank")
        return value


class InterviewAnswerReview(BaseModel):
    model_config = ConfigDict(extra="forbid")

    human_score: Decimal = Field(ge=0, max_digits=6, decimal_places=2)
    reviewer_note: str = Field(min_length=2, max_length=5000)

    @field_validator("reviewer_note")
    @classmethod
    def trim_note(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("A reviewer note is required")
        return value


class InterviewDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["ADMITTED", "WAITLIST", "REFUSED", "INFO_NEEDED"]
    observations: str = Field(min_length=2, max_length=10_000)

    @field_validator("observations")
    @classmethod
    def trim_observations(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("A decision note is required")
        return value


class InterviewReportOut(BaseModel):
    interview_result_id: uuid.UUID
    appointment_id: uuid.UUID
    status: str
    qcm_score: Decimal | None
    decision: str | None
    competencies: list[dict]
    strengths: list[str]
    difficulties: list[str]
    human_review_required: bool
    answers_requiring_review: list[dict]
    answers: list[dict]
    generated_at: datetime
