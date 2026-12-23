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
from app.config import load_database_urls  # noqa: E402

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


def test_test_mode_end_to_end() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)

    workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "complete"
    assert run["test_mode"] is True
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
        workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)

    message = str(excinfo.value)
    assert "allowed_verdicts must contain exactly 2 verdicts" in message
    assert "must be unique" in message
    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_advocate_failure_stops_before_judges() -> None:
    charge_sheet = load_case()
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)
    calls: list[tuple[str, str]] = []

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
    ) -> llm.AgentResult:
        calls.append((role, agent_id))
        if agent_id == "tyrion":
            return failed_result(role, agent_id, "rate limit reached")
        return llm.call_agent(role, agent_id, messages, parse)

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
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
    ) -> llm.AgentResult:
        if agent_id == "judge_b_harm":
            return failed_result(
                role,
                agent_id,
                "output did not match the required format",
                outcome="invalid_format",
            )
        return llm.call_agent(role, agent_id, messages, parse)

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
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)
    judge_messages: dict[str, str] = {}

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
    ) -> llm.AgentResult:
        if role == "judge":
            judge_messages[agent_id] = "\n\n".join(
                message["content"] for message in messages
            )
        return llm.call_agent(role, agent_id, messages, parse)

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
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)

    def fake_call(
        role: str,
        agent_id: str,
        messages: list[dict[str, str]],
        parse: llm.ParseFunction,
    ) -> llm.AgentResult:
        if agent_id == "tyrion":
            raise RuntimeError("something broke")
        return llm.call_agent(role, agent_id, messages, parse)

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
    run_id = workflow.start_run(charge_sheet, database_url=TEST_DATABASE_URL)
    workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    before = db.get_run(run_id, database_url=TEST_DATABASE_URL)

    with pytest.raises(workflow.WorkflowError):
        workflow.execute_run(run_id, database_url=TEST_DATABASE_URL)

    after = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert after["status"] == before["status"] == "complete"
    assert after["error_summary"] == before["error_summary"]
    assert after["agent_outputs"] == before["agent_outputs"]
    assert after["llm_calls"] == before["llm_calls"]
