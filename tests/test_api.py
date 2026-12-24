import copy
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db, llm  # noqa: E402
from app.config import V2_AGENT_ENV, load_database_urls  # noqa: E402
from app.main import create_app  # noqa: E402

_URLS = load_database_urls()
TEST_DATABASE_URL = _URLS.test_database_url

if TEST_DATABASE_URL is None:
    pytest.skip(
        "TEST_DATABASE_URL is not set; skipping API tests",
        allow_module_level=True,
    )

if _URLS.database_url is not None and TEST_DATABASE_URL == _URLS.database_url:
    raise RuntimeError(
        "TEST_DATABASE_URL equals DATABASE_URL; refusing to run tests against "
        "the application database"
    )

CASE_PATH = ROOT / "cases" / "trb-js-001.json"
API_KEY = "sk-or-test-api-key-secret"
EXPECTED_AGENTS = [
    "jon",
    "tyrion",
    "daenerys",
    "grey-worm",
    "judge_a_duty",
    "judge_b_harm",
    "judge_c_power",
]
V2_MODELS = {
    "jon": "v2-jon-model",
    "tyrion": "v2-tyrion-model",
    "daenerys": "v2-daenerys-model",
    "grey-worm": "v2-grey-worm-model",
    "judge_a_duty": "v2-judge-a-model",
    "judge_b_harm": "v2-judge-b-model",
    "judge_c_power": "v2-judge-c-model",
}


@pytest.fixture(scope="module", autouse=True)
def initialize_schema() -> None:
    db.init_db(TEST_DATABASE_URL)


@pytest.fixture(autouse=True)
def empty_tables() -> None:
    with psycopg.connect(TEST_DATABASE_URL, prepare_threshold=None) as conn:
        conn.execute(
            "TRUNCATE TABLE llm_calls, agent_outputs, runs RESTART IDENTITY CASCADE"
        )


@pytest.fixture(autouse=True)
def test_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_MODE", "true")
    monkeypatch.setenv("TRIBUNAL_MODEL", "test-primary-model")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "test-fallback-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", API_KEY)
    for env_name in V2_AGENT_ENV.values():
        monkeypatch.setenv(env_name, "")


def set_v2_models(monkeypatch: pytest.MonkeyPatch) -> None:
    for agent_id, env_name in V2_AGENT_ENV.items():
        monkeypatch.setenv(env_name, V2_MODELS[agent_id])


@pytest.fixture
def client(empty_tables: None) -> Any:
    with TestClient(create_app(TEST_DATABASE_URL)) as test_client:
        yield test_client


def load_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def failed_result(
    role: str,
    agent_id: str,
    reason: str = "rate limit reached",
    outcome: str = "rate_limited",
) -> llm.AgentResult:
    return llm.AgentResult(
        role=role,
        agent_id=agent_id,
        status="failed",
        output=None,
        model_used=None,
        fallback_used=False,
        failure_reason=reason,
        calls=[
            llm.CallRecord(
                agent_id=agent_id,
                attempt=1,
                model="test-primary-model",
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                latency_ms=0,
                outcome=outcome,
                error_message=reason,
                raw_text=None,
            )
        ],
        test_mode=False,
    )


def test_health_and_default_case(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"ok": True}

    case = client.get("/api/case/default")
    assert case.status_code == 200
    body = case.json()
    assert body["case_id"] == "TRB-JS-001"
    assert len(body["advocates"]) == 4


