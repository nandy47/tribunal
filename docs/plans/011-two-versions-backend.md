# Plan 011: Two versions — back end

## Task

Implement the back end for spec section 18: version 1 (one model for all
seven, with fallback) and version 2 (seven distinct per-agent models, no
fallback), including config, model client, database version column, workflow,
CLI, API, frontend version field, and tests. No real model calls.

## Plan

1. `.env.example` — remove `ADVOCATE_MODEL` and `JUDGE_MODEL`; add the seven
   `V2_MODEL_*` variables (`JON`, `TYRION`, `DAENERYS`, `GREY_WORM`, `JUDGE_A`,
   `JUDGE_B`, `JUDGE_C`), left blank. Do not touch `.env`.
2. `app/config.py` — remove `advocate_model`, `judge_model` and
   `model_for_role`. Read the seven V2 variables keyed by agent; expose
   `version2_available` / `version2_reason` (unavailable with a plain reason
   naming missing or duplicate variables, never raising), `agent_models`,
   `fallback_model`, and `model_for_agent`. Version 1 stays unaffected by V2
   problems.
3. `app/llm.py` — `call_agent` takes required keyword `model` and optional
   `fallback_model`; no config-based model choice. Without a fallback, failure
   stops after one attempt with status `failed` (and names the model in the
   failure reason); with a fallback, the existing retry behaviour stays.
4. `app/schema.sql` and `app/db.py` — add `runs.version` as
   `INTEGER NOT NULL DEFAULT 1 CHECK (version IN (1, 2))` using a repeatable
   `ALTER TABLE ... ADD COLUMN IF NOT EXISTS`, keeping existing data as
   version 1. `create_run` accepts `version` (default 1, validated); `get_run`
   and `list_runs` return `version`.
5. `app/workflow.py` — `start_run` takes required `version`, validates 1/2,
   refuses unavailable version 2 with `VersionUnavailableError` and the reason,
   and creates no run. `execute_run` uses one model + fallback for every agent
   in version 1, and each agent's own model with no fallback in version 2,
   passing model and fallback to the agent call. CLI adds `--version`
   (default 1) and reports unavailable version 2 plainly.
6. `app/main.py` — `POST /api/runs` requires integer `version` 1 or 2: 422 if
   missing/invalid, 409 with the reason if version 2 is unavailable. Add
   `GET /api/versions` with keys `"1"` and `"2"`, each giving `available`,
   `reason`, `models` per agent, and `fallback_model`. Include `version` in
   `GET /api/runs`, `GET /api/runs/{id}` and the run view.
7. `static/app.js` — add `version: 1` to the two existing run POST bodies;
   change nothing else.
8. Tests — update existing tests for the changed signatures and removed
   overrides; add tests for V2 config (all set + distinct available; missing or
   duplicate unavailable with reason; v1 unaffected), a V2 run with 7 distinct
   models recorded per agent, V2 failure with no fallback call, V1 fallback,
   existing rows reading as version 1 via schema migration, API version rules,
   and `/api/versions`. Add a small frontend check that requests carry version 1.
9. Run the full `pytest` suite, report results and what was not tested, then
   append the audit-log entry (coding model: DeepSeek V4.1 Flash 1214 via
   OpenRouter; Verification and commit hashes left as TODO).
