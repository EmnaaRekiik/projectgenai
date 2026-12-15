"""Regression contracts for the stabilization; all model calls in this file are fake."""

from datetime import datetime, timedelta, timezone

from app.api.routers import candidates
from app.core.config import get_settings
from app.llm.provider import GeneratedReply, LLMUpstreamTimeout, get_llm_client
from app.main import app

API = "/api/v1"
CONV = API + "/candidates/me/conversations"
PASSWORD = "Test-only-StrongPassword-987!"


def account(client, email):
    reg = client.post(
        API + "/candidates/register",
        json={"email": email, "display_name": "Test candidate", "password": PASSWORD},
    )
    assert reg.status_code == 201, reg.text
    login = client.post(API + "/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    return {"Authorization": "Bearer " + login.json()["access_token"]}


class Fake:
    def __init__(self):
        self.calls = []
        self.fail = False

    def generate(self, messages, settings):
        self.calls.append(messages)
        if self.fail:
            raise LLMUpstreamTimeout("test timeout")
        return GeneratedReply(content="Réponse de test, sans inférence.", model="mock")


def fake_llm():
    cfg = app.dependency_overrides[get_settings]()
    cfg.llm_base_url = "http://127.0.0.1:11434/v1"
    cfg.llm_model = "test-model"
    fake = Fake()
    app.dependency_overrides[get_settings] = lambda: cfg
    app.dependency_overrides[get_llm_client] = lambda: fake
    return fake, cfg


def test_demo_programme_only_in_explicit_scope_and_not_in_llm(client, headers, institution):
    row = client.post(
        API + "/admin/programs",
        headers=headers,
        json={
            "institution_id": institution["id"],
            "code": "DEMO-ISOLATION",
            "title": "[DÉMO] Unique fiction",
            "level": "OTHER",
            "is_demo": True,
        },
    )
    assert row.status_code == 201, row.text
    pid = row.json()["id"]
    url = API + "/admin/programs/" + pid
    proof = {
        "official_source_url": "https://demo.invalid/donnees-fictives",
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "status": "PUBLISHED",
    }
    pub = client.patch(url, headers=headers, json=proof)
    assert pub.status_code == 200, pub.text
    assert client.get(API + "/programs").json()["items"] == []
    assert (
        client.get(API + "/programs", params={"demo": True}).json()["items"][0]["is_demo"] is True
    )
    assert client.get(API + "/programs/" + pid).status_code == 404
    assert client.get(API + "/programs/" + pid, params={"demo": True}).status_code == 200
    assert client.get(API + "/programs/" + pid + "/courses").status_code == 404
    fake, _ = fake_llm()
    v = client.post(API + "/visitor/sessions").json()
    r = client.post(
        API + "/visitor/sessions/" + v["id"] + "/chat",
        headers={"X-Visitor-Token": v["token"]},
        json={"content": "Unique fiction"},
    )
    assert r.status_code == 201, r.text
    assert "Unique fiction" not in fake.calls[0][0].content
    assert r.json()["catalogue_sources"] == []


def test_edit_programme_needs_new_verification(client, headers, draft):
    url = API + "/admin/programs/" + draft["id"]
    proof = {
        "official_source_url": "https://example.edu/verified",
        "verified_at": (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(),
        "status": "PUBLISHED",
    }
    assert client.patch(url, headers=headers, json=proof).status_code == 200
    r = client.patch(url, headers=headers, json={"duration_years": 5, **proof})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "DRAFT" and r.json()["verified_at"] is None
    assert client.get(API + "/programs/" + draft["id"]).status_code == 404
    assert client.patch(url, headers=headers, json={"status": "PUBLISHED"}).status_code == 422
    proof["verified_at"] = datetime.now(timezone.utc).isoformat()
    assert client.patch(url, headers=headers, json=proof).status_code == 200
    assert client.get(API + "/programs/" + draft["id"]).json()["duration_years"] == 5


def test_smtp_failure_does_not_make_registration_look_failed(client, monkeypatch):
    cfg = app.dependency_overrides[get_settings]()
    cfg.smtp_host = "smtp.example.org"
    cfg.smtp_from = "test@example.org"
    app.dependency_overrides[get_settings] = lambda: cfg

    def failure(*args):
        raise OSError("simulated delivery failure")

    monkeypatch.setattr(candidates, "send_verification_email", failure)
    email = "mail-failure@example.org"
    reg = client.post(
        API + "/candidates/register",
        json={"email": email, "display_name": "Mail test", "password": PASSWORD},
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["verification_delivery"] == "delivery_failed"
    assert reg.json()["email_verified_at"] is None
    login = client.post(API + "/candidates/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200, login.text
    assert (
        client.post(
            API + "/candidates/resend-verification",
            headers={"Authorization": "Bearer " + login.json()["access_token"]},
        ).status_code
        == 503
    )


def test_candidate_chat_claim_continuation_and_ownership(client):
    fake, _ = fake_llm()
    v = client.post(API + "/visitor/sessions").json()
    vh = {"X-Visitor-Token": v["token"]}
    assert (
        client.post(
            API + "/visitor/sessions/" + v["id"] + "/chat",
            headers=vh,
            json={"content": "Mon domaine préféré est la robotique."},
        ).status_code
        == 201
    )
    own = account(client, "one@example.org")
    other = account(client, "two@example.org")
    claim = client.post(
        CONV + "/claim",
        headers={**own, **vh},
        json={"visitor_session_id": v["id"], "consent": True},
    )
    assert claim.status_code == 201, claim.text
    cid = claim.json()["id"]
    url = CONV + "/" + cid
    denied = client.post(url + "/chat", headers=other, json={"content": "Accès interdit"})
    assert denied.status_code == 404, denied.text
    chat = client.post(
        url + "/chat", headers=own, json={"content": "Quel est mon domaine préféré ?"}
    )
    assert chat.status_code == 201, chat.text
    assert any(m.content == "Mon domaine préféré est la robotique." for m in fake.calls[-1])
    assert chat.json()["user_message"]["sequence"] == 3
    assert chat.json()["assistant_message"]["sequence"] == 4
    fake.fail = True
    assert (
        client.post(url + "/chat", headers=own, json={"content": "Test timeout"}).status_code == 504
    )
    assert client.get(url + "/messages", headers=own).json()["total"] == 4
    fake.fail = False
    assert (
        client.post(url + "/chat", headers=own, json={"content": "Nouvelle tentative"}).status_code
        == 201
    )
    assert client.get(url + "/messages", headers=own).json()["total"] == 6
    assert client.delete(url, headers=own).status_code == 204
    assert client.get(url, headers=own).status_code == 404


def test_candidate_can_create_new_conversation(client):
    fake, _ = fake_llm()
    own = account(client, "new@example.org")
    created = client.post(CONV, headers=own)
    assert created.status_code == 201, created.text
    url = CONV + "/" + created.json()["id"]
    assert client.post(url + "/chat", headers=own, json={"content": "Bonjour"}).status_code == 201
    assert len(fake.calls) == 1
    assert client.get(url + "/messages", headers=own).json()["total"] == 2


def test_chat_rate_limit_is_enforced_before_inference(client):
    fake, cfg = fake_llm()
    cfg.chat_requests_per_hour = 1
    v = client.post(API + "/visitor/sessions").json()
    url = API + "/visitor/sessions/" + v["id"] + "/chat"
    headers = {"X-Visitor-Token": v["token"]}
    assert client.post(url, headers=headers, json={"content": "Bonjour"}).status_code == 201
    r = client.post(url, headers=headers, json={"content": "Encore"})
    assert r.status_code == 429 and "Retry-After" in r.headers
    assert len(fake.calls) == 1
