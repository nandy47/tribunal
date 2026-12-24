from __future__ import annotations

from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from app.config import load_config
from app.llm import AgentResult, CallRecord

_SCHEMA_PATH = Path(__file__).with_name("schema.sql")
_VALID_ROLES = {"advocate", "judge"}
_VALID_SIDES = {"defence", "prosecution"}
_VALID_RUN_STATUSES = {"running", "complete", "failed"}
_VALID_AGENT_STATUSES = {"ok", "failed"}


class DatabaseError(Exception):
    pass


def _resolve_url(database_url: str | None) -> str:
    if database_url is not None:
        stripped = database_url.strip()
        if not stripped:
            raise DatabaseError("database URL must not be blank")
        return stripped

    config = load_config()
    if config.database_url is None:
        raise DatabaseError("DATABASE_URL is not set")
    return config.database_url


def _connect(database_url: str) -> psycopg.Connection[dict[str, Any]]:
    return psycopg.connect(
        database_url,
        prepare_threshold=None,
        row_factory=dict_row,
    )


def _used_raw_text(result: AgentResult) -> str | None:
    if not result.calls:
        return None
    return result.calls[-1].raw_text


def init_db(database_url: str | None = None) -> None:
    url = _resolve_url(database_url)
    schema_sql = _SCHEMA_PATH.read_text(encoding="utf-8")
    with _connect(url) as conn:
        conn.execute(schema_sql)


def create_run(
    charge_sheet: dict[str, Any],
    test_mode: bool,
    version: int = 1,
    database_url: str | None = None,
) -> int:
    if isinstance(version, bool) or version not in (1, 2):
        raise ValueError("version must be 1 or 2")
    if not isinstance(charge_sheet, dict):
        raise ValueError("charge_sheet must be a JSON object")
    case_id = charge_sheet.get("case_id")
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError("charge_sheet must contain a non-empty case_id")

    url = _resolve_url(database_url)
    with _connect(url) as conn:
        row = conn.execute(
            """
            INSERT INTO runs (case_id, charge_sheet, status, test_mode, version)
            VALUES (%s, %s, 'running', %s, %s)
            RETURNING id
            """,
            (case_id, Jsonb(charge_sheet), test_mode, version),
        ).fetchone()
    if row is None:
        raise DatabaseError("could not create run")
    return int(row["id"])


def set_run_status(
    run_id: int,
    status: str,
    error_summary: str | None = None,
    database_url: str | None = None,
) -> None:
    if status not in _VALID_RUN_STATUSES:
        raise ValueError(
            f"unknown run status {status!r}; expected one of: "
            f"{', '.join(sorted(_VALID_RUN_STATUSES))}"
        )

    url = _resolve_url(database_url)
    with _connect(url) as conn:
        cursor = conn.execute(
            """
            UPDATE runs
            SET status = %s, error_summary = %s, updated_at = NOW()
            WHERE id = %s
            """,
            (status, error_summary, run_id),
        )
        if cursor.rowcount == 0:
            raise DatabaseError(f"run {run_id} not found")


def _validate_agent_result(
    role: str,
    agent_id: str,
    side: str | None,
    position: int,
    result: AgentResult,
) -> None:
    if role not in _VALID_ROLES:
        raise ValueError(
            f"unknown role {role!r}; expected one of: {', '.join(sorted(_VALID_ROLES))}"
        )
    if side is not None and side not in _VALID_SIDES:
        raise ValueError(
            f"unknown side {side!r}; expected one of: {', '.join(sorted(_VALID_SIDES))}"
        )
    if result.role != role:
        raise ValueError(
            f"result role {result.role!r} does not match role {role!r}"
        )
    if result.agent_id != agent_id:
        raise ValueError(
            f"result agent id {result.agent_id!r} does not match agent id {agent_id!r}"
        )
    if result.status not in _VALID_AGENT_STATUSES:
        raise ValueError(
            f"unknown agent status {result.status!r}; expected one of: "
            f"{', '.join(sorted(_VALID_AGENT_STATUSES))}"
        )
    if not isinstance(position, int) or isinstance(position, bool) or position < 0:
        raise ValueError("position must be a non-negative integer")
    if result.status == "ok" and result.output is None:
        raise ValueError("an ok agent result must have an output")
    if result.status == "failed" and result.output is not None:
        raise ValueError("cannot store an output for a failed agent")


