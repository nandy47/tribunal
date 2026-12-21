# Plan 005: database layer and tests

## Task

Build the PostgreSQL data layer in `app/db.py` with its schema and tests
(spec section 11).

## Plan

1. `AGENTS.md`: extend rule 7 so the `.env` security rule applies to every task.
2. `app/config.py`: add optional `TEST_DATABASE_URL` to `Config`
   (`test_database_url`) and a `load_database_urls()` helper so tests can read
   it without requiring model settings. `DATABASE_URL` stays optional.
3. `app/schema.sql`: `CREATE TABLE IF NOT EXISTS` for `runs` (plus `updated_at`),
   `agent_outputs` (plus `fallback_used`, `position`, FK to `runs`, and a check
   that failed outputs are null) and `llm_calls` (plus `agent_id`, FK to `runs`,
   and `raw_text` on every attempt). JSON columns are `jsonb`; times are
   `timestamptz`.
4. `app/db.py`: the only module that talks to Postgres, plain SQL via `psycopg`
   v3, `prepare_threshold=None` for Neon's pooled connection. Functions:
   - `init_db()` applies `schema.sql`;
   - `create_run(charge_sheet, test_mode)` returns the run id;
   - `set_run_status(run_id, status, error_summary=None)` updates status and
     `updated_at`;
   - `save_agent_result(run_id, role, agent_id, side, position, result)` rejects
     any failed result that has an output, stores the agent output plus every
     call record (including failed attempts and their `raw_text`) in one
     transaction, and puts the used attempt's `raw_text` on `agent_outputs`;
   - `get_run(run_id)` returns the run, agent outputs ordered by `position`,
     call records and a budget (call count, total tokens, total cost, total
     time);
   - `list_runs()` returns newest first with id, case id, status, `test_mode`
     and `created_at`.
   - Every function takes `database_url` explicitly; when omitted it reads
     `DATABASE_URL` through `app/config.py` for the app.
5. `tests/test_db.py`: skip the module with a clear message when
   `TEST_DATABASE_URL` is unset; fail immediately if it equals `DATABASE_URL`.
   Every db call passes `TEST_DATABASE_URL`; tables are emptied before each
   test. Test double `init_db`, a full 7-agent round-trip with ordering and
   budget, a failed agent with its reason and no output, `list_runs` ordering
   and `test_mode`, and rejected failed-with-output. Add config tests for
   `TEST_DATABASE_URL`.
6. After approval: write the code and tests, run full `pytest`, then draft the
   audit log entry leaving Verification and commit hashes as TODO.

## Approved decisions

1. Keep `raw_text` on `llm_calls` for every attempt, failed attempts included.
   `agent_outputs.raw_text` holds the raw text of the attempt whose result was
   used (the last call record).
2. No global database switching. Every `app/db.py` function takes the
   connection URL explicitly (default: config `DATABASE_URL`, used only by the
   app). Tests always pass `TEST_DATABASE_URL` and fail immediately if it equals
   `DATABASE_URL`.
3. Neon uses a pooled connection (PgBouncer), which does not support prepared
   statements. Connect with `prepare_threshold=None`.
