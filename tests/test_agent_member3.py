"""Member 3 integration tests. Planner is simulated here; live demo uses actual Ollama."""

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.business import BusinessService, get_business_service
from app.agent.models import AgentAction
from app.core.config import get_settings
from app.llm.provider import GeneratedReply, get_llm_client
from app.main import app
from app.models import AcademicProfile, ProgramTuition

BASE = "/api/v1"
PASSWORD = "Test-Candidate-Password-123!"


class Planner:
    def __init__(self):
        self.plan = {"tool": "greeting"}
        self.prompts = []

    def generate(self, messages, settings):
        self.prompts.append(messages)
        return GeneratedReply(
            json.dumps(self.plan) if isinstance(self.plan, dict) else self.plan, "test-planner"
        )


@pytest.fixture
def planner(client):
    m = Planner()
    original = app.dependency_overrides[get_settings]

    def settings():
        return original().model_copy(
            update={"llm_base_url": "http://127.0.0.1:11434/v1", "llm_model": "test-planner"}
        )

    app.dependency_overrides[get_settings] = settings
    app.dependency_overrides[get_llm_client] = lambda: m
    return m


def visitor(client):
    r = client.post(BASE + "/visitor/sessions")
    assert r.status_code == 201, r.text
    s = r.json()
    return BASE + f"/agent/visitor/{s['id']}/chat", {"X-Visitor-Token": s["token"]}


