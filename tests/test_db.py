import sys
from pathlib import Path
from typing import Any

import psycopg
import pytest
from psycopg.types.json import Jsonb

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import db  # noqa: E402
from app.config import load_database_urls  # noqa: E402
from app.llm import AgentResult, CallRecord  # noqa: E402

_URLS = load_database_urls()
TEST_DATABASE_URL = _URLS.test_database_url

if TEST_DATABASE_URL is None:
    pytest.skip(
        "TEST_DATABASE_URL is not set; skipping database tests",
        allow_module_level=True,
    )

if _URLS.database_url is not None and TEST_DATABASE_URL == _URLS.database_url:
    raise RuntimeError(
        "TEST_DATABASE_URL equals DATABASE_URL; refusing to run tests against "
        "the application database"
    )

CHARGE_SHEET: dict[str, Any] = {
    "case_id": "TRB-TEST-001",
    "title": "A test case",
    "question": "Was the act justified?",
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


def make_call(
    agent_id: str = "jon",
    *,
    attempt: int = 1,
    model: str = "model-a",
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
    cost_usd: float = 0.0,
    latency_ms: int = 100,
    outcome: str = "ok",
    error_message: str | None = None,
    raw_text: str | None = '{"ok": true}',
) -> CallRecord:
    return CallRecord(
        agent_id=agent_id,
        attempt=attempt,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        outcome=outcome,
        error_message=error_message,
        raw_text=raw_text,
    )


def make_result(
    agent_id: str,
    *,
    role: str = "advocate",
    status: str = "ok",
    output: dict[str, Any] | None = None,
    model_used: str | None = "model-a",
    fallback_used: bool = False,
    failure_reason: str | None = None,
    calls: list[CallRecord] | None = None,
) -> AgentResult:
    if output is None and status == "ok":
        output = {"agent_id": agent_id}
    return AgentResult(
        role=role,
        agent_id=agent_id,
        status=status,
        output=output,
        model_used=model_used,
        fallback_used=fallback_used,
        failure_reason=failure_reason,
        calls=calls if calls is not None else [make_call(agent_id)],
        test_mode=False,
    )


def test_init_db_can_run_twice() -> None:
    db.init_db(TEST_DATABASE_URL)
    db.init_db(TEST_DATABASE_URL)


def test_full_run_round_trips_in_order_with_budget() -> None:
    run_id = db.create_run(
        CHARGE_SHEET,
        test_mode=True,
        database_url=TEST_DATABASE_URL,
    )

    agents = [
        ("advocate", "jon", "defence"),
        ("advocate", "tyrion", "defence"),
        ("advocate", "daenerys", "prosecution"),
        ("advocate", "grey-worm", "prosecution"),
        ("judge", "judge_a_duty", None),
        ("judge", "judge_b_harm", None),
        ("judge", "judge_c_power", None),
    ]

    expected_calls = 0
    expected_tokens = 0
    expected_cost = 0.0
    expected_time = 0

    for position, (role, agent_id, side) in enumerate(agents, start=1):
        if agent_id == "jon":
            calls = [
                make_call(
                    agent_id,
                    attempt=1,
                    model="primary-model",
                    prompt_tokens=100,
                    completion_tokens=10,
                    cost_usd=0.001,
                    latency_ms=200,
                    outcome="invalid_format",
                    error_message="not valid json",
                    raw_text="not json",
                ),
                make_call(
                    agent_id,
                    attempt=2,
                    model="fallback-model",
                    prompt_tokens=200,
                    completion_tokens=20,
                    cost_usd=0.002,
                    latency_ms=300,
                    outcome="ok",
                    raw_text='{"from": "fallback"}',
                ),
            ]
            result = make_result(
                agent_id,
                role=role,
                output={"agent_id": agent_id, "position": position},
                model_used="fallback-model",
                fallback_used=True,
                calls=calls,
            )
        else:
            calls = [
                make_call(
                    agent_id,
                    prompt_tokens=10 * position,
                    completion_tokens=5 * position,
                    cost_usd=0.001 * position,
                    latency_ms=100 * position,
                    raw_text=f'{{"agent": "{agent_id}"}}',
                )
            ]
            result = make_result(
                agent_id,
                role=role,
                output={"agent_id": agent_id, "position": position},
                calls=calls,
            )

        db.save_agent_result(
            run_id,
            role,
            agent_id,
            side,
            position,
            result,
            database_url=TEST_DATABASE_URL,
        )

        expected_calls += len(calls)
        expected_tokens += sum(
            call.prompt_tokens + call.completion_tokens for call in calls
        )
        expected_cost += sum(call.cost_usd for call in calls)
        expected_time += sum(call.latency_ms for call in calls)

    db.set_run_status(run_id, "complete", database_url=TEST_DATABASE_URL)

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)

    assert run["id"] == run_id
    assert run["case_id"] == "TRB-TEST-001"
    assert run["charge_sheet"] == CHARGE_SHEET
    assert run["status"] == "complete"
    assert run["test_mode"] is True
    assert run["version"] == 1
    assert run["error_summary"] is None
    assert run["created_at"] is not None
    assert run["updated_at"] is not None

    outputs = run["agent_outputs"]
    assert len(outputs) == 7
    assert [row["agent_id"] for row in outputs] == [
        agent_id for _, agent_id, _ in agents
    ]
    assert [row["position"] for row in outputs] == list(range(1, 8))
    assert [row["role"] for row in outputs] == [role for role, _, _ in agents]
    assert [row["side"] for row in outputs] == [side for _, _, side in agents]
    assert all(row["status"] == "ok" for row in outputs)
    assert [row["output"]["position"] for row in outputs] == list(range(1, 8))
    assert outputs[0]["fallback_used"] is True
    assert outputs[0]["model_used"] == "fallback-model"
    assert outputs[0]["raw_text"] == '{"from": "fallback"}'
    assert all(row["fallback_used"] is False for row in outputs[1:])

    calls = run["llm_calls"]
    assert len(calls) == expected_calls
    jon_first_attempt = calls[0]
    assert jon_first_attempt["agent_id"] == "jon"
    assert jon_first_attempt["attempt"] == 1
    assert jon_first_attempt["outcome"] == "invalid_format"
    assert jon_first_attempt["error_message"] == "not valid json"
    assert jon_first_attempt["raw_text"] == "not json"

    budget = run["budget"]
    assert budget["call_count"] == expected_calls
    assert budget["total_tokens"] == expected_tokens
    assert budget["total_cost_usd"] == pytest.approx(expected_cost)
    assert budget["total_time_ms"] == expected_time


