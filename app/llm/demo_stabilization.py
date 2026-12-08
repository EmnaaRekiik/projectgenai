"""Real local inference through the API, using only temporary test identities."""

import secrets
import time

import httpx

from app.core.config import get_settings


def main():
    if get_settings().smtp_host:
        raise RuntimeError(
            "Run the temporary-identity demo before enabling SMTP; it must not send mail to test addresses."
        )
    base = "http://127.0.0.1:8000/api/v1"
    with httpx.Client(base_url=base, timeout=300) as client:
        visitor = None
        bearer = None

        def call(method, path, expected=200, **kwargs):
            start = time.monotonic()
            r = client.request(method, path, **kwargs)
            if r.status_code != expected:
                raise RuntimeError(
                    f"{method} {path}: expected {expected}, got {r.status_code}: {r.text[:300]}"
                )
            return (r.json() if r.content else None), time.monotonic() - start

        try:
            visitor, _ = call("POST", "/visitor/sessions", 201)
            vh = {"X-Visitor-Token": visitor["token"]}
            result, elapsed = call(
                "POST",
                f"/visitor/sessions/{visitor['id']}/chat",
                201,
                headers=vh,
                json={
                    "content": "Bonjour. Mon domaine préféré est la robotique. Je cherche une orientation universitaire."
                },
            )
            print(
                f"Visitor turn: {elapsed:.1f}s | {result['assistant_message']['content']}",
                flush=True,
            )
            email = f"sc-test-{secrets.token_hex(6)}@example.org"
            password = secrets.token_urlsafe(24) + "Aa1!"
            _, _ = call(
                "POST",
                "/candidates/register",
                201,
                json={
                    "email": email,
                    "password": password,
                    "display_name": "Temporary validation candidate",
                },
            )
            login, _ = call(
                "POST", "/candidates/login", json={"email": email, "password": password}
            )
            bearer = {"Authorization": "Bearer " + login["access_token"]}
            conv, _ = call(
                "POST",
                "/candidates/me/conversations/claim",
                201,
                headers={**bearer, **vh},
                json={"visitor_session_id": visitor["id"], "consent": True},
            )
            cid = conv["id"]
            route = f"/candidates/me/conversations/{cid}"
            assert conv["message_count"] == 2
            print("PASS: visitor conversation attached with two messages.", flush=True)
            result, elapsed = call(
                "POST",
                route + "/chat",
                201,
                headers=bearer,
                json={"content": "Quel est mon domaine préféré ?"},
            )
            answer = result["assistant_message"]["content"]
            print(f"Candidate follow-up: {elapsed:.1f}s | {answer}", flush=True)
            history, _ = call("GET", route + "/messages", headers=bearer)
            assert [m["sequence"] for m in history["items"]] == [1, 2, 3, 4]
            assert [m["role"] for m in history["items"]] == [
                "user",
                "assistant",
                "user",
                "assistant",
            ]
            print(
                "PASS: real inference, claimed history, four messages persisted in order.",
                flush=True,
            )
            if "robot" in answer.casefold():
                print("Memory keyword check passed; human review of full answer still required.")
            else:
                print("REVIEW: model did not repeat expected memory keyword; inspect answer.")
        finally:
            if bearer:
                client.delete("/candidates/me", headers=bearer)
            if visitor:
                client.delete(
                    f"/visitor/sessions/{visitor['id']}",
                    headers={"X-Visitor-Token": visitor["token"]},
                )


if __name__ == "__main__":
    main()
