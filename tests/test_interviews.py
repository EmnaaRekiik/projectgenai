"""Interview question bank, candidate progression, objective scoring and human review."""

from datetime import datetime, timedelta, timezone

PASSWORD = "Candidate_123456789!"
QUESTION_BANK = "/api/v1/admin/programs"
SLOTS = "/api/v1/admin/appointment-slots"
APPOINTMENTS = "/api/v1/candidates/me/appointments"
INTERVIEWS = "/api/v1/candidates/me/appointments"
STAFF_INTERVIEWS = "/api/v1/admin/interviews"


def _candidate(client):
    email = "interview@example.org"
    created = client.post(
        "/api/v1/candidates/register",
        json={"email": email, "display_name": "Interview Candidate", "password": PASSWORD},
    )
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _program(client, headers, institution):
    created = client.post(
        "/api/v1/admin/programs",
        headers=headers,
        json={
            "institution_id": institution["id"],
            "code": "INTERVIEW-ENG-1",
            "title": "Interview engineering programme",
            "level": "ENGINEERING",
        },
    )
    assert created.status_code == 201, created.text
    program_id = created.json()["id"]
    published = client.patch(
        f"/api/v1/admin/programs/{program_id}",
        headers=headers,
        json={
            "status": "PUBLISHED",
            "official_source_url": "https://iit.example.org/interview",
            "verified_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert published.status_code == 200, published.text
    return published.json()


def _appointment(client, headers, candidate, institution, program):
    prereg = client.post(
        "/api/v1/candidates/me/preregistrations",
        headers=candidate,
        json={"program_id": program["id"]},
    )
    assert prereg.status_code == 201, prereg.text
    submitted = client.post(
        f"/api/v1/candidates/me/preregistrations/{prereg.json()['id']}/submit",
        headers=candidate,
        json={"consent": True},
    )
    assert submitted.status_code == 200, submitted.text

    start = datetime.now(timezone.utc) + timedelta(days=2)
    slot = client.post(
        SLOTS,
        headers=headers,
        json={
            "institution_id": institution["id"],
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=30)).isoformat(),
            "location_or_link": "Interview room",
        },
    )
    assert slot.status_code == 201, slot.text
    booked = client.post(
        APPOINTMENTS,
        headers=candidate,
        json={"slot_id": slot.json()["id"], "preregistration_id": prereg.json()["id"]},
    )
    assert booked.status_code == 201, booked.text
    return booked.json()


def _objective_question():
    return {
        "question_text": "Which structure provides FIFO ordering?",
        "question_type": "OBJECTIVE",
        "difficulty": "EASY",
        "competency": "Algorithms",
        "evaluation_criteria": "Select the queue data structure.",
        "points": "5.00",
        "options": [
            {"key": "A", "text": "Stack"},
            {"key": "B", "text": "Queue"},
        ],
        "answer_key": "B",
        "reference_answer": "A queue processes items in first-in, first-out order.",
    }


def _free_text_question():
    return {
        "question_text": "Explain how you would investigate a production outage.",
        "question_type": "FREE_TEXT",
        "difficulty": "MEDIUM",
        "competency": "Problem solving",
        "evaluation_criteria": "Look for safe triage, evidence gathering, and clear communication.",
        "points": "5.00",
        "reference_answer": "Assess impact, gather logs and metrics, test a reversible mitigation.",
    }


def test_question_bank_rejects_invalid_objective_answer_key(client, headers, institution):
    program = _program(client, headers, institution)
    payload = _objective_question()
    payload["answer_key"] = "missing"
    response = client.post(
        f"{QUESTION_BANK}/{program['id']}/interview-questions",
        headers=headers,
        json=payload,
    )
    assert response.status_code == 422