def candidate(client):
    email = f"{uuid.uuid4().hex}@example.org"
    r = client.post(
        BASE + "/candidates/register",
        json={"email": email, "display_name": "Candidate", "password": PASSWORD},
    )
    assert r.status_code == 201, r.text
    r = client.post(BASE + "/candidates/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    h = {"Authorization": "Bearer " + r.json()["access_token"]}
    r = client.post(BASE + "/candidates/me/conversations", headers=h)
    assert r.status_code == 201, r.text
    return BASE + f"/agent/candidate/{r.json()['id']}/chat", h


def turn(client, path, h, planner, tool, args=None, demo=False, question="Question de test"):
    planner.plan = {"tool": tool, "arguments": args or {}}
    r = client.post(path, headers=h, json={"content": question, "demo": demo})
    assert r.status_code == 201, r.text
    return r.json()


def publish(client, headers, institution, *, code="TEST-INFO", demo=False):
    r = client.post(
        BASE + "/admin/programs",
        headers=headers,
        json={
            "institution_id": institution["id"],
            "code": code,
            "title": "Génie informatique",
            "level": "ENGINEERING",
            "is_demo": demo,
        },
    )
    assert r.status_code == 201, r.text
    p = r.json()
    r = client.patch(
        BASE + f"/admin/programs/{p['id']}",
        headers=headers,
        json={
            "status": "PUBLISHED",
            "official_source_url": "https://demo.invalid/source"
            if demo
            else "https://iit.example.edu/official",
            "verified_at": (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat(),
        },
    )
    assert r.status_code == 200, r.text
    return p


def test_planner_real_contract_and_scope(client, headers, institution, planner):
    p = publish(client, headers, institution)
    d = publish(client, headers, institution, code="DEMO-AGENT", demo=True)
    path, h = visitor(client)
    result = turn(client, path, h, planner, "search_programmes", {"institution": "IIT"})
    assert [p["id"]] == [x["id"] for x in result["data"]["programmes"]]
    demo = turn(client, path, h, planner, "search_programmes", {"institution": "IIT"}, demo=True)
    assert [d["id"]] == [x["id"] for x in demo["data"]["programmes"]]
    assert "DÉMONSTRATION" in demo["reply"]["assistant_message"]["content"]
    assert result["reply"]["catalogue_sources"] == []
    assert len(planner.prompts) == 2
    assert "Question de test" in planner.prompts[-1][-1].content


def test_invalid_unknown_and_visitor_mutations(client, planner):
    path, h = visitor(client)
    assert (
        turn(client, path, h, planner, "execute_sql", {"sql": "DELETE FROM programs"})["status"]
        == "denied"
    )
    assert (
        turn(client, path, h, planner, "save_profile", {"profile": {"diploma": "Bac"}})["status"]
        == "denied"
    )
    assert (
        turn(client, path, h, planner, "search_programmes", {"candidate_id": str(uuid.uuid4())})[
            "status"
        ]
        == "clarification"
    )
    planner.plan = "not JSON"
    r = client.post(path, headers=h, json={"content": "Bonjour"})
    assert r.status_code == 201 and r.json()["planner_fallback"]
    assert client.post(path, json={"content": "Bonjour"}).status_code == 401


def test_tuition_returns_verified_valid_rows_only(
    client, headers, institution, planner, test_engine
):
    p = publish(client, headers, institution)
    now = datetime.now(timezone.utc)
    with Session(test_engine) as db:
        for label, ver, start, end in [
            ("Annuel", now - timedelta(days=1), now - timedelta(days=2), now + timedelta(days=1)),
            ("Expiré", now - timedelta(days=2), now - timedelta(days=3), now - timedelta(days=1)),
            ("Brouillon", None, None, None),
        ]:
            db.add(
                ProgramTuition(
                    program_id=uuid.UUID(p["id"]),
                    label=label,
                    amount=1200,
                    currency="TND",
                    academic_year="2026-2027",
                    publication_status="PUBLISHED",
                    valid_from=start,
                    valid_to=end,
                    verified_at=ver,
                    official_source_url="https://iit.example.edu/fees",
                )
            )
        db.commit()
    path, h = visitor(client)
    result = turn(client, path, h, planner, "get_tuition", {"programme_id": p["id"]})
    assert result["status"] == "answered"
    assert [x["label"] for x in result["data"]["details"]] == ["Annuel"]
    assert "1200" in result["reply"]["assistant_message"]["content"]
    client.patch(
        BASE + f"/admin/programs/{p['id']}", headers=headers, json={"title": "Edited programme"}
    )
    assert (
        turn(client, path, h, planner, "get_tuition", {"programme_id": p["id"]})["status"]
        == "no_data"
    )


def test_config_blocks_tools_and_sources(client, headers, institution, planner):
    publish(client, headers, institution)
    path, h = visitor(client)
    url = BASE + "/admin/agent/tools/search_programmes"
    assert client.patch(url, json={"enabled": False, "institutions": ["IIT"]}).status_code == 401
    assert (
        client.patch(
            url, headers=headers, json={"enabled": True, "institutions": ["ISB"]}
        ).status_code
        == 200
    )
    assert turn(client, path, h, planner, "search_programmes", {})["status"] == "no_data"
    assert (
        client.patch(
            url, headers=headers, json={"enabled": False, "institutions": ["IIT"]}
        ).status_code
        == 200
    )
    assert turn(client, path, h, planner, "search_programmes", {})["status"] == "denied"


def test_profile_confirmation_ownership_and_idempotence(client, planner, test_engine):
    path, h = candidate(client)
    other, other_h = candidate(client)
    del other
    result = turn(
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
                "career_goal": "ingénieur informatique",
            }
        },
    )
    assert result["status"] == "confirmation_required"
    action = result["action"]["id"]
    with Session(test_engine) as db:
        assert db.scalar(select(AcademicProfile)) is None
        assert db.get(AgentAction, uuid.UUID(action)).status == "PENDING"
    url = BASE + f"/agent/actions/{action}/confirm"
    assert client.post(url, headers=other_h, json={"confirm": True}).status_code == 404
    assert client.post(url, headers=h, json={"confirm": False}).status_code == 422
    r = client.post(url, headers=h, json={"confirm": True})
    assert r.status_code == 200, r.text
    assert r.json()["result"]["profile"]["diploma"] == "Licence"
    assert client.post(url, headers=h, json={"confirm": True}).json() == r.json()
    assert (
        turn(client, path, h, planner, "get_profile")["data"]["profile"]["field_of_study"]
        == "informatique"
    )