def test_post_default_runs_to_complete(client: TestClient) -> None:
    response = client.post(
        "/api/runs",
        json={"use_default": True, "version": 1},
    )
    assert response.status_code == 202
    run_id = response.json()["run_id"]

    detail = client.get(f"/api/runs/{run_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == "complete"
    assert body["test_mode"] is True
    assert body["version"] == 1
    assert body["error_summary"] is None

    agents = body["agents"]
    assert [agent["agent_id"] for agent in agents] == EXPECTED_AGENTS
    assert all(agent["status"] == "done" for agent in agents)
    assert all(agent["output"] is not None for agent in agents)

    verdicts = [
        agent["output"]["verdict"]
        for agent in agents
        if agent["role"] == "judge"
    ]
    assert Counter(verdicts) == {
        "JUSTIFIED": 2,
        "NOT JUSTIFIED": 1,
    }

    listed = client.get("/api/runs")
    assert listed.status_code == 200
    rows = listed.json()
    assert len(rows) == 1
    assert rows[0]["id"] == run_id
    assert rows[0]["case_id"] == "TRB-JS-001"
    assert rows[0]["status"] == "complete"
    assert rows[0]["test_mode"] is True
    assert rows[0]["version"] == 1


def test_invalid_charge_sheet_returns_problems_and_creates_no_run(
    client: TestClient,
) -> None:
    charge_sheet = copy.deepcopy(load_case())
    charge_sheet["allowed_verdicts"] = ["JUSTIFIED"]

    response = client.post(
        "/api/runs",
        json={"charge_sheet": charge_sheet, "version": 1},
    )

    assert response.status_code == 422
    problems = response.json()["problems"]
    assert isinstance(problems, list)
    assert any("allowed_verdicts" in problem for problem in problems)
    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_second_post_while_running_returns_409(client: TestClient) -> None:
    db.create_run(load_case(), test_mode=True, database_url=TEST_DATABASE_URL)

    response = client.post(
        "/api/runs",
        json={"use_default": True, "version": 1},
    )

    assert response.status_code == 409
    assert "detail" in response.json()
    assert len(db.list_runs(database_url=TEST_DATABASE_URL)) == 1


def test_unknown_run_returns_404(client: TestClient) -> None:
    detail = client.get("/api/runs/999999")
    protocol = client.get("/api/runs/999999/protocol")
    assert detail.status_code == 404
    assert protocol.status_code == 404


def test_display_status_after_injected_advocate_failure() -> None:
    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        if agent_id == "tyrion":
            return failed_result(role, agent_id)
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    with TestClient(
        create_app(TEST_DATABASE_URL, call=fake_call)
    ) as local_client:
        response = local_client.post(
            "/api/runs",
            json={"use_default": True, "version": 1},
        )
        assert response.status_code == 202
        run_id = response.json()["run_id"]

        body = local_client.get(f"/api/runs/{run_id}").json()

    assert body["status"] == "failed"
    agents = {agent["agent_id"]: agent for agent in body["agents"]}
    assert agents["jon"]["status"] == "done"
    assert agents["tyrion"]["status"] == "failed"
    assert agents["tyrion"]["output"] is None
    assert agents["tyrion"]["failure_reason"] == "rate limit reached"
    assert agents["tyrion"]["rate_limited"] is True
    for judge_id in EXPECTED_AGENTS[4:]:
        assert agents[judge_id]["status"] == "not_run"
        assert agents[judge_id]["output"] is None


def test_startup_marks_leftover_running_run_failed() -> None:
    leftover_id = db.create_run(
        load_case(),
        test_mode=True,
        database_url=TEST_DATABASE_URL,
    )
    finished_id = db.create_run(
        load_case(),
        test_mode=True,
        database_url=TEST_DATABASE_URL,
    )
    db.set_run_status(
        finished_id,
        "complete",
        database_url=TEST_DATABASE_URL,
    )

    with TestClient(create_app(TEST_DATABASE_URL)) as local_client:
        assert local_client.get("/health").status_code == 200

    leftover = db.get_run(leftover_id, database_url=TEST_DATABASE_URL)
    assert leftover["status"] == "failed"
    assert leftover["error_summary"] == "interrupted by a server restart"

    finished = db.get_run(finished_id, database_url=TEST_DATABASE_URL)
    assert finished["status"] == "complete"
    assert finished["error_summary"] is None


def test_responses_never_contain_secrets(client: TestClient) -> None:
    responses = [
        client.get("/health"),
        client.get("/api/case/default"),
        client.get("/api/versions"),
        client.get("/api/runs"),
        client.get("/api/runs/999999"),
    ]

    created = client.post(
        "/api/runs",
        json={"use_default": True, "version": 1},
    )
    responses.append(created)
    run_id = created.json()["run_id"]
    responses.append(client.get(f"/api/runs/{run_id}"))
    responses.append(client.get(f"/api/runs/{run_id}/protocol"))
    responses.append(client.get("/api/runs"))

    for response in responses:
        assert TEST_DATABASE_URL not in response.text
        assert API_KEY not in response.text


def test_post_run_requires_valid_version(client: TestClient) -> None:
    payloads = [
        {"use_default": True},
        {"use_default": True, "version": 3},
        {"use_default": True, "version": 0},
        {"use_default": True, "version": "1"},
        {"use_default": True, "version": True},
        {"use_default": True, "version": None},
    ]

    for payload in payloads:
        response = client.post("/api/runs", json=payload)
        assert response.status_code == 422, payload
        assert "version" in response.json()["detail"]

    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_post_version2_unavailable_returns_409_with_reason(
    client: TestClient,
) -> None:
    response = client.post(
        "/api/runs",
        json={"use_default": True, "version": 2},
    )

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert "V2_MODEL_JON" in detail
    assert "not set" in detail
    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_post_version2_available_records_version(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch)

    response = client.post(
        "/api/runs",
        json={"use_default": True, "version": 2},
    )

    assert response.status_code == 202
    run_id = response.json()["run_id"]

    detail = client.get(f"/api/runs/{run_id}").json()
    assert detail["version"] == 2
    assert detail["status"] == "complete"

    listed = client.get("/api/runs").json()
    assert [row["version"] for row in listed] == [2]

    protocol = client.get(f"/api/runs/{run_id}/protocol").json()
    assert protocol["version"] == 2


def test_versions_reports_unavailable_version2(client: TestClient) -> None:
    body = client.get("/api/versions").json()

    version1 = body["1"]
    assert version1["available"] is True
    assert version1["reason"] is None
    assert version1["models"] == {
        agent_id: "test-primary-model" for agent_id in EXPECTED_AGENTS
    }
    assert version1["fallback_model"] == "test-fallback-model"

    version2 = body["2"]
    assert version2["available"] is False
    assert "V2_MODEL_JON" in version2["reason"]
    assert "not set" in version2["reason"]
    assert set(version2["models"]) == set(EXPECTED_AGENTS)
    assert all(model is None for model in version2["models"].values())
    assert version2["fallback_model"] is None


def test_versions_reports_available_version2_with_models(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch)

    body = client.get("/api/versions").json()

    version2 = body["2"]
    assert version2["available"] is True
    assert version2["reason"] is None
    assert version2["models"] == V2_MODELS
    assert len(set(version2["models"].values())) == 7
    assert version2["fallback_model"] is None

    assert body["1"]["available"] is True
    assert body["1"]["models"] == {
        agent_id: "test-primary-model" for agent_id in EXPECTED_AGENTS
    }