def _insert_call(
    conn: psycopg.Connection[dict[str, Any]],
    run_id: int,
    agent_id: str,
    call: CallRecord,
) -> None:
    conn.execute(
        """
        INSERT INTO llm_calls (
            run_id, agent_id, attempt, model, prompt_tokens, completion_tokens,
            cost_usd, latency_ms, outcome, error_message, raw_text
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            run_id,
            agent_id,
            call.attempt,
            call.model,
            call.prompt_tokens,
            call.completion_tokens,
            call.cost_usd,
            call.latency_ms,
            call.outcome,
            call.error_message,
            call.raw_text,
        ),
    )


def save_agent_result(
    run_id: int,
    role: str,
    agent_id: str,
    side: str | None,
    position: int,
    result: AgentResult,
    database_url: str | None = None,
) -> None:
    _validate_agent_result(role, agent_id, side, position, result)
    if any(call.agent_id != agent_id for call in result.calls):
        raise ValueError(f"every call record must belong to agent {agent_id!r}")

    url = _resolve_url(database_url)
    output = Jsonb(result.output) if result.output is not None else None
    raw_text = _used_raw_text(result)

    with _connect(url) as conn:
        with conn.transaction():
            conn.execute(
                """
                INSERT INTO agent_outputs (
                    run_id, role, agent_id, side, "position", status, model_used,
                    fallback_used, output, raw_text, failure_reason
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    run_id,
                    role,
                    agent_id,
                    side,
                    position,
                    result.status,
                    result.model_used,
                    result.fallback_used,
                    output,
                    raw_text,
                    result.failure_reason,
                ),
            )
            for call in result.calls:
                _insert_call(conn, run_id, agent_id, call)


def get_run(run_id: int, database_url: str | None = None) -> dict[str, Any]:
    url = _resolve_url(database_url)
    with _connect(url) as conn:
        run = conn.execute(
            """
            SELECT id, case_id, charge_sheet, status, test_mode, version,
                   error_summary, created_at, updated_at
            FROM runs
            WHERE id = %s
            """,
            (run_id,),
        ).fetchone()
        if run is None:
            raise DatabaseError(f"run {run_id} not found")

        agent_outputs = conn.execute(
            """
            SELECT id, run_id, role, agent_id, side, "position", status,
                   model_used, fallback_used, output, raw_text, failure_reason
            FROM agent_outputs
            WHERE run_id = %s
            ORDER BY "position" ASC, id ASC
            """,
            (run_id,),
        ).fetchall()

        llm_calls = conn.execute(
            """
            SELECT id, run_id, agent_id, attempt, model, prompt_tokens,
                   completion_tokens, cost_usd, latency_ms, outcome,
                   error_message, raw_text, created_at
            FROM llm_calls
            WHERE run_id = %s
            ORDER BY id ASC
            """,
            (run_id,),
        ).fetchall()

        budget_row = conn.execute(
            """
            SELECT COUNT(*)::int AS call_count,
                   COALESCE(SUM(prompt_tokens + completion_tokens), 0)::int AS total_tokens,
                   COALESCE(SUM(cost_usd), 0)::double precision AS total_cost_usd,
                   COALESCE(SUM(latency_ms), 0)::int AS total_time_ms
            FROM llm_calls
            WHERE run_id = %s
            """,
            (run_id,),
        ).fetchone()

    budget = {
        "call_count": int(budget_row["call_count"]) if budget_row else 0,
        "total_tokens": int(budget_row["total_tokens"]) if budget_row else 0,
        "total_cost_usd": float(budget_row["total_cost_usd"]) if budget_row else 0.0,
        "total_time_ms": int(budget_row["total_time_ms"]) if budget_row else 0,
    }
    return {
        **run,
        "agent_outputs": agent_outputs,
        "llm_calls": llm_calls,
        "budget": budget,
    }


def list_runs(database_url: str | None = None) -> list[dict[str, Any]]:
    url = _resolve_url(database_url)
    with _connect(url) as conn:
        rows = conn.execute(
            """
            SELECT id, case_id, status, test_mode, version, created_at
            FROM runs
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()
    return list(rows)
