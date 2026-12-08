"""Regression: explicit browse scope, precise programme references, policy preserved."""

import uuid

import pytest

from app.agent.contracts import Plan
from app.agent.search_scope import explicit_code_args, normalize_browse
from tests.test_agent_member3 import planner, publish, turn, visitor  # noqa: F401


@pytest.mark.parametrize(
    "question,expected",
    [
        ("Liste les formations de l’IIT, tous niveaux et domaines confondus.", "IIT"),
        ("Liste les formations officielles de l’IIT, tous niveaux et domaines confondus.", "IIT"),
        ("Montre-moi toutes les formations de l’ISB.", "ISB"),
        ("Affiche les programmes.", None),
    ],
)
def test_explicit_browse_scope(question, expected):
    plan = Plan(
        tool="search_programmes",
        arguments={
            "query": "tous niveaux et domaines confondus",
            "institution": "ISB",
            "level": "OTHER",
        },
    )
    result = normalize_browse(plan, question)
    assert result.arguments == ({"institution": expected, "limit": 5} if expected else {"limit": 5})


def test_dont_broaden_specific_or_invalid_request():
    plan = Plan(
        tool="search_programmes",
        arguments={"query": "robotique", "institution": "IIT", "level": "ENGINEERING"},
    )
    assert normalize_browse(plan, "Liste les formations de robotique de l’IIT.") == plan
    invalid = Plan(tool="search_programmes", arguments={"candidate_id": "wrong"})
    assert normalize_browse(invalid, "Liste les formations de l’IIT.") == invalid
    action = Plan(tool="save_profile", arguments={})
    assert normalize_browse(action, "Liste les formations de l’IIT.") == action


def test_exact_code_uses_visible_record_not_model_guess():
    uid = str(uuid.uuid4())
    rows = [{"id": uid, "code": "DEMO-IIT-01", "institution": "IIT"}]
    plan = Plan(tool="get_tuition", arguments={"query": "frais de scolarité de la formation"})
    assert explicit_code_args(plan, "Frais de DEMO-IIT-01 à l’IIT ?", rows).arguments == {
        "programme_id": uid,
        "institution": "IIT",
    }
    assert explicit_code_args(plan, "Frais de DEMO-IIT-01 à l’ISB ?", rows) == plan
    assert explicit_code_args(plan, "Frais de DEMO-IIT-010 ?", rows) == plan
    assert (
        explicit_code_args(
            plan, "Frais de DEMO-IIT-01 ?", rows + [dict(rows[0], id=str(uuid.uuid4()))]
        )
        == plan
    )
    action = Plan(tool="prepare_preregistration", arguments={"programme": {"query": "DEMO-IIT-01"}})
    assert explicit_code_args(action, "DEMO-IIT-01", rows) == action


def test_live_failure_regression_keeps_demo_and_institution_scope(
    client, headers, institution, request
):
    model_stub = request.getfixturevalue("planner")
    demo = publish(client, headers, institution, code="DEMO-SEARCH", demo=True)
    official = publish(client, headers, institution, code="OFFICIAL-SEARCH")
    path, h = visitor(client)
    args = {"query": "tous niveaux et domaines confondus", "institution": "ISB", "level": "OTHER"}
    question = "Liste les formations de l’IIT, tous niveaux et domaines confondus."
    result = turn(
        client, path, h, model_stub, "search_programmes", args, demo=True, question=question
    )
    assert result["status"] == "answered"
    assert [p["id"] for p in result["data"]["programmes"]] == [demo["id"]]
    result = turn(client, path, h, model_stub, "search_programmes", args, question=question)
    assert [p["id"] for p in result["data"]["programmes"]] == [official["id"]]
    r = client.patch(
        "/api/v1/admin/agent/tools/search_programmes",
        headers=headers,
        json={"enabled": True, "institutions": ["ISB"], "allow_demo": True},
    )
    assert r.status_code == 200
    assert (
        turn(client, path, h, model_stub, "search_programmes", args, demo=True, question=question)[
            "status"
        ]
        == "no_data"
    )