def test_disabled_or_expired_action_cannot_execute(client, headers, planner, test_engine):
    path, h = candidate(client)
    result = turn(client, path, h, planner, "save_profile", {"profile": {"diploma": "Bac"}})
    aid = result["action"]["id"]
    url = BASE + f"/agent/actions/{aid}/confirm"
    r = client.patch(
        BASE + "/admin/agent/tools/save_profile",
        headers=headers,
        json={"enabled": False, "institutions": ["IIT", "ISB"]},
    )
    assert r.status_code == 200, r.text
    assert client.post(url, headers=h, json={"confirm": True}).status_code == 403
    client.patch(
        BASE + "/admin/agent/tools/save_profile",
        headers=headers,
        json={"enabled": True, "institutions": ["IIT", "ISB"]},
    )
    with Session(test_engine) as db:
        db.get(AgentAction, uuid.UUID(aid)).expires_at = datetime.now(timezone.utc) - timedelta(
            minutes=1
        )
        db.commit()
    assert client.post(url, headers=h, json={"confirm": True}).status_code == 409


def test_progressive_orientation(client, headers, institution, planner):
    p = publish(client, headers, institution)
    path, h = visitor(client)
    partial = turn(client, path, h, planner, "orientation", {"profile": {"diploma": "Licence"}})
    assert partial["status"] == "clarification" and partial["data"]["missing"]
    complete = turn(
        client,
        path,
        h,
        planner,
        "orientation",
        {
            "profile": {
                "education_level": "Bac+3",
                "field_of_study": "informatique",
                "career_goal": "ingénieur informatique",
            }
        },
    )
    assert complete["status"] == "answered"
    assert complete["data"]["recommendations"][0]["id"] == p["id"]
    assert complete["data"]["recommendations"][0]["eligibility"] == "not_determined"


