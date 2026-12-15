"""Staff-managed appointment slot and candidate booking contract."""

from datetime import datetime, timedelta, timezone

PASSWORD = "Candidate_123456789!"
SLOTS = "/api/v1/candidates/me/appointment-slots"
APPOINTMENTS = "/api/v1/candidates/me/appointments"
ADMIN_SLOTS = "/api/v1/admin/appointment-slots"


def _candidate(client, email="appointments@example.org"):
    created = client.post(
        "/api/v1/candidates/register",
        json={"email": email, "display_name": "Appointment Candidate", "password": PASSWORD},
    )
    assert created.status_code == 201, created.text
    login = client.post("/api/v1/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _slot_payload(institution, starts_at=None):
    start = starts_at or datetime.now(timezone.utc) + timedelta(days=2)
    return {
        "institution_id": institution["id"],
        "starts_at": start.isoformat(),
        "ends_at": (start + timedelta(minutes=30)).isoformat(),
        "location_or_link": "Room A-12",
    }


def test_staff_slot_is_listed_booked_once_and_scoped_to_candidate(client, headers, institution):
    created = client.post(ADMIN_SLOTS, headers=headers, json=_slot_payload(institution))
    assert created.status_code == 201, created.text
    slot = created.json()
    assert slot["status"] == "AVAILABLE"

    first = _candidate(client, "appointments-one@example.org")
    second = _candidate(client, "appointments-two@example.org")
    available = client.get(SLOTS, headers=first)
    assert available.status_code == 200
    assert [item["id"] for item in available.json()] == [slot["id"]]

    booked = client.post(APPOINTMENTS, headers=first, json={"slot_id": slot["id"]})
    assert booked.status_code == 201, booked.text
    assert booked.json()["status"] == "CONFIRMED"
    assert booked.json()["candidate_id"]

    duplicate = client.post(APPOINTMENTS, headers=second, json={"slot_id": slot["id"]})
    assert duplicate.status_code == 409
    assert client.get(SLOTS, headers=second).json() == []
    assert len(client.get(APPOINTMENTS, headers=first).json()) == 1
    staff_view = client.get(f"{ADMIN_SLOTS}?status=BOOKED", headers=headers)
    assert staff_view.status_code == 200
    assert [item["id"] for item in staff_view.json()] == [slot["id"]]
    appointments = client.get("/api/v1/admin/appointments?status=CONFIRMED", headers=headers)
    assert appointments.status_code == 200
    assert appointments.json()[0]["candidate_id"] == booked.json()["candidate_id"]


def test_candidate_cancellation_reopens_slot_for_next_candidate(client, headers, institution):
    slot_response = client.post(ADMIN_SLOTS, headers=headers, json=_slot_payload(institution))
    assert slot_response.status_code == 201, slot_response.text
    slot = slot_response.json()
    candidate = _candidate(client)
    booking = client.post(APPOINTMENTS, headers=candidate, json={"slot_id": slot["id"]})
    assert booking.status_code == 201, booking.text

    cancelled = client.post(f"{APPOINTMENTS}/{booking.json()['id']}/cancel", headers=candidate)
    assert cancelled.status_code == 204
    assert [item["id"] for item in client.get(SLOTS, headers=candidate).json()] == [slot["id"]]
    next_candidate = _candidate(client, "appointments-next@example.org")
    rebooked = client.post(APPOINTMENTS, headers=next_candidate, json={"slot_id": slot["id"]})
    assert rebooked.status_code == 201, rebooked.text
    assert rebooked.json()["slot_id"] == slot["id"]


def test_staff_rejects_non_future_or_naive_slot_times(client, headers, institution):
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    response = client.post(
        ADMIN_SLOTS, headers=headers, json=_slot_payload(institution, starts_at=past)
    )
    assert response.status_code == 422

    payload = _slot_payload(institution)
    payload["starts_at"] = payload["starts_at"].replace("+00:00", "")
    response = client.post(ADMIN_SLOTS, headers=headers, json=payload)
    assert response.status_code == 422


def test_academic_staff_cannot_create_slots_for_another_institution(client, headers, institution):
    other_institution = client.post(
        "/api/v1/institutions",
        headers=headers,
        json={"code": "ISB", "name": "Institut Supérieur de Bizerte"},
    )
    assert other_institution.status_code == 201, other_institution.text
    password = "AppointmentManager_12345!"
    created_staff = client.post(
        "/api/v1/staff",
        headers=headers,
        json={
            "email": "academic@example.org",
            "display_name": "IIT Academic",
            "password": password,
            "role": "ACADEMIC_IIT",
            "institution_id": institution["id"],
        },
    )
    assert created_staff.status_code == 201, created_staff.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "academic@example.org", "password": password},
    )
    assert login.status_code == 200, login.text
    academic_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    created = client.post(
        ADMIN_SLOTS,
        headers=academic_headers,
        json=_slot_payload(other_institution.json()),
    )
    assert created.status_code == 404


def test_deleting_candidate_releases_future_booked_slot(client, headers, institution):
    slot_response = client.post(ADMIN_SLOTS, headers=headers, json=_slot_payload(institution))
    assert slot_response.status_code == 201, slot_response.text
    slot_id = slot_response.json()["id"]
    first = _candidate(client, "appointments-deleted@example.org")
    booking = client.post(APPOINTMENTS, headers=first, json={"slot_id": slot_id})
    assert booking.status_code == 201, booking.text

    deleted = client.delete("/api/v1/candidates/me", headers=first)
    assert deleted.status_code == 204
    second = _candidate(client, "appointments-after-delete@example.org")
    available = client.get(SLOTS, headers=second)
    assert [item["id"] for item in available.json()] == [slot_id]
