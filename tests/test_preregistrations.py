"""Candidate preregistration lifecycle, consent, and record isolation."""

from datetime import datetime, timezone

PASSWORD = "Candidate_123456789!"
BASE = "/api/v1/candidates/me/preregistrations"


def _candidate(client, email):
    response = client.post(
        "/api/v1/candidates/register",
        json={"email": email, "display_name": "Candidate Student", "password": PASSWORD},
    )
    assert response.status_code == 201, response.text
    login = client.post("/api/v1/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _publish(client, headers, draft):
    response = client.patch(
        f"/api/v1/admin/programs/{draft['id']}",
        headers=headers,
        json={
            "status": "PUBLISHED",
            "official_source_url": "https://iit.example.org/programme",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert response.status_code == 200, response.text


def test_candidate_preregistration_draft_submit_cancel_lifecycle(client, headers, draft):
    candidate = _candidate(client, "prereg-one@example.org")
    _publish(client, headers, draft)

    created = client.post(BASE, headers=candidate, json={"program_id": draft["id"]})
    assert created.status_code == 201, created.text
    preregistration_id = created.json()["id"]
    assert created.json()["status"] == "DRAFT"
    assert created.json()["consent_given_at"] is None

    listed = client.get(BASE, headers=candidate)
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [preregistration_id]

    submitted = client.post(
        f"{BASE}/{preregistration_id}/submit",
        headers=candidate,
        json={"consent": True},
    )
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["status"] == "SUBMITTED"
    assert submitted.json()["consent_given_at"] is not None
    assert submitted.json()["submitted_at"] is not None

    edit = client.patch(
        f"{BASE}/{preregistration_id}",
        headers=candidate,
        json={"program_id": draft["id"]},
    )
    assert edit.status_code == 409

    cancelled = client.post(f"{BASE}/{preregistration_id}/cancel", headers=candidate)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"


def test_candidate_can_cancel_draft_without_consent(client, headers, draft):
    candidate = _candidate(client, "prereg-cancel-draft@example.org")
    _publish(client, headers, draft)
    created = client.post(BASE, headers=candidate, json={"program_id": draft["id"]})
    assert created.status_code == 201

    cancelled = client.post(f"{BASE}/{created.json()['id']}/cancel", headers=candidate)
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["consent_given_at"] is None


def test_preregistration_requires_published_program_and_explicit_consent(client, headers, draft):
    candidate = _candidate(client, "prereg-draft@example.org")
    unpublished = client.post(BASE, headers=candidate, json={"program_id": draft["id"]})
    assert unpublished.status_code == 404

    _publish(client, headers, draft)
    created = client.post(BASE, headers=candidate, json={"program_id": draft["id"]})
    preregistration_id = created.json()["id"]
    assert created.status_code == 201
    assert (
        client.post(f"{BASE}/{preregistration_id}/submit", headers=candidate, json={}).status_code
        == 422
    )
    assert (
        client.post(
            f"{BASE}/{preregistration_id}/submit",
            headers=candidate,
            json={"consent": False},
        ).status_code
        == 422
    )
    assert client.get(f"{BASE}/{preregistration_id}", headers=candidate).json()["status"] == "DRAFT"


def test_preregistration_is_private_and_active_programme_is_unique(client, headers, draft):
    first = _candidate(client, "prereg-private-one@example.org")
    second = _candidate(client, "prereg-private-two@example.org")
    _publish(client, headers, draft)

    created = client.post(BASE, headers=first, json={"program_id": draft["id"]})
    assert created.status_code == 201, created.text
    preregistration_id = created.json()["id"]

    assert client.get(f"{BASE}/{preregistration_id}", headers=second).status_code == 404
    duplicate = client.post(BASE, headers=first, json={"program_id": draft["id"]})
    assert duplicate.status_code == 409
    assert client.delete(f"{BASE}/{preregistration_id}", headers=second).status_code == 404
    assert client.delete(f"{BASE}/{preregistration_id}", headers=first).status_code == 204
    assert client.get(f"{BASE}/{preregistration_id}", headers=first).status_code == 404


def test_candidate_preregistration_endpoints_require_candidate_token(client, headers):
    assert client.get(BASE, headers=headers).status_code == 401
    assert client.get(BASE).status_code == 401


def test_candidate_can_edit_only_a_draft_programme(client, headers, draft, institution):
    candidate = _candidate(client, "prereg-edit@example.org")
    _publish(client, headers, draft)
    second_draft = client.post(
        "/api/v1/admin/programs",
        headers=headers,
        json={
            "institution_id": institution["id"],
            "code": "DEMO-LIC-2",
            "title": "Second fictitious programme",
            "level": "LICENCE",
        },
    )
    assert second_draft.status_code == 201
    second_program = client.patch(
        f"/api/v1/admin/programs/{second_draft.json()['id']}",
        headers=headers,
        json={
            "status": "PUBLISHED",
            "official_source_url": "https://iit.example.org/second",
            "verified_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    assert second_program.status_code == 200

    created = client.post(BASE, headers=candidate, json={"program_id": draft["id"]})
    assert created.status_code == 201
    updated = client.patch(
        f"{BASE}/{created.json()['id']}",
        headers=candidate,
        json={"program_id": second_program.json()["id"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["program_id"] == second_program.json()["id"]
