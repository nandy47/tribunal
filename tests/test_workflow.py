import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db, llm, workflow  # noqa: E402
from app.config import V2_AGENT_ENV, load_database_urls  # noqa: E402

_URLS = load_database_urls()
TEST_DATABASE_URL = _URLS.test_database_url

if TEST_DATABASE_URL is None:
    pytest.skip(
        "TEST_DATABASE_URL is not set; skipping workflow tests",
        allow_module_level=True,
    )

if _URLS.database_url is not None and TEST_DATABASE_URL == _URLS.database_url:
    raise RuntimeError(
        "TEST_DATABASE_URL equals DATABASE_URL; refusing to run tests against "
        "the application database"
    )

CASE_PATH = ROOT / "cases" / "trb-js-001.json"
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
def test_mode_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_MODE", "true")
    monkeypatch.setenv("TRIBUNAL_MODEL", "test-primary-model")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "test-fallback-model")
    for env_name in V2_AGENT_ENV.values():
        monkeypatch.setenv(env_name, "")


def set_v2_models(
    monkeypatch: pytest.MonkeyPatch,
    **overrides: str,
) -> None:
    for agent_id, env_name in V2_AGENT_ENV.items():
        monkeypatch.setenv(env_name, overrides.get(agent_id, V2_MODELS[agent_id]))


def load_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def failed_result(
    role: str,
    agent_id: str,
    reason: str = "rate limit reached",
    outcome: str = "rate_limited",
    model: str = "test-primary-model",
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
                model=model,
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


def ok_result(
    role: str,
    agent_id: str,
    model: str,
) -> llm.AgentResult:
    return llm.AgentResult(
        role=role,
        agent_id=agent_id,
        status="ok",
        output={"ok": True},
        model_used=model,
        fallback_used=False,
        failure_reason=None,
        calls=[
            llm.CallRecord(
                agent_id=agent_id,
                attempt=1,
                model=model,
                prompt_tokens=0,
                completion_tokens=0,
                cost_usd=0.0,
                latency_ms=0,
                outcome="ok",
                error_message=None,
                raw_text='{"ok": true}',
            )
        ],
        test_mode=False,
    )


def test_test_mode_end_to_end() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)

    workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "complete"
    assert run["test_mode"] is True
    assert run["version"] == 1
    assert run["error_summary"] is None

    outputs = run["agent_outputs"]
    assert [row["agent_id"] for row in outputs] == EXPECTED_AGENTS
    assert [row["position"] for row in outputs] == list(range(1, 8))
    assert [row["status"] for row in outputs] == ["ok"] * 7
    assert [row["role"] for row in outputs] == ["advocate"] * 4 + ["judge"] * 3

    verdicts = [
        row["output"]["verdict"] for row in outputs if row["role"] == "judge"
    ]
    assert Counter(verdicts) == {
        "JUSTIFIED": 2,
        "NOT JUSTIFIED": 1,
    }

    for row in outputs:
        assert "TEST DATA:" in json.dumps(row["output"])


def test_invalid_charge_sheet_creates_no_run() -> None:
    charge_sheet = load_case()
    charge_sheet["allowed_verdicts"] = ["JUSTIFIED"]
    charge_sheet["advocates"][1]["id"] = charge_sheet["advocates"][0]["id"]

    with pytest.raises(workflow.ChargeSheetError) as excinfo:
        workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)

    message = str(excinfo.value)
    assert "allowed_verdicts must contain exactly 2 verdicts" in message
    assert "must be unique" in message
    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_advocate_failure_stops_before_judges() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)
    calls: list[tuple[str, str]] = []

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        calls.append((role, agent_id))
        if agent_id == "tyrion":
            return failed_result(role, agent_id, "rate limit reached")
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "failed"
    assert run["error_summary"] is not None
    assert "Tyrion" in run["error_summary"]
    assert "tyrion" in run["error_summary"]
    assert "rate limit reached" in run["error_summary"]

    assert [agent_id for role, agent_id in calls] == ["jon", "tyrion"]
    assert all(role != "judge" for role, _ in calls)
    assert [row["agent_id"] for row in run["agent_outputs"]] == ["jon", "tyrion"]
    assert run["agent_outputs"][1]["status"] == "failed"
    assert run["agent_outputs"][1]["output"] is None


def test_judge_failure_keeps_other_judges() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        if agent_id == "judge_b_harm":
            return failed_result(
                role,
                agent_id,
                "output did not match the required format",
                outcome="invalid_format",
            )
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "failed"
    assert "judge_b_harm" in run["error_summary"]
    assert "output did not match the required format" in run["error_summary"]

    outputs = {row["agent_id"]: row for row in run["agent_outputs"]}
    assert [row["agent_id"] for row in run["agent_outputs"]] == EXPECTED_AGENTS
    assert outputs["judge_a_duty"]["status"] == "ok"
    assert outputs["judge_a_duty"]["output"] is not None
    assert outputs["judge_b_harm"]["status"] == "failed"
    assert outputs["judge_b_harm"]["output"] is None
    assert outputs["judge_c_power"]["status"] == "ok"
    assert outputs["judge_c_power"]["output"] is not None