def test_business_unavailable_and_confirmed_adapter(client, headers, institution, planner):
    app.dependency_overrides[get_business_service] = BusinessService
    p = publish(client, headers, institution)
    path, h = candidate(client)
    plan = turn(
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
    r = client.post(
        BASE + f"/agent/actions/{plan['action']['id']}/confirm", headers=h, json={"confirm": True}
    )
    assert r.status_code == 200, r.text
    result = turn(
        client,
        path,
        h,
        planner,
        "prepare_preregistration",
        {"programme": {"programme_id": p["id"]}},
    )
    assert result["status"] == "confirmation_required"
    url = BASE + f"/agent/actions/{result['action']['id']}/confirm"
    assert client.post(url, headers=h, json={"confirm": True}).status_code == 503
    assert (
        turn(
            client,
            path,
            h,
            planner,
            "list_appointment_slots",
            {"programme": {"programme_id": p["id"]}},
        )["status"]
        == "unavailable"
    )

    class FakeBusiness(BusinessService):
        available = True

        def __init__(self):
            self.calls = []

        def preregister(self, db, **kw):
            self.calls.append(kw)
            return {"request_id": "fixture-only", "status": "SUBMITTED"}

        def list_slots(self, db, **kw):
            return [
                {
                    "slot_id": "fixture-slot",
                    "starts_at": "2027-01-02T09:00:00+01:00",
                    "ends_at": "2027-01-02T09:30:00+01:00",
                }
            ]

        def reserve(self, db, **kw):
            self.calls.append(kw)
            return {"appointment_id": "fixture-only", "status": "CONFIRMED"}

    fake = FakeBusiness()
    app.dependency_overrides[get_business_service] = lambda: fake
    r = client.post(url, headers=h, json={"confirm": True})
    assert r.status_code == 200, r.text
    assert (
        client.post(url, headers=h, json={"confirm": True}).status_code == 200
        and len(fake.calls) == 1
    )
    slots = turn(
        client, path, h, planner, "list_appointment_slots", {"programme": {"programme_id": p["id"]}}
    )
    assert slots["data"]["slots"][0]["slot_id"] == "fixture-slot"
    book = turn(
        client,
        path,
        h,
        planner,
        "book_appointment",
        {"programme": {"programme_id": p["id"]}, "slot_id": "fixture-slot"},
    )
    assert book["status"] == "confirmation_required" and len(fake.calls) == 1
    r = client.post(
        BASE + f"/agent/actions/{book['action']['id']}/confirm", headers=h, json={"confirm": True}
    )
    assert r.status_code == 200, r.text
    assert len(fake.calls) == 2


def test_working_profile_isolated_by_session_and_demo(client, planner):
    path, h = visitor(client)
    other, other_h = visitor(client)
    a = turn(client, path, h, planner, "orientation", {"profile": {"diploma": "Licence"}})
    assert a["data"]["profile"]["diploma"] == "Licence"
    b = turn(client, other, other_h, planner, "orientation", {})
    assert "diploma" not in b["data"]["profile"]
    c = turn(client, path, h, planner, "orientation", {}, demo=True)
    assert "diploma" not in c["data"]["profile"]
    d = turn(client, path, h, planner, "orientation", {"profile": {"education_level": "Bac+3"}})
    assert d["data"]["profile"]["diploma"] == "Licence"


def test_save_existing_working_profile_requires_confirmation(client, planner, test_engine):
    path, h = candidate(client)
    turn(
        client,
        path,
        h,
        planner,
        "orientation",
        {"profile": {"diploma": "Bac", "field_of_study": "sciences"}},
    )
    proposed = turn(client, path, h, planner, "save_profile", {})
    assert proposed["action"]["payload"]["profile"] == {
        "diploma": "Bac",
        "field_of_study": "sciences",
    }
    with Session(test_engine) as db:
        assert db.scalar(select(AcademicProfile)) is None
    url = BASE + f"/agent/actions/{proposed['action']['id']}"
    assert client.delete(url, headers=h).status_code == 204
    assert client.post(url + "/confirm", headers=h, json={"confirm": True}).status_code == 409
    with Session(test_engine) as db:
        assert db.scalar(select(AcademicProfile)) is None


def test_tool_can_be_disabled_after_plan_before_execution(client, headers, institution, planner):
    publish(client, headers, institution)
    path, h = visitor(client)
    assert turn(client, path, h, planner, "search_programmes", {})["status"] == "answered"
    url = BASE + "/admin/agent/tools/search_programmes"
    assert (
        client.patch(
            url,
            headers=headers,
            json={"enabled": False, "institutions": ["IIT", "ISB"], "allow_demo": True},
        ).status_code
        == 200
    )
    assert turn(client, path, h, planner, "search_programmes", {})["status"] == "denied"
    assert "search_programmes:" not in planner.prompts[-1][0].content.split("Outils autorisés:")[-1]


def test_business_action_not_executed_if_programme_withdrawn(client, headers, institution, planner):
    p = publish(client, headers, institution)
    path, h = candidate(client)
    plan = turn(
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
    r = client.post(
        BASE + f"/agent/actions/{plan['action']['id']}/confirm", headers=h, json={"confirm": True}
    )
    assert r.status_code == 200, r.text
    prepared = turn(
        client,
        path,
        h,
        planner,
        "prepare_preregistration",
        {"programme": {"programme_id": p["id"]}},
    )
    assert prepared["status"] == "confirmation_required"
    assert client.delete(BASE + f"/admin/programs/{p['id']}", headers=headers).status_code == 204
    assert (
        client.post(
            BASE + f"/agent/actions/{prepared['action']['id']}/confirm",
            headers=h,
            json={"confirm": True},
        ).status_code
        == 409
    )


def test_confirmation_list_does_not_leak_other_candidate_actions(client, planner):
    path, h = candidate(client)
    other, other_h = candidate(client)
    del other
    p = turn(client, path, h, planner, "save_profile", {"profile": {"diploma": "Bac"}})
    assert [x["id"] for x in client.get(BASE + "/agent/actions", headers=h).json()] == [
        p["action"]["id"]
    ]
    assert client.get(BASE + "/agent/actions", headers=other_h).json() == []
