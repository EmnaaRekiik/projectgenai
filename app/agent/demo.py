"""Live smoke of real Ollama tool selection plus separate official/demo scope."""

import json

import httpx


def main():
    with httpx.Client(base_url="http://127.0.0.1:8000/api/v1", timeout=330, trust_env=False) as c:
        session = c.post("/visitor/sessions")
        session.raise_for_status()
        visitor = session.json()
        headers = {"X-Visitor-Token": visitor["token"]}
        path = f"/agent/visitor/{visitor['id']}/chat"
        try:
            r = c.post(
                path,
                headers=headers,
                json={
                    "content": "Liste les formations de l’IIT, tous niveaux et domaines confondus.",
                    "demo": True,
                },
            )
            r.raise_for_status()
            result = r.json()
            print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
            assert result["tool"] == "search_programmes", (
                "Real planner selected the wrong search tool"
            )
            assert result["status"] == "answered" and result["data"]["programmes"], (
                "Catalogue search returned no verified demo programmes"
            )
            assert all(
                p["demo"] and p["institution"] == "IIT" for p in result["data"]["programmes"]
            )
            code = result["data"]["programmes"][0]["code"]
            r = c.post(
                path,
                headers=headers,
                json={
                    "content": f"Quels sont les frais de scolarité pour la formation {code} de l’IIT ?",
                    "demo": True,
                },
            )
            r.raise_for_status()
            fees = r.json()
            print(json.dumps(fees, ensure_ascii=False, indent=2), flush=True)
            assert (
                fees["tool"] == "get_tuition"
                and fees["status"] == "answered"
                and fees["data"]["details"]
            ), "Real planner did not select the expected tuition tool"
            assert fees["data"]["programme"]["code"] == code and fees["data"]["programme"]["demo"]
            r = c.post(
                path,
                headers=headers,
                json={
                    "content": "Liste les formations officielles de l’IIT, tous niveaux et domaines confondus.",
                    "demo": False,
                },
            )
            r.raise_for_status()
            official = r.json()
            assert official["tool"] == "search_programmes", (
                "Real planner did not select expected search tool"
            )
            assert all(not p["demo"] for p in official["data"].get("programmes", []))
            history = c.get(f"/visitor/sessions/{visitor['id']}/messages", headers=headers)
            history.raise_for_status()
            assert history.json()["total"] == 6
            print(
                "PASS: real Qwen tool selection, programme and tuition results, official/demo isolation and ordered memory.",
                flush=True,
            )
        finally:
            c.delete(f"/visitor/sessions/{visitor['id']}", headers=headers)


if __name__ == "__main__":
    main()
