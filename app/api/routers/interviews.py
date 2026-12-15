"""Programme question banks and candidate-specific interview progression."""

import json
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.routers.candidates import CandidateIdentity, require_candidate
from app.core.security import StaffIdentity, require_roles, require_same_institution
from app.db.session import get_db
from app.models import (
    Appointment,
    InterviewAnswer,
    InterviewQuestion,
    InterviewResult,
    Preregistration,
    Program,
    StaffRole,
)
from app.schemas.interview import (
    InterviewAnswerReview,
    InterviewAnswerSubmit,
    InterviewDecision,
    InterviewProgressOut,
    InterviewPromptOut,
    InterviewQuestionActivate,
    InterviewQuestionCreate,
    InterviewQuestionStaffOut,
    InterviewReportOut,
)

staff_questions = APIRouter(prefix="/admin/programs", tags=["Banque de questions d'entretien"])
staff_interviews = APIRouter(prefix="/admin/interviews", tags=["Évaluation des entretiens"])
candidate_interviews = APIRouter(prefix="/candidates/me/appointments", tags=["Entretien candidat"])

question_editor = require_roles(
    StaffRole.PLATFORM_ADMIN,
    StaffRole.INTERVIEW_MANAGER,
    StaffRole.ACADEMIC_IIT,
    StaffRole.ACADEMIC_ISB,
)
interview_reader = require_roles(
    StaffRole.PLATFORM_ADMIN,
    StaffRole.INTERVIEW_MANAGER,
    StaffRole.ACADEMIC_IIT,
    StaffRole.ACADEMIC_ISB,
    StaffRole.DIRECTION,
)
interview_reviewer = require_roles(
    StaffRole.PLATFORM_ADMIN,
    StaffRole.INTERVIEW_MANAGER,
    StaffRole.ACADEMIC_IIT,
    StaffRole.ACADEMIC_ISB,
)
MAX_QUESTIONS_PER_INTERVIEW = 10
ZERO = Decimal("0")