def test_interview_progress_scores_objective_and_flags_free_text_for_review(
    client, headers, institution
):
    candidate = _candidate(client)
    program = _program(client, headers, institution)
    appointment = _appointment(client, headers, candidate, institution, program)
    objective = client.post(
        f"{QUESTION_BANK}/{program['id']}/interview-questions",
        headers=headers,
        json=_objective_question(),
    )
    free_text = client.post(
        f"{QUESTION_BANK}/{program['id']}/interview-questions",
        headers=headers,
        json=_free_text_question(),
    )
    assert objective.status_code == 201, objective.text
    assert free_text.status_code == 201, free_text.text

    path = f"{INTERVIEWS}/{appointment['id']}/interview"
    progress = client.post(f"{path}/start", headers=candidate)
    assert progress.status_code == 200, progress.text
    assert progress.json()["current_question"]["question_text"]
    assert "answer_key" not in progress.json()["current_question"]
    assert "reference_answer" not in progress.json()["current_question"]

    first_question = progress.json()["current_question"]
    if first_question["question_type"] == "OBJECTIVE":
        invalid_choice = client.post(
            f"{path}/answers",
            headers=candidate,
            json={"answer_id": first_question["id"], "answer_text": "not-an-option"},
        )
        assert invalid_choice.status_code == 422
        current = client.get(f"{path}/next", headers=candidate)
        assert current.json()["current_question"]["id"] == first_question["id"]

    skipped = client.post(
        f"{path}/answers",
        headers=candidate,
        json={"answer_id": "00000000-0000-0000-0000-000000000001", "answer_text": "B"},
    )
    assert skipped.status_code == 409
    while not progress.json()["complete"]:
        question = progress.json()["current_question"]
        answer = (
            "B"
            if question["question_type"] == "OBJECTIVE"
            else "I would assess impact and gather evidence."
        )
        progress = client.post(
            f"{path}/answers",
            headers=candidate,
            json={"answer_id": question["id"], "answer_text": answer},
        )
        assert progress.status_code == 200, progress.text

    assert progress.json()["status"] == "QCM_DONE"
    assert progress.json()["questions_remaining"] == 0
    assert progress.json()["qcm_score"] is None
    report_response = client.get(
        f"{STAFF_INTERVIEWS}/appointments/{appointment['id']}/report", headers=headers
    )
    assert report_response.status_code == 200, report_response.text
    report = report_response.json()
    assert report["qcm_score"] == "100.00"
    assert report["human_review_required"] is True
    assert len(report["answers_requiring_review"]) == 1
    assert report["competencies"][0]["score"] is not None

    premature = client.post(
        f"{STAFF_INTERVIEWS}/results/{report['interview_result_id']}/decision",
        headers=headers,
        json={"decision": "ADMITTED", "observations": "Decision before review"},
    )
    assert premature.status_code == 409

    pending = report["answers_requiring_review"][0]
    reviewed = client.post(
        f"{STAFF_INTERVIEWS}/results/{report['interview_result_id']}/answers/{pending['id']}/review",
        headers=headers,
        json={"human_score": "4.00", "reviewer_note": "Clear and evidence-based response."},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["status"] == "RESULT_RECORDED"
    assert reviewed.json()["human_review_required"] is False
    assert "Problem solving" in reviewed.json()["strengths"]

    decision = client.post(
        f"{STAFF_INTERVIEWS}/results/{report['interview_result_id']}/decision",
        headers=headers,
        json={"decision": "WAITLIST", "observations": "Human decision after reviewing report."},
    )
    assert decision.status_code == 200, decision.text
    assert decision.json()["decision"] == "WAITLIST"


def test_objective_only_interview_scores_incorrect_answer_and_never_auto_decides(
    client, headers, institution
):
    candidate = _candidate(client)
    program = _program(client, headers, institution)
    appointment = _appointment(client, headers, candidate, institution, program)
    question = client.post(
        f"{QUESTION_BANK}/{program['id']}/interview-questions",
        headers=headers,
        json=_objective_question(),
    )
    assert question.status_code == 201, question.text
    path = f"{INTERVIEWS}/{appointment['id']}/interview"
    progress = client.post(f"{path}/start", headers=candidate).json()
    prompt = progress["current_question"]
    wrong = "A" if prompt["question_type"] == "OBJECTIVE" else "B"
    answered = client.post(
        f"{path}/answers",
        headers=candidate,
        json={"answer_id": prompt["id"], "answer_text": wrong},
    )
    assert answered.status_code == 200, answered.text
    report = client.get(
        f"{STAFF_INTERVIEWS}/appointments/{appointment['id']}/report", headers=headers
    )
    assert report.status_code == 200, report.text
    assert report.json()["qcm_score"] == "0.00"
    assert report.json()["decision"] is None
