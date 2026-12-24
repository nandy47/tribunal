"""FastAPI application for the Tribunal.

Run with a single Uvicorn worker (no --workers): startup marks any run still
marked running as failed, so a second worker would kill a live run.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTasks
from starlette.requests import Request

from app import db, formats, llm, prompts, workflow
from app.config import load_config

ROOT = Path(__file__).resolve().parents[1]
CASE_PATH = ROOT / "cases" / "trb-js-001.json"
STATIC_DIR = ROOT / "static"

_SIDE_ORDER = {"defence": 0, "prosecution": 1}
_JUDGE_NAMES = {
    "judge_a_duty": "Judge A — Duty and Right",
    "judge_b_harm": "Judge B — Harm and Liberty",
    "judge_c_power": "Judge C — Power and Responsibility",
}
_INTERRUPTED_SUMMARY = "interrupted by a server restart"
_RUNNING_CONFLICT = (
    "another run is already in progress; wait for it to finish before "
    "starting a new one"
)
_UNEXPECTED_ERROR = "an unexpected server error occurred"


def load_default_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def mark_interrupted_runs(database_url: str | None) -> None:
    for row in db.list_runs(database_url=database_url):
        if row["status"] == "running":
            db.set_run_status(
                row["id"],
                "failed",
                _INTERRUPTED_SUMMARY,
                database_url=database_url,
            )


def _protocol_agent_specs(charge_sheet: dict[str, Any]) -> list[dict[str, Any]]:
    profiles = list(charge_sheet.get("advocates") or [])
    ordered = sorted(
        profiles,
        key=lambda profile: _SIDE_ORDER.get(profile.get("side"), 99),
    )
    specs: list[dict[str, Any]] = [
        {
            "agent_id": profile["id"],
            "name": profile.get("name"),
            "role": "advocate",
            "side": profile.get("side"),
        }
        for profile in ordered
    ]
    for judge_id in prompts.JUDGE_IDS:
        specs.append(
            {
                "agent_id": judge_id,
                "name": _JUDGE_NAMES.get(judge_id, judge_id),
                "role": "judge",
                "side": None,
            }
        )
    return specs


def _rate_limited(call_outcomes: list[str]) -> bool:
    return bool(call_outcomes) and all(
        outcome == "rate_limited" for outcome in call_outcomes
    )


def _agent_view(
    spec: dict[str, Any],
    saved: dict[str, Any] | None,
    call_outcomes: list[str],
    *,
    running: bool,
    first_unsaved: bool,
) -> tuple[dict[str, Any], bool]:
    if saved is not None:
        display_status = "done" if saved["status"] == "ok" else "failed"
        output = saved["output"] if display_status == "done" else None
        model_used = saved["model_used"]
        fallback_used = bool(saved["fallback_used"])
        failure_reason = (
            saved["failure_reason"] if display_status == "failed" else None
        )
        next_first_unsaved = first_unsaved
    elif running:
        display_status = "running" if first_unsaved else "waiting"
        output = None
        model_used = None
        fallback_used = False
        failure_reason = None
        next_first_unsaved = False
    else:
        display_status = "not_run"
        output = None
        model_used = None
        fallback_used = False
        failure_reason = None
        next_first_unsaved = first_unsaved

    return (
        {
            "agent_id": spec["agent_id"],
            "name": spec["name"],
            "role": spec["role"],
            "side": spec["side"],
            "status": display_status,
            "output": output,
            "model_used": model_used,
            "fallback_used": fallback_used,
            "failure_reason": failure_reason,
            "rate_limited": _rate_limited(call_outcomes),
        },
        next_first_unsaved,
    )


def build_run_view(run: dict[str, Any]) -> dict[str, Any]:
    saved_by_agent = {
        row["agent_id"]: row for row in run.get("agent_outputs") or []
    }
    calls_by_agent: dict[str, list[str]] = {}
    for call in run.get("llm_calls") or []:
        calls_by_agent.setdefault(call["agent_id"], []).append(call["outcome"])

    running = run["status"] == "running"
    first_unsaved = True
    agents: list[dict[str, Any]] = []
    for spec in _protocol_agent_specs(run["charge_sheet"]):
        agent, first_unsaved = _agent_view(
            spec,
            saved_by_agent.get(spec["agent_id"]),
            calls_by_agent.get(spec["agent_id"], []),
            running=running,
            first_unsaved=first_unsaved,
        )
        agents.append(agent)

    return {
        "id": run["id"],
        "case_id": run["case_id"],
        "version": run.get("version", 1),
        "status": run["status"],
        "test_mode": run["test_mode"],
        "error_summary": run["error_summary"],
        "budget": run["budget"],
        "agents": agents,
    }


def build_versions_view() -> dict[str, Any]:
    config = load_config()
    return {
        "1": {
            "available": True,
            "reason": None,
            "models": config.agent_models(1),
            "fallback_model": config.fallback_model(1),
        },
        "2": {
            "available": config.version2_available,
            "reason": config.version2_reason,
            "models": config.agent_models(2),
            "fallback_model": config.fallback_model(2),
        },
    }


def _payload_version(payload: dict[str, Any]) -> int | None:
    version = payload.get("version")
    if isinstance(version, bool) or not isinstance(version, int):
        return None
    if version not in (1, 2):
        return None
    return version


def _load_run(run_id: int, database_url: str | None) -> dict[str, Any]:
    try:
        return db.get_run(run_id, database_url=database_url)
    except db.DatabaseError as exc:
        if "not found" in str(exc):
            raise HTTPException(status_code=404, detail="run not found") from exc
        raise


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    database_url = getattr(app.state, "database_url", None)
    db.init_db(database_url)
    mark_interrupted_runs(database_url)
    yield


def create_app(
    database_url: str | None = None,
    call: workflow.AgentCall | None = None,
) -> FastAPI:
    app = FastAPI(title="The Tribunal", lifespan=_lifespan)
    app.state.database_url = database_url
    agent_call: workflow.AgentCall = call if call is not None else llm.call_agent

    @app.exception_handler(Exception)
    async def _unexpected_error_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": _UNEXPECTED_ERROR})

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/case/default")
    def default_case() -> dict[str, Any]:
        return load_default_case()

    @app.get("/api/versions")
    def versions() -> dict[str, Any]:
        return build_versions_view()

    @app.post("/api/runs", status_code=202)
    def create_run(
        background_tasks: BackgroundTasks,
        payload: dict[str, Any] = Body(...),
    ) -> JSONResponse:
        version = _payload_version(payload)
        if version is None:
            return JSONResponse(
                status_code=422,
                content={"detail": "version is required and must be 1 or 2"},
            )

        if payload.get("use_default") is True:
            charge_sheet = load_default_case()
        else:
            charge_sheet = payload.get("charge_sheet")

        problems = formats.validate_charge_sheet(charge_sheet)
        if problems:
            return JSONResponse(status_code=422, content={"problems": problems})

        if any(
            row["status"] == "running"
            for row in db.list_runs(database_url=database_url)
        ):
            return JSONResponse(
                status_code=409,
                content={"detail": _RUNNING_CONFLICT},
            )

        try:
            run_id = workflow.start_run(
                charge_sheet,
                version=version,
                database_url=database_url,
            )
        except workflow.ChargeSheetError as exc:
            return JSONResponse(
                status_code=422,
                content={"problems": [str(exc)]},
            )
        except workflow.VersionUnavailableError as exc:
            return JSONResponse(
                status_code=409,
                content={"detail": str(exc)},
            )

        background_tasks.add_task(
            workflow.execute_run,
            run_id,
            database_url=database_url,
            call=agent_call,
        )
        return JSONResponse(status_code=202, content={"run_id": run_id})

    @app.get("/api/runs")
    def list_runs() -> list[dict[str, Any]]:
        return db.list_runs(database_url=database_url)

    @app.get("/api/runs/{run_id}")
    def get_run(run_id: int) -> dict[str, Any]:
        run = _load_run(run_id, database_url)
        return build_run_view(run)

    @app.get("/api/runs/{run_id}/protocol")
    def get_protocol(run_id: int) -> dict[str, Any]:
        return _load_run(run_id, database_url)

    if STATIC_DIR.is_dir():
        app.mount(
            "/",
            StaticFiles(directory=STATIC_DIR, html=True),
            name="static",
        )

    return app


app = create_app()