def _staff_program(db: Session, identity: StaffIdentity, program_id: uuid.UUID) -> Program:
    program = db.get(Program, program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Programme not found")
    if identity.user.role != StaffRole.INTERVIEW_MANAGER.value:
        require_same_institution(identity, program.institution_id)
    return program


def _candidate_appointment(
    db: Session, identity: CandidateIdentity, appointment_id: uuid.UUID
) -> Appointment:
    appointment = db.scalar(
        select(Appointment).where(
            Appointment.id == appointment_id,
            Appointment.candidate_id == identity.user.id,
        )
    )
    if appointment is None:
        raise HTTPException(status_code=404, detail="Appointment not found")
    if appointment.status != "CONFIRMED":
        raise HTTPException(status_code=409, detail="The appointment is not active")
    return appointment


def _appointment_program(db: Session, appointment: Appointment) -> Program:
    if appointment.preregistration_id is None:
        raise HTTPException(
            status_code=422, detail="A submitted preregistration is required for an interview"
        )
    preregistration = db.get(Preregistration, appointment.preregistration_id)
    if preregistration is None:
        raise HTTPException(status_code=404, detail="Preregistration not found")
    program = db.get(Program, preregistration.program_id)
    if program is None:
        raise HTTPException(status_code=404, detail="Programme not found")
    return program


def _prompt(db: Session, answer: InterviewAnswer) -> InterviewPromptOut:
    question = db.get(InterviewQuestion, answer.question_id)
    if question is None:
        raise HTTPException(status_code=409, detail="Interview question is unavailable")
    return InterviewPromptOut(
        id=answer.id,
        position=answer.position,
        question_id=question.id,
        question_text=question.question_text,
        question_type=question.question_type,
        difficulty=question.difficulty,
        competency=question.competency,
        options=question.options,
    )


def _progress(db: Session, result: InterviewResult) -> InterviewProgressOut:
    answers = list(
        db.scalars(
            select(InterviewAnswer)
            .where(InterviewAnswer.interview_result_id == result.id)
            .order_by(InterviewAnswer.position)
        )
    )
    current = next((answer for answer in answers if answer.answer_text is None), None)
    return InterviewProgressOut(
        interview_result_id=result.id,
        status=result.status,
        qcm_score=None,
        current_question=_prompt(db, current) if current is not None else None,
        questions_remaining=sum(answer.answer_text is None for answer in answers),
        complete=current is None,
    )


def _staff_result(
    db: Session, identity: StaffIdentity, result_id: uuid.UUID
) -> tuple[InterviewResult, Program]:
    result = db.get(InterviewResult, result_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Interview result not found")
    appointment = db.get(Appointment, result.appointment_id)
    if appointment is None:
        raise HTTPException(status_code=404, detail="Interview result not found")
    program = _appointment_program(db, appointment)
    _staff_program(db, identity, program.id)
    return result, program


@staff_questions.post(
    "/{program_id}/interview-questions",
    response_model=InterviewQuestionStaffOut,
    status_code=201,
)
def create_question(
    program_id: uuid.UUID,
    payload: InterviewQuestionCreate,
    identity: StaffIdentity = Depends(question_editor),
    db: Session = Depends(get_db),
) -> InterviewQuestion:
    _staff_program(db, identity, program_id)
    question = InterviewQuestion(
        program_id=program_id,
        created_by=identity.user.id,
        **payload.model_dump(mode="json"),
    )
    db.add(question)
    db.commit()
    db.refresh(question)
    return question


@staff_questions.get(
    "/{program_id}/interview-questions", response_model=list[InterviewQuestionStaffOut]
)
def list_questions(
    program_id: uuid.UUID,
    include_inactive: bool = Query(default=False),
    identity: StaffIdentity = Depends(question_editor),
    db: Session = Depends(get_db),
) -> list[InterviewQuestion]:
    _staff_program(db, identity, program_id)
    statement = select(InterviewQuestion).where(InterviewQuestion.program_id == program_id)
    if not include_inactive:
        statement = statement.where(InterviewQuestion.is_active.is_(True))
    return list(
        db.scalars(
            statement.order_by(InterviewQuestion.created_at, InterviewQuestion.id).limit(200)
        )
    )


@staff_questions.patch(
    "/{program_id}/interview-questions/{question_id}/activation",
    response_model=InterviewQuestionStaffOut,
)
def set_question_activation(
    program_id: uuid.UUID,
    question_id: uuid.UUID,
    payload: InterviewQuestionActivate,
    identity: StaffIdentity = Depends(question_editor),
    db: Session = Depends(get_db),
) -> InterviewQuestion:
    _staff_program(db, identity, program_id)
    question = db.get(InterviewQuestion, question_id)
    if question is None or question.program_id != program_id:
        raise HTTPException(status_code=404, detail="Interview question not found")
    question.is_active = payload.is_active
    question.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(question)
    return question


@candidate_interviews.post("/{appointment_id}/interview/start", response_model=InterviewProgressOut)
def start_interview(
    appointment_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> InterviewProgressOut:
    appointment = _candidate_appointment(db, identity, appointment_id)
    program = _appointment_program(db, appointment)
    result = db.scalar(
        select(InterviewResult)
        .where(InterviewResult.appointment_id == appointment.id)
        .with_for_update()
    )
    if result is not None:
        return _progress(db, result)

    questions = list(
        db.scalars(
            select(InterviewQuestion).where(
                InterviewQuestion.program_id == program.id,
                InterviewQuestion.is_active.is_(True),
            )
        )
    )
    if not questions:
        raise HTTPException(status_code=409, detail="No active questions are configured")

    try:
        interests = json.loads(identity.user.interests or "[]")
    except json.JSONDecodeError:
        interests = []
    interests = {str(item).strip().casefold() for item in interests if str(item).strip()}
    difficulty_order = {"EASY": 0, "MEDIUM": 1, "HARD": 2}
    questions.sort(
        key=lambda question: (
            question.competency.casefold() not in interests,
            difficulty_order[question.difficulty],
            question.id.hex,
        )
    )
    selected = questions[:MAX_QUESTIONS_PER_INTERVIEW]
    result = InterviewResult(appointment_id=appointment.id, status="QCM_SENT")
    db.add(result)
    db.flush()
    for position, question in enumerate(selected, start=1):
        db.add(
            InterviewAnswer(
                interview_result_id=result.id,
                question_id=question.id,
                position=position,
            )
        )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        existing = db.scalar(
            select(InterviewResult).where(InterviewResult.appointment_id == appointment.id)
        )
        if existing is None:
            raise HTTPException(status_code=409, detail="Interview could not be started") from exc
        return _progress(db, existing)
    db.refresh(result)
    return _progress(db, result)


@candidate_interviews.get("/{appointment_id}/interview/next", response_model=InterviewProgressOut)
def next_interview_question(
    appointment_id: uuid.UUID,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> InterviewProgressOut:
    appointment = _candidate_appointment(db, identity, appointment_id)
    result = db.scalar(
        select(InterviewResult).where(InterviewResult.appointment_id == appointment.id)
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Interview has not started")
    return _progress(db, result)


@candidate_interviews.post(
    "/{appointment_id}/interview/answers", response_model=InterviewProgressOut
)
def submit_interview_answer(
    appointment_id: uuid.UUID,
    payload: InterviewAnswerSubmit,
    identity: CandidateIdentity = Depends(require_candidate),
    db: Session = Depends(get_db),
) -> InterviewProgressOut:
    appointment = _candidate_appointment(db, identity, appointment_id)
    result = db.scalar(
        select(InterviewResult)
        .where(InterviewResult.appointment_id == appointment.id)
        .with_for_update()
    )
    if result is None or result.status != "QCM_SENT":
        raise HTTPException(status_code=409, detail="Interview is not accepting answers")
    answers = list(
        db.scalars(
            select(InterviewAnswer)
            .where(InterviewAnswer.interview_result_id == result.id)
            .order_by(InterviewAnswer.position)
        )
    )
    current = next((answer for answer in answers if answer.answer_text is None), None)
    if current is None or current.id != payload.answer_id:
        raise HTTPException(status_code=409, detail="Answer the current question first")
    question = db.get(InterviewQuestion, current.question_id)
    if question is None:
        raise HTTPException(status_code=409, detail="Interview question is unavailable")

    answer_text = payload.answer_text.strip()
    current.answer_text = answer_text
    current.answered_at = datetime.now(timezone.utc)
    if question.question_type == "OBJECTIVE":
        valid_keys = {option["key"] for option in question.options or []}
        if answer_text not in valid_keys:
            raise HTTPException(status_code=422, detail="Select one of the listed answer options")
        current.auto_score = (
            question.points
            if answer_text.casefold() == (question.answer_key or "").casefold()
            else ZERO
        )
        current.human_review_required = False
    else:
        current.human_review_required = True
        current.auto_score = None

    db.flush()
    all_complete = all(answer.answer_text is not None for answer in answers)
    if all_complete:
        objective_answers = [
            answer
            for answer in answers
            if db.get(InterviewQuestion, answer.question_id).question_type == "OBJECTIVE"
        ]
        if objective_answers:
            possible = sum(
                (
                    db.get(InterviewQuestion, answer.question_id).points
                    for answer in objective_answers
                ),
                ZERO,
            )
            earned = sum((answer.auto_score or ZERO for answer in objective_answers), ZERO)
            result.qcm_score = (earned / possible * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        else:
            result.qcm_score = None
        pending_review = any(answer.human_review_required for answer in answers)
        result.status = "QCM_DONE" if pending_review else "RESULT_RECORDED"
        result.summary = (
            f"Objective score: {result.qcm_score if result.qcm_score is not None else 'not applicable'}; "
            f"{sum(answer.human_review_required for answer in answers)} free-text answer(s) require human review."
        )
        if not pending_review:
            result.recorded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(result)
    return _progress(db, result)


def _build_report(db: Session, result: InterviewResult) -> InterviewReportOut:
    rows = db.execute(
        select(InterviewAnswer, InterviewQuestion)
        .join(InterviewQuestion, InterviewQuestion.id == InterviewAnswer.question_id)
        .where(InterviewAnswer.interview_result_id == result.id)
        .order_by(InterviewAnswer.position)
    ).all()
    by_competency: dict[str, dict] = defaultdict(
        lambda: {"possible": ZERO, "earned": ZERO, "pending": False}
    )
    answers = []
    review_items = []
    for answer, question in rows:
        score = answer.human_score if question.question_type == "FREE_TEXT" else answer.auto_score
        competency = by_competency[question.competency]
        competency["possible"] += question.points
        if score is None:
            competency["pending"] = True
        else:
            competency["earned"] += score
        data = {
            "id": str(answer.id),
            "position": answer.position,
            "question_id": str(question.id),
            "question_text": question.question_text,
            "question_type": question.question_type,
            "competency": question.competency,
            "evaluation_criteria": question.evaluation_criteria,
            "reference_answer": question.reference_answer,
            "answer_text": answer.answer_text,
            "points": str(question.points),
            "auto_score": str(answer.auto_score) if answer.auto_score is not None else None,
            "human_score": str(answer.human_score) if answer.human_score is not None else None,
            "human_review_required": answer.human_review_required,
            "reviewer_note": answer.reviewer_note,
            "reviewed_at": answer.reviewed_at.isoformat() if answer.reviewed_at else None,
        }
        answers.append(data)
        if answer.human_review_required and answer.human_score is None:
            review_items.append(data)

    competencies = []
    strengths = []
    difficulties = []
    for name in sorted(by_competency, key=str.casefold):
        values = by_competency[name]
        pending = values["pending"]
        score = (
            (values["earned"] / values["possible"] * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if values["possible"] and not pending
            else None
        )
        if pending:
            level = "PENDING_HUMAN_REVIEW"
        elif score >= Decimal("80"):
            level = "STRONG"
            strengths.append(name)
        elif score < Decimal("50"):
            level = "NEEDS_IMPROVEMENT"
            difficulties.append(name)
        else:
            level = "DEVELOPING"
        competencies.append(
            {"competency": name, "score": str(score) if score is not None else None, "level": level}
        )
    return InterviewReportOut(
        interview_result_id=result.id,
        appointment_id=result.appointment_id,
        status=result.status,
        qcm_score=result.qcm_score,
        decision=result.decision,
        competencies=competencies,
        strengths=strengths,
        difficulties=difficulties,
        human_review_required=bool(review_items),
        answers_requiring_review=review_items,
        answers=answers,
        generated_at=datetime.now(timezone.utc),
    )


@staff_interviews.get("/appointments/{appointment_id}/report", response_model=InterviewReportOut)
def interview_report(
    appointment_id: uuid.UUID,
    identity: StaffIdentity = Depends(interview_reader),
    db: Session = Depends(get_db),
) -> InterviewReportOut:
    result = db.scalar(
        select(InterviewResult).where(InterviewResult.appointment_id == appointment_id)
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Interview result not found")
    _staff_result(db, identity, result.id)
    return _build_report(db, result)


@staff_interviews.post(
    "/results/{result_id}/answers/{answer_id}/review", response_model=InterviewReportOut
)
def review_interview_answer(
    result_id: uuid.UUID,
    answer_id: uuid.UUID,
    payload: InterviewAnswerReview,
    identity: StaffIdentity = Depends(interview_reviewer),
    db: Session = Depends(get_db),
) -> InterviewReportOut:
    result, _ = _staff_result(db, identity, result_id)
    if result.status not in {"QCM_DONE", "RESULT_RECORDED"}:
        raise HTTPException(status_code=409, detail="Complete the candidate interview first")
    answer = db.get(InterviewAnswer, answer_id)
    if answer is None or answer.interview_result_id != result.id:
        raise HTTPException(status_code=404, detail="Interview answer not found")
    question = db.get(InterviewQuestion, answer.question_id)
    if question is None or question.question_type != "FREE_TEXT":
        raise HTTPException(status_code=409, detail="Only free-text answers need human review")
    if answer.answer_text is None:
        raise HTTPException(status_code=409, detail="The candidate has not answered this question")
    if payload.human_score > question.points:
        raise HTTPException(status_code=422, detail="Human score cannot exceed the question points")
    if answer.human_score is not None:
        raise HTTPException(status_code=409, detail="This answer has already been reviewed")
    answer.human_score = payload.human_score
    answer.reviewer_note = payload.reviewer_note
    answer.reviewed_by = identity.user.id
    answer.reviewed_at = datetime.now(timezone.utc)
    db.flush()
    remaining = db.scalar(
        select(InterviewAnswer.id)
        .where(
            InterviewAnswer.interview_result_id == result.id,
            InterviewAnswer.human_review_required.is_(True),
            InterviewAnswer.human_score.is_(None),
        )
        .limit(1)
    )
    if remaining is None:
        result.status = "RESULT_RECORDED"
        result.recorded_by = identity.user.id
        result.recorded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(result)
    return _build_report(db, result)


@staff_interviews.post("/results/{result_id}/decision", response_model=InterviewReportOut)
def decide_interview(
    result_id: uuid.UUID,
    payload: InterviewDecision,
    identity: StaffIdentity = Depends(interview_reviewer),
    db: Session = Depends(get_db),
) -> InterviewReportOut:
    result, _ = _staff_result(db, identity, result_id)
    if result.status != "RESULT_RECORDED":
        raise HTTPException(
            status_code=409, detail="Complete human review before recording a decision"
        )
    result.decision = payload.decision
    result.observations = payload.observations
    result.recorded_by = identity.user.id
    result.recorded_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(result)
    return _build_report(db, result)
