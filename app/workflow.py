from __future__ import annotations

import argparse
import json
from functools import partial
from pathlib import Path
from typing import Any, Callable, Sequence

from app import db, formats, llm, prompts
from app.config import ConfigError, load_config, load_database_urls

AgentCall = Callable[[str, str, list[dict[str, str]], llm.ParseFunction], llm.AgentResult]

_SIDE_ORDER = {"defence": 0, "prosecution": 1}


class ChargeSheetError(Exception):
    pass


class WorkflowError(Exception):
    pass


def start_run(charge_sheet: Any, *, database_url: str) -> int:
    problems = formats.validate_charge_sheet(charge_sheet)
    if problems:
        raise ChargeSheetError(
            "charge sheet is not valid: " + "; ".join(problems)
        )
    config = load_config()
    return db.create_run(
        charge_sheet,
        test_mode=config.test_mode,
        database_url=database_url,
    )


def _ordered_advocates(charge_sheet: dict[str, Any]) -> list[dict[str, Any]]:
    profiles = list(charge_sheet.get("advocates") or [])
    return sorted(
        profiles,
        key=lambda profile: _SIDE_ORDER.get(profile.get("side"), 99),
    )


def _advocate_label(profile: dict[str, Any]) -> str:
    return f"{profile.get('name')} ({profile.get('id')})"


def _failure_reason(result: llm.AgentResult) -> str:
    return result.failure_reason or "unknown failure"


def _precondition_failure(run: dict[str, Any]) -> str | None:
    status = run.get("status")
    output_count = len(run.get("agent_outputs") or [])
    if status == "running" and output_count == 0:
        return None
    return (
        f"run {run.get('id')} cannot be executed: status is {status!r} "
        f"and it has {output_count} agent outputs; only a running run with "
        "no agent outputs yet can be executed"
    )


def _run_advocates(
    run_id: int,
    charge_sheet: dict[str, Any],
    profiles: list[dict[str, Any]],
    *,
    database_url: str,
    call: AgentCall,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    outputs: dict[str, dict[str, Any]] = {}
    failures: list[str] = []

    for position, profile in enumerate(profiles, start=1):
        advocate_id = profile["id"]
        messages = prompts.build_advocate_messages(charge_sheet, advocate_id)
        result = call(
            "advocate",
            advocate_id,
            messages,
            formats.parse_advocate_output,
        )
        db.save_agent_result(
            run_id,
            "advocate",
            advocate_id,
            profile["side"],
            position,
            result,
            database_url=database_url,
        )
        if result.status == "ok":
            if result.output is None:
                raise WorkflowError(
                    f"advocate {advocate_id!r} succeeded without an output"
                )
            outputs[advocate_id] = result.output
        else:
            failures.append(
                f"advocate {_advocate_label(profile)} failed: {_failure_reason(result)}"
            )
            break

    return outputs, failures


def _run_judges(
    run_id: int,
    charge_sheet: dict[str, Any],
    advocate_outputs: dict[str, dict[str, Any]],
    *,
    database_url: str,
    call: AgentCall,
) -> list[str]:
    failures: list[str] = []
    parse_judge = partial(
        formats.parse_judge_output,
        allowed_verdicts=charge_sheet["allowed_verdicts"],
    )

    for position, judge_id in enumerate(prompts.JUDGE_IDS, start=5):
        messages = prompts.build_judge_messages(
            charge_sheet,
            judge_id,
            advocate_outputs,
        )
        result = call("judge", judge_id, messages, parse_judge)
        db.save_agent_result(
            run_id,
            "judge",
            judge_id,
            None,
            position,
            result,
            database_url=database_url,
        )
        if result.status != "ok":
            failures.append(
                f"judge {judge_id} failed: {_failure_reason(result)}"
            )

    return failures


def execute_run(
    run_id: int,
    *,
    database_url: str,
    call: AgentCall = llm.call_agent,
) -> None:
    run = db.get_run(run_id, database_url=database_url)
    precondition = _precondition_failure(run)
    if precondition is not None:
        raise WorkflowError(precondition)

    charge_sheet = run["charge_sheet"]
    profiles = _ordered_advocates(charge_sheet)

    try:
        advocate_outputs, advocate_failures = _run_advocates(
            run_id,
            charge_sheet,
            profiles,
            database_url=database_url,
            call=call,
        )
        if advocate_failures:
            db.set_run_status(
                run_id,
                "failed",
                "; ".join(advocate_failures),
                database_url=database_url,
            )
            return

        judge_failures = _run_judges(
            run_id,
            charge_sheet,
            advocate_outputs,
            database_url=database_url,
            call=call,
        )
        if judge_failures:
            db.set_run_status(
                run_id,
                "failed",
                "; ".join(judge_failures),
                database_url=database_url,
            )
            return

        db.set_run_status(
            run_id,
            "complete",
            None,
            database_url=database_url,
        )
    except Exception as exc:
        summary = f"run failed because of an unexpected error ({type(exc).__name__})"
        try:
            db.set_run_status(
                run_id,
                "failed",
                summary,
                database_url=database_url,
            )
        except Exception:
            pass
        raise


def _resolve_cli_database_url(production: bool) -> str:
    config = load_config()
    if production and config.test_mode:
        raise WorkflowError(
            "--production cannot be used while TEST_MODE is true; "
            "test-mode runs must not be written to the production database"
        )
    urls = load_database_urls(load_env_file=False)
    if production:
        if urls.database_url is None:
            raise WorkflowError("DATABASE_URL is not set")
        return urls.database_url
    if urls.test_database_url is None:
        raise WorkflowError("TEST_DATABASE_URL is not set")
    return urls.test_database_url


def _print_run(run: dict[str, Any]) -> None:
    print(f"run id: {run['id']}")
    print(f"status: {run['status']}")
    if run.get("error_summary"):
        print(f"error: {run['error_summary']}")
    for row in run["agent_outputs"]:
        output = row.get("output") if row["status"] == "ok" else None
        verdict = output.get("verdict") if isinstance(output, dict) else None
        verdict_text = verdict if verdict is not None else "-"
        line = f"{row['agent_id']}: status={row['status']} verdict={verdict_text}"
        if row["status"] != "ok" and row.get("failure_reason"):
            line += f" reason={row['failure_reason']}"
        print(line)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a Tribunal charge sheet through the full workflow."
    )
    parser.add_argument("charge_sheet", type=Path, help="path to a charge sheet JSON file")
    parser.add_argument(
        "--production",
        action="store_true",
        help="use DATABASE_URL instead of TEST_DATABASE_URL",
    )
    args = parser.parse_args(argv)

    try:
        database_url = _resolve_cli_database_url(args.production)
    except (ConfigError, WorkflowError) as exc:
        print(f"configuration error: {exc}")
        return 1

    try:
        charge_sheet = json.loads(args.charge_sheet.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"could not read charge sheet: {exc}")
        return 1

    try:
        run_id = start_run(charge_sheet, database_url=database_url)
    except ChargeSheetError as exc:
        print(f"invalid charge sheet: {exc}")
        return 1
    except Exception as exc:
        print(f"could not start run: {type(exc).__name__}")
        return 1

    try:
        execute_run(run_id, database_url=database_url)
        run = db.get_run(run_id, database_url=database_url)
    except Exception as exc:
        print(f"run error: {type(exc).__name__}")
        return 1

    _print_run(run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