def test_judge_messages_are_isolated() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)
    judge_messages: dict[str, str] = {}

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        if role == "judge":
            judge_messages[agent_id] = "\n\n".join(
                message["content"] for message in messages
            )
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    outputs = {row["agent_id"]: row for row in run["agent_outputs"]}

    advocates = EXPECTED_AGENTS[:4]
    judges = EXPECTED_AGENTS[4:]
    assert set(judge_messages) == set(judges)

    advocate_positions = [
        outputs[advocate_id]["output"]["position"] for advocate_id in advocates
    ]
    judge_markers = {
        judge_id: [
            outputs[judge_id]["output"]["main_principle"],
            outputs[judge_id]["output"]["doubt"],
        ]
        for judge_id in judges
    }

    for judge_id in judges:
        text = judge_messages[judge_id]
        for position in advocate_positions:
            assert position in text
        for other_id in judges:
            if other_id == judge_id:
                continue
            for marker in judge_markers[other_id]:
                assert marker not in text


def test_unexpected_exception_marks_run_failed() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)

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
            raise RuntimeError("something broke")
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    with pytest.raises(RuntimeError, match="something broke"):
        workflow.execute_run(
            run_id,
            database_url=TEST_DATABASE_URL,
            call=fake_call,
        )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "failed"
    assert run["status"] != "running"
    assert run["error_summary"] is not None


def test_execute_run_twice_raises_and_leaves_results_unchanged() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, version=1, database_url=TEST_DATABASE_URL)
    workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    before = db.get_run(run_id, database_url=TEST_DATABASE_URL)

    with pytest.raises(workflow.WorkflowError):
        workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    after = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert after["status"] == before["status"] == "complete"
    assert after["error_summary"] == before["error_summary"]
    assert after["agent_outputs"] == before["agent_outputs"]
    assert after["llm_calls"] == before["llm_calls"]


def test_version1_passes_tribunal_model_and_fallback_to_every_agent() -> None:
    run_id = workflow.start_run(
        load_case(),
        version=1,
        database_url=TEST_DATABASE_URL,
    )
    seen: dict[str, tuple[str, str | None]] = {}

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        seen[agent_id] = (model, fallback_model)
        return llm.call_agent(
            role,
            agent_id,
            messages,
            parse,
            model=model,
            fallback_model=fallback_model,
        )

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    assert list(seen) == EXPECTED_AGENTS
    assert all(
        value == ("test-primary-model", "test-fallback-model")
        for value in seen.values()
    )


def test_version1_still_runs_when_version2_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch, tyrion=V2_MODELS["jon"])
    run_id = workflow.start_run(
        load_case(),
        version=1,
        database_url=TEST_DATABASE_URL,
    )

    workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["version"] == 1
    assert run["status"] == "complete"


def test_version2_uses_seven_distinct_models_recorded_per_agent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch)
    run_id = workflow.start_run(
        load_case(),
        version=2,
        database_url=TEST_DATABASE_URL,
    )
    seen: dict[str, tuple[str, str | None]] = {}

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        seen[agent_id] = (model, fallback_model)
        return ok_result(role, agent_id, model)

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "complete"
    assert run["version"] == 2

    models_by_agent = {
        row["agent_id"]: row["model_used"] for row in run["agent_outputs"]
    }
    assert models_by_agent == V2_MODELS
    assert len(set(models_by_agent.values())) == 7
    assert all(row["fallback_used"] is False for row in run["agent_outputs"])
    assert len(run["llm_calls"]) == 7
    assert all(call["attempt"] == 1 for call in run["llm_calls"])

    assert list(seen) == EXPECTED_AGENTS
    assert {model for model, _ in seen.values()} == set(V2_MODELS.values())
    assert all(fallback_model is None for _, fallback_model in seen.values())


def test_version2_failure_uses_no_fallback_and_stops_judges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch)
    run_id = workflow.start_run(
        load_case(),
        version=2,
        database_url=TEST_DATABASE_URL,
    )
    calls: list[tuple[str, str, str, str | None]] = []

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
        *,
        model: str,
        fallback_model: str | None = None,
    ) -> llm.AgentResult:
        calls.append((role, agent_id, model, fallback_model))
        if agent_id == "tyrion":
            return failed_result(
                role,
                agent_id,
                f"model {model} failed: rate limit reached",
                model=model,
            )
        return ok_result(role, agent_id, model)

    workflow.execute_run(
        run_id,
        database_url=TEST_DATABASE_URL,
        call=fake_call,
    )

    assert all(fallback_model is None for _, _, _, fallback_model in calls)
    assert [(role, agent_id) for role, agent_id, _, _ in calls] == [
        ("advocate", "jon"),
        ("advocate", "tyrion"),
    ]
    assert all(role != "judge" for role, _, _, _ in calls)

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "failed"
    summary = run["error_summary"] or ""
    assert "tyrion" in summary
    assert V2_MODELS["tyrion"] in summary
    assert "rate limit reached" in summary
    assert [row["agent_id"] for row in run["agent_outputs"]] == ["jon", "tyrion"]
    assert all(row["fallback_used"] is False for row in run["agent_outputs"])
    assert len(run["llm_calls"]) == 2


def test_start_run_refuses_unavailable_version2_and_creates_no_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_v2_models(monkeypatch, **{"grey-worm": ""})

    with pytest.raises(workflow.VersionUnavailableError) as excinfo:
        workflow.start_run(
            load_case(),
            version=2,
            database_url=TEST_DATABASE_URL,
        )

    reason = str(excinfo.value)
    assert "V2_MODEL_GREY_WORM" in reason
    assert "not set" in reason
    assert db.list_runs(database_url=TEST_DATABASE_URL) == []
