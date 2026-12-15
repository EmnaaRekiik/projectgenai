"""Use real business rows and PostgreSQL with a deterministic planner."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Appointment, AppointmentSlot, Preregistration, StaffUser
from tests import test_agent_member3 as agent_helpers
from tests.test_agent_member3 import BASE, candidate, publish, turn

planner = agent_helpers.planner


def test_confirmed_agent_business_uses_real_rows(
    client, headers, institution, planner, test_engine
):
    p = publish(client, headers, institution)
    path, h = candidate(client)
    prof = turn(
        client,
        path,
        h,
        planner,
        "save_profile",
        {
            "profile": {
                "diploma": "Licence",
                "education_level": "Bac+3",
                "field_of_study": "informatique",
            }
        },
    )
    assert (
        client.post(
            BASE + f"/agent/actions/{prof['action']['id']}/confirm",
            headers=h,
            json={"confirm": True},
        ).status_code
        == 200
    )
    args = {"programme": {"programme_id": p["id"]}}
    proposed = turn(client, path, h, planner, "prepare_preregistration", args)
    assert proposed["status"] == "confirmation_required"
    with Session(test_engine) as db:
        assert db.scalar(select(Preregistration)) is None
    url = BASE + f"/agent/actions/{proposed['action']['id']}/confirm"
    r = client.post(url, headers=h, json={"confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["status"] == "SUBMITTED"
    assert client.post(url, headers=h, json={"confirm": True}).json() == r.json()
    with Session(test_engine) as db:
        assert len(db.scalars(select(Preregistration)).all()) == 1
        import uuid

        now = datetime.now(timezone.utc) + timedelta(days=1)
        manager = db.scalar(select(StaffUser))
        slot = AppointmentSlot(
            institution_id=uuid.UUID(institution["id"]),
            manager_id=manager.id,
            starts_at=now,
            ends_at=now + timedelta(minutes=30),
            status="AVAILABLE",
            location_or_link="Test room",
        )
        db.add(slot)
        db.commit()
        sid = str(slot.id)
    listed = turn(client, path, h, planner, "list_appointment_slots", args)
    assert listed["status"] == "answered"
    assert sid in {s["slot_id"] for s in listed["data"]["slots"]}
    proposed = turn(client, path, h, planner, "book_appointment", {**args, "slot_id": sid})
    assert proposed["status"] == "confirmation_required"
    with Session(test_engine) as db:
        assert db.scalar(select(Appointment)) is None
    url = BASE + f"/agent/actions/{proposed['action']['id']}/confirm"
    r = client.post(url, headers=h, json={"confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["status"] == "CONFIRMED"
    assert client.post(url, headers=h, json={"confirm": True}).json() == r.json()
    with Session(test_engine) as db:
        assert len(db.scalars(select(Appointment)).all()) == 1
