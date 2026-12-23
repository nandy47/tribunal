# Plan 006: run workflow and tests

## Task

Build the run workflow in `app/workflow.py` with a manual-check command and
tests in `tests/test_workflow.py` (spec sections 6 and 10). No real model
calls.

## Plan

1. `app/workflow.py` (new), reusing existing public functions without changing
   them (`formats.validate_charge_sheet`, `prompts.build_advocate_messages`,
   `prompts.build_judge_messages`, `prompts.JUDGE_IDS`, `llm.call_agent`,
   `llm.AgentResult`, `db.create_run`, `db.save_agent_result`,
   `db.set_run_status`, `db.get_run`, `config.load_config`,
   `config.load_database_urls`):
   - `ChargeSheetError`: raised by
     `start_run(charge_sheet, *, database_url)` when `validate_charge_sheet`
     returns problems; the message lists every problem and no run is created.
     Otherwise create the run with `test_mode` from config and return its id.
   - `WorkflowError`: raised when `execute_run` is called on a run that is not
     `running` or already has agent outputs.
   - `execute_run(run_id, *, database_url, call=llm.call_agent)`:
     - load the run and charge sheet; proceed only if status is `running` and
       it has no agent outputs yet, otherwise raise `WorkflowError` and change
       nothing;
     - advocates sorted defence first, then prosecution (stable within side),
       positions 1-4; build each advocate's messages (own profile and charge
       sheet only), call the agent, save the result immediately; on the first
       advocate failure stop, call no judge, set run failed with a summary
       naming the advocate and the reason;
     - judges in `JUDGE_IDS` order, positions 5-7; each judge receives only
       the 4 advocate outputs; save each result immediately; if a judge fails
       still run the remaining judges;
     - run status `complete` only if all 7 agents succeeded; otherwise
       `failed` with a summary naming every failed agent;
     - wrap everything after the precondition check so any unexpected
       exception best-effort sets the run to `failed` with a plain summary
       (no secrets or connection URLs) and re-raises; the run is never left
       `running`.
   - CLI `main()` / `if __name__ == "__main__"`:
     `python -m app.workflow <charge_sheet.json> [--production]` runs the
     whole case and prints the run id, status, and each agent's status and
     verdict (with failure reason where present). It uses `TEST_DATABASE_URL`
     unless `--production` is given, then `DATABASE_URL`. If `--production`
     is given while `TEST_MODE` is true, it refuses with a clear message
     before creating a run. It never prints secrets or connection URLs.
2. `tests/test_workflow.py` (new): `TEST_DATABASE_URL` only, module skipped if
   unset, fails immediately if equal to `DATABASE_URL`, empty tables before
   each test, no network (test-mode environment and injected fake calls):
   - test-mode end to end: run complete, 7 outputs in order, verdicts stored
     as 2 JUSTIFIED and 1 NOT JUSTIFIED, every output marked test data;
   - invalid charge sheet: error raised, no run created;
   - an advocate fails (injected fake call): run failed, no judge called,
     summary names that advocate;
   - a judge fails: the other 2 judges are still stored, run failed, summary
     names that judge;
   - isolation: each judge's messages contain all 4 advocate outputs and no
     text from any other judge's ruling;
   - an exception mid-run: run ends failed, not running;
   - calling `execute_run` twice on the same run: the second call raises and
     the first run's results are unchanged.
3. Run the full `pytest` suite and report the result.
4. Append an entry to `docs/audit-log.md` per AGENTS.md rule 6, leaving
   Verification and commit hashes as TODO.

## Approved decisions

1. `execute_run` proceeds only when the run's status is `running` and it has
   no agent outputs yet; otherwise it raises a clear error and changes
   nothing.
2. The CLI refuses `--production` when `TEST_MODE` is true, so test-mode runs
   are never written to the production database.