def test_failed_agent_is_stored_with_reason_and_no_output() -> None:
    run_id = db.create_run(
        CHARGE_SHEET,
        test_mode=False,
        database_url=TEST_DATABASE_URL,
    )
    calls = [
        make_call(
            "jon",
            attempt=1,
            model="primary-model",
            prompt_tokens=50,
            completion_tokens=0,
            latency_ms=150,
            outcome="rate_limited",
            error_message="rate limit reached",
            raw_text=None,
        ),
        make_call(
            "jon",
            attempt=2,
            model="fallback-model",
            prompt_tokens=50,
            completion_tokens=0,
            latency_ms=250,
            outcome="invalid_format",
            error_message="missing closing",
            raw_text="not json",
        ),
    ]
    result = make_result(
        "jon",
        status="failed",
        output=None,
        model_used=None,
        fallback_used=True,
        failure_reason="output did not match the required format: missing closing",
        calls=calls,
    )

    db.save_agent_result(
        run_id,
        "advocate",
        "jon",
        "defence",
        1,
        result,
        database_url=TEST_DATABASE_URL,
    )

    db.set_run_status(
        run_id,
        "failed",
        "advocate jon failed",
        database_url=TEST_DATABASE_URL,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["status"] == "failed"
    assert run["error_summary"] == "advocate jon failed"

    output = run["agent_outputs"][0]
    assert output["status"] == "failed"
    assert output["output"] is None
    assert output["model_used"] is None
    assert output["fallback_used"] is True
    assert output["raw_text"] == "not json"
    assert (
        output["failure_reason"]
        == "output did not match the required format: missing closing"
    )

    assert len(run["llm_calls"]) == 2
    assert run["llm_calls"][0]["outcome"] == "rate_limited"
    assert run["llm_calls"][0]["raw_text"] is None
    assert run["llm_calls"][1]["outcome"] == "invalid_format"
    assert run["llm_calls"][1]["raw_text"] == "not json"
    assert run["budget"]["call_count"] == 2
    assert run["budget"]["total_tokens"] == 100
    assert run["budget"]["total_cost_usd"] == 0.0
    assert run["budget"]["total_time_ms"] == 400


def test_failed_agent_with_output_is_rejected() -> None:
    run_id = db.create_run(
        CHARGE_SHEET,
        test_mode=False,
        database_url=TEST_DATABASE_URL,
    )
    result = make_result(
        "jon",
        status="failed",
        output={"position": "should not be stored"},
        model_used=None,
        failure_reason="rate limit reached",
    )

    with pytest.raises(ValueError, match="failed agent"):
        db.save_agent_result(
            run_id,
            "advocate",
            "jon",
            "defence",
            1,
            result,
            database_url=TEST_DATABASE_URL,
        )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["agent_outputs"] == []
    assert run["llm_calls"] == []


def test_list_runs_newest_first_and_shows_test_mode() -> None:
    first_id = db.create_run(
        {"case_id": "CASE-FIRST"},
        test_mode=False,
        database_url=TEST_DATABASE_URL,
    )
    second_id = db.create_run(
        {"case_id": "CASE-SECOND"},
        test_mode=True,
        database_url=TEST_DATABASE_URL,
    )
    db.set_run_status(
        first_id,
        "failed",
        "an advocate failed",
        database_url=TEST_DATABASE_URL,
    )
    db.set_run_status(
        second_id,
        "complete",
        database_url=TEST_DATABASE_URL,
    )

    runs = db.list_runs(database_url=TEST_DATABASE_URL)

    assert [row["id"] for row in runs] == [second_id, first_id]
    assert [row["case_id"] for row in runs] == ["CASE-SECOND", "CASE-FIRST"]
    assert [row["status"] for row in runs] == ["complete", "failed"]
    assert [row["test_mode"] for row in runs] == [True, False]
    assert [row["version"] for row in runs] == [1, 1]
    assert all(row["created_at"] is not None for row in runs)


def test_version_two_run_round_trips() -> None:
    run_id = db.create_run(
        CHARGE_SHEET,
        test_mode=False,
        version=2,
        database_url=TEST_DATABASE_URL,
    )

    run = db.get_run(run_id, database_url=TEST_DATABASE_URL)
    assert run["version"] == 2

    runs = db.list_runs(database_url=TEST_DATABASE_URL)
    assert [row["version"] for row in runs] == [2]


def test_invalid_version_is_rejected() -> None:
    with pytest.raises(ValueError, match="version"):
        db.create_run(
            CHARGE_SHEET,
            test_mode=False,
            version=3,
            database_url=TEST_DATABASE_URL,
        )

    assert db.list_runs(database_url=TEST_DATABASE_URL) == []


def test_existing_rows_without_version_become_version_one() -> None:
    legacy_sheet = {"case_id": "CASE-LEGACY"}
    with psycopg.connect(TEST_DATABASE_URL, prepare_threshold=None) as conn:
        conn.execute("ALTER TABLE runs DROP COLUMN IF EXISTS version")
        row = conn.execute(
            """
            INSERT INTO runs (case_id, charge_sheet, status, test_mode)
            VALUES (%s, %s, 'complete', FALSE)
            RETURNING id
            """,
            ("CASE-LEGACY", Jsonb(legacy_sheet)),
        ).fetchone()
    assert row is not None
    legacy_id = int(row[0])

    db.init_db(TEST_DATABASE_URL)
    db.init_db(TEST_DATABASE_URL)

    run = db.get_run(legacy_id, database_url=TEST_DATABASE_URL)
    assert run["version"] == 1
    assert run["case_id"] == "CASE-LEGACY"
    assert run["charge_sheet"] == legacy_sheet
    assert run["status"] == "complete"

    runs = db.list_runs(database_url=TEST_DATABASE_URL)
    assert [legacy["version"] for legacy in runs] == [1]
