# Audit log

One entry per agent run, newest at the bottom. Each entry links intent, specification, the agent's work and its verification.

Template:

    ## YYYY-MM-DD HH:MM · <short title>
    - Intent: what this step is for (spec section)
    - Commit before run: <hash>
    - Prompt to OpenCode: <summary, or link to docs/plans/NNN-*.md>
    - Plan approved: yes / changed (how)
    - Result: what changed (files)
    - Verification: tests run, manual checks, what was not checked
    - Commit after run: <hash>

---

## 2026-12-20 · Project setup (no agent run)
- Intent: start the repository, the specification and the audit trail before any agent run.
- Commits:
  - 968855d Set up repository: README, .gitignore, .env.example, context file and spec stubs
  - 961b59e Add model config: Nemotron 3 Ultra (main), Gemma 4 31B (fallback), optional per-role overrides
  - db43438 Write specification v0.1, context file and audit log
  - 31d2f9c Rewrite README for readers; keep course asset pack local and git-ignored
- Result: README, .gitignore (keeps .env and source/ out), .env.example with model config, AGENTS.md, docs/spec.md v0.1, this log.
- Decisions: see docs/spec.md section 17. The course asset pack is kept in source/ locally and not published; cases/trb-js-001.json will hold the content the app needs.
- Verification: git status shows .env and source/ untracked; the public repository contains no secrets.

---

## 2026-12-20 21:24 · Create the TRB-JS-001 charge sheet
- Intent: create the bundled charge sheet for case TRB-JS-001 in the agreed format (spec sections 3 and 5), copied word for word from the course asset pack.
- Commit before run: e10b5ec
- Prompt to OpenCode: [docs/plans/001-charge-sheet.md](plans/001-charge-sheet.md)
- Plan approved: yes, with six recorded decisions (asset-pack wording for content, section 5 for format; omit `deceased`; split the excluded-evidence sentence; ids `jon`, `tyrion`, `daenerys`, `grey-worm`; lowercase `defence`/`prosecution`; label and `speaks_for` from the profile subtitles).
- Result: created `cases/trb-js-001.json` (case fields, 8 agreed facts, 6 open questions, note to judges, 6 evidence rules, 4 excluded-evidence items, 4 advocate profiles; no judge profiles) and `docs/plans/001-charge-sheet.md`.
- Verification (engineer): script check: JSON parses; 8 agreed facts, 6 open questions, 6 evidence rules, 4 advocates (2 defence, 2 prosecution); no empty advocate fields; 0 long strings not found verbatim in source/asset-pack.md. Coding model: DeepSeek V4.1 Flash 1214 (high).
- Commit after run: 06676c7

---

## 2026-12-20 22:19 · Create prompt files
- Intent: provide the prompt files the agents will use: shared conduct rules, output formats, and the three fixed judge profiles (spec sections 6, 7 and 8; asset-pack Assets 06–08).
- Commit before run: aeafc57
- Prompt to OpenCode: [docs/plans/002-prompts.md](plans/002-prompts.md)
- Plan approved: yes, with two decisions: keep the book tables as markdown tables with the same headers and cell text; and do not hard-code verdicts in `judge_format.md` — use the `{{allowed_verdicts}}` placeholder, noted in one line at the top, for `app/prompts.py` to fill from the charge sheet later.
- Result: created `prompts/shared_rules.md`, `prompts/advocate_format.md`, `prompts/judge_format.md`, `prompts/judges/judge_a_duty.md`, `prompts/judges/judge_b_harm.md`, `prompts/judges/judge_c_power.md`, and `docs/plans/002-prompts.md`.
- Verification (engineer): script check: 3 judge profiles with 0 lines not verbatim from assets 06-08; shared_rules, advocate_format and judge_format exist; {{allowed_verdicts}} placeholder present, no hard-coded verdicts. Format files read by hand against spec section 7; engineer edited judge_format.md (developer note made an HTML comment, verdict example marked as a slot).
- Commit after run: e9828be

---

## 2026-12-20 22:27 · Validation layer and tests
- Intent: add the validation layer for charge sheets and model outputs, with tests (spec sections 5, 7 and 10).
- Commit before run: f4b26d6
- Prompt to OpenCode: [docs/plans/003-formats.md](plans/003-formats.md)
- Plan approved: yes, with one change: output models use `extra="ignore"` instead of `extra="forbid"`, so an extra field does not fail an otherwise valid output and is dropped from the returned result.
- Result: created `requirements.txt` (pinned deps), `app/__init__.py`, `app/formats.py` (charge-sheet validation, `FormatError`, advocate/judge output parsing), `tests/test_formats.py`, and `docs/plans/003-formats.md`; created `.venv` with Python 3.12 and installed the requirements.
- Verification (engineer): ran pytest myself, 35 passed (Python 3.12). Mutation check: changed the 120-word limit to 999 and test_advocate_output_rejects_121_word_closing failed; restored, cleared __pycache__, 35 passed. .venv not tracked.
- Commit after run: 615d0d4

---

## 2026-12-21 13:17 · Config, prompt assembly and model client
- Intent: build the environment config reader, the prompt assembler and the single OpenRouter model client, with tests and no real model calls (spec sections 6, 9, 10, 11 and 12).
- Commit before run: 6bd012b
- Prompt to OpenCode: [docs/plans/004-llm-client.md](plans/004-llm-client.md)
- Plan approved: yes, with four changes: (1) no model defaults in code — missing or blank `TRIBUNAL_MODEL` / `TRIBUNAL_FALLBACK_MODEL` raises `ConfigError` naming the variable; (2) fixtures keep `verdict` as an exact allowed value and prefix every other free-text field with `TEST DATA:`, with judges A and B ruling JUSTIFIED and judge C NOT JUSTIFIED; (3) add tests that an advocate sees its own profile and a judge sees its own profile and neither other judge's; (4) request OpenRouter usage accounting with `usage: {"include": true}` and record `cost_usd` as 0 when absent.
- Result: created `app/config.py` (the only env reader; `Config`, `ConfigError`, `load_config`), `app/prompts.py` (HTML comment stripping, `{{allowed_verdicts}}` filling, advocate and judge message builders, fixed `JUDGE_IDS`, judge builder takes only advocate outputs), `app/llm.py` (`CallRecord`, `AgentResult`, `call_agent` with role model then fallback, 90 s timeout, 429 straight to fallback, API-key redaction, test-mode fixtures), `tests/fixtures/` (7 canned outputs), `tests/test_config.py`, `tests/test_prompts.py`, `tests/test_llm.py`, and `docs/plans/004-llm-client.md`.
- Verification (engineer): ran pytest myself, 79 passed. No model IDs and no print() calls in app/; .env and .venv untracked. Mutation checks: timeouts not recognised gave 2 failures; HTML comments not stripped caught by tests; restored, 79 passed. Not tested: real OpenRouter calls.
- Commit after run: 65dd3d0

---

## 2026-12-21 13:34 · Database layer and tests
- Intent: build the PostgreSQL data layer with schema and tests (spec section 11), and extend the `.env` security rule to every task.
- Commit before run: 543703d
- Prompt to OpenCode: [docs/plans/005-database.md](plans/005-database.md)
- Plan approved: yes, with three changes: (1) keep `raw_text` on `llm_calls` for every attempt, failed attempts included, while `agent_outputs.raw_text` holds the used attempt's raw text; (2) no global database switching — every `app/db.py` function takes the connection URL explicitly (default: config `DATABASE_URL`, used only by the app), tests pass `TEST_DATABASE_URL`, and the test module fails immediately if it equals `DATABASE_URL`; (3) connect with `prepare_threshold=None` for Neon's pooled (PgBouncer) connection.
- Result: updated `AGENTS.md` rule 7; `app/config.py` (`test_database_url`, `load_database_urls`, optional `TEST_DATABASE_URL`); created `app/schema.sql` (`runs` with `updated_at`, `agent_outputs` with `fallback_used` and `position`, `llm_calls` with `agent_id` and per-attempt `raw_text`); created `app/db.py` (`init_db`, `create_run`, `set_run_status`, `save_agent_result`, `get_run`, `list_runs`); created `tests/test_db.py` and extended `tests/test_config.py`; created `docs/plans/005-database.md`.
- Verification (engineer): ran pytest myself, 87 passed; tests/test_db.py ran 5 tests against the Neon test branch (not skipped). Production database checked: 0 tables. Mutation: reversed agent output order (ORDER BY position DESC) and test_full_run_round_trips_in_order_with_budget failed; restored, 87 passed.
- Commit after run: 4cef496

---

## 2026-12-21 · Engineer changes between runs (no agent run)
- Intent: record changes made by hand, outside OpenCode runs, so the log covers every decision.
- Commits:
  - aacc5ac Update audit log: record setup commits and asset pack decision: Recorded the setup commits and the asset pack decision in this log.
  - e10b5ec Switch coding model to DeepSeek V4.1 Flash 1214: Coding model changed from GLM-5.3-Flash to DeepSeek V4.1 Flash 1214, after GLM left OpenCode's free list.
  - 60604d6 Agent drafts audit log entries; engineer records verification and hashes: AGENTS.md rule 6: the agent drafts each log entry; the engineer adds verification and commit hashes.
  - aeafc57 Settle open scope questions: Jon Snow case only, free OpenRouter models, runs saved and listed: Spec section 14: Jon Snow case only (format still general), free OpenRouter models, runs saved and listed.
  - 543703d Add TEST_DATABASE_URL and TEST_MODE to config template: .env.example: added TEST_DATABASE_URL (separate Neon test branch) and TEST_MODE.
- Also: created a Neon project with a production branch and a separate test branch; tests use only the test branch.
- Verification: each change reviewed by the engineer before commit; see the commit messages.

---

## 2026-12-23 07:45 · Run workflow and tests
- Intent: build the run workflow (advocates then judges, sequential, immediate saves, failure handling, run never left running) and its manual-check command with database-backed tests (spec sections 6 and 10). No real model calls.
- Commit before run: 2ab38c1
- Prompt to OpenCode: [docs/plans/006-workflow.md](plans/006-workflow.md)
- Plan approved: yes, with two additions: (1) `execute_run` proceeds only if the run's status is `running` and it has no agent outputs yet, otherwise raises and changes nothing, with a test for calling it twice; (2) the CLI refuses `--production` while `TEST_MODE` is true so test-mode runs never reach the production database.
- Result: created `app/workflow.py` (`ChargeSheetError`, `WorkflowError`, `start_run`, `execute_run`, `main` CLI) and `tests/test_workflow.py` (seven tests: test-mode end to end, invalid charge sheet, advocate failure stops judges, judge failure keeps other judges, judge message isolation, mid-run exception marks failed, second `execute_run` raises and changes nothing); created `docs/plans/006-workflow.md`.
- Verification (engineer): ran pytest myself, 94 passed. Manual CLI run in test mode: run complete, 7 agents ok, judges 2 JUSTIFIED / 1 NOT JUSTIFIED, written to the test database. Production database still 0 tables. Mutation: setting the run to complete instead of failed at workflow.py lines 174 and 190 (one at a time) failed test_advocate_failure_stops_before_judges and test_judge_failure_keeps_other_judges; restored, 94 passed.
- Commit after run: 16238cc

---

## 2026-12-23 08:21 · HTTP API and tests
- Intent: build the FastAPI HTTP API (startup recovery, health, default case, run creation and status, protocol endpoint, conditional static serving, plain error responses) with tests, no front end and no real model calls (spec sections 6, 10, 11 and 13).
- Commit before run: ceab957
- Prompt to OpenCode: [docs/plans/007-api.md](plans/007-api.md)
- Plan approved: yes, with two clarifications: (1) `create_app(database_url=None, call=None)` where `call` defaults to `llm.call_agent` and is passed through to `workflow.execute_run`, used only for tests, with no module-internal patching and no change to `app/workflow.py`; (2) the app runs with one Uvicorn worker, recorded in `AGENTS.md` under Commands and in the `app/main.py` module docstring.
- Result: created `app/main.py` (`load_default_case`, `mark_interrupted_runs`, `build_run_view`, `create_app`, module-level `app`; lifespan init + restart recovery, `/health`, `/api/case/default`, `POST /api/runs`, `GET /api/runs`, `GET /api/runs/{id}`, `GET /api/runs/{id}/protocol`, plain 500 handler, conditional `static/` mount); created `tests/test_api.py` (nine tests); added the one-worker note to `AGENTS.md`; created `docs/plans/007-api.md`. No changes to `config.py`, `db.py` or `workflow.py`.
- Verification (engineer): ran pytest myself, 102 passed (tests/test_api.py has 8 tests; the agent reported 9). git diff confirmed only app/main.py added under app/ and a one-line AGENTS.md note. Mutation: disabled the running-run check (if False and any) and test_second_post_while_running_returns_409 failed; restored, 102 passed. Live check via /docs against the production database: POST /api/runs returned 202 (run 1); GET /api/runs/1 showed complete, test_mode true, 7 agents done in order, verdicts JUSTIFIED, JUSTIFIED, NOT JUSTIFIED; budget 7 calls with 0 tokens as expected in test mode.
- Commit after run: 7e1737f

---

## 2026-12-23 08:43 · Front end and tests
- Intent: build the plain HTML, CSS and JavaScript front end in `static/` with hash routing, polling, failure display, test-mode banner and past runs (spec sections 12 and 13; AGENTS.md rules 1, 2, 3 and 7), with frontend tests.
- Commit before run: 958ac4e
- Prompt to OpenCode: [docs/plans/008-frontend.md](plans/008-frontend.md)
- Plan approved: yes
- Result: created `static/index.html`, `static/app.js`, `static/style.css`, `tests/test_frontend.py` and `docs/plans/008-frontend.md`; no Python files changed. Home, run and past-runs views use `textContent` only; run page fetches `/api/runs/{id}/protocol` once per page load and polls only `/api/runs/{id}` every 3 seconds while running; judges shown in three equal columns with neutral verdict labels and no merge; advocates split defence and prosecution with collapsible details; failures show agent names and reasons, rate-limit message, retry on network errors; test runs show the fixed TEST DATA strip; run details are collapsed.
- Verification (engineer): ran pytest, 105 passed; git status showed only static/, tests/test_frontend.py and the plan as new (no Python changes). Browser review against spec section 13: test-data strip at top, then title and question, status in words, the three-rulings line, three equal judge columns with neutral verdict labels and no tally, defence left and prosecution right with expandable details, run details collapsed. Mutation: appended 'majority' to app.js and the frontend test failed; restored. Review findings for the next run: name the thinker behind each judge, add a template button for own charge sheets, show cost as free.
- Commit after run: a8d567d

---

## 2026-12-23 09:01 · Front-end polish
- Intent: apply the engineer's run 8 review polish to the front end: show each judge's framework and the thinker it draws on, add a bundled-template button for own charge sheets, confirm the header brand returns home, and show zero cost as free models (spec section 13; AGENTS.md rules 1, 3 and 7).
- Commit before run: ab0875a
- Prompt to OpenCode: [docs/plans/009-frontend-polish.md](plans/009-frontend-polish.md)
- Plan approved: yes
- Result: modified `static/app.js` (fixed `JUDGE_FRAMEWORKS` map by `judge_id` showing e.g. "Duty and Right · drawing on Kant", "Harm and Liberty · drawing on Mill", "Power and Responsibility · drawing on Arendt"; own-sheet template button fetching `GET /api/case/default`, pretty-printing into the textarea and using the existing error/retry block; `formatCost` returns "$0.00 (free models)" at zero and four decimals otherwise), `static/style.css` (action row for the template and submit buttons), `tests/test_frontend.py` (new test that `app.js` names Kant, Mill and Arendt; existing no-tally-word test retained) and created `docs/plans/009-frontend-polish.md`. Verified `static/index.html` already links the header brand to `#/`; no change needed. No Python files changed.
- Verification (engineer): full pytest suite passed; git status showed only static files, the frontend test and the plan changed. Browser check: each judge shows framework and thinker (drawing on Kant, Mill, Arendt); the template button fills the charge sheet box with formatted JSON; cost shows $0.00 (free models); past runs list shows three test-data runs.
- Commit after run: f7f7829

---

## 2026-12-23 13:15 · First real run (step 7, no agent run)
- Intent: product evaluation of the full Tribunal on real free models (spec sections 6, 9, 10, 11).
- Run: run 4 in the production database, TEST_MODE=false, case TRB-JS-001, started from the web page.
- Result: complete in 3 min 36 s; all 7 agents on nvidia/nemotron-3-ultra-550b-a55b:free, no fallbacks, no format failures; verdicts Judge A NOT JUSTIFIED, Judge B JUSTIFIED, Judge C NOT JUSTIFIED.
- Budget check: the app recorded 7 calls and 29,975 tokens; OpenRouter Logs show 7 calls, 19,719 input and 10,256 output tokens (29,975 total), cost 0.00. Exact match.
- Product evaluation (engineer): judges apply their own frameworks; advocates stay in character and make their required admissions. Faults found: invented scale stated as certain ("millions", "near-certain continuation"), and an unsupported claim that Jon "had armies" (Daenerys, Grey Worm) contradicted by other agents; Grey Worm judged by later outcome. Follow-up: tighten prompts/shared_rules.md and re-run. UI nit: past-runs status column misaligns when there is no test-data badge.

---

## 2026-12-24 23:40 · Switched to the instructor's OpenRouter key (no agent run)
- Intent: remove the usage limits that blocked OpenCode, and give the app a key with a fixed budget.
- Change: the instructor sent each student a personal OpenRouter key ($5 total, non-renewing). It replaces my own key in .env (app) and is connected in OpenCode via /connect. The key is stored only in .env and OpenCode's own settings, never in the repository.
- Coding model unchanged: DeepSeek V4.1 Flash 1214 (high), now through OpenRouter instead of OpenCode's free provider.
- App models unchanged for now (Nemotron 3 Ultra free, Gemma 4 31B free fallback).
- Verification: git status shows no .env; AGENTS.md and the spec decision log updated.

---

## 2026-12-24 23:46 · Evaluation fixes: shared rules and past-runs alignment
- Intent: fix the two faults from the engineer's evaluation of the first real run (entry 2026-12-23 13:15): invented scale and unsupported claims in agent prompts (spec sections 8 and 10), and the past-runs status column misaligning when a run has no test-data badge (spec section 13).
- Commit before run: efd55e5
- Prompt to OpenCode: [docs/plans/010-evaluation-fixes.md](plans/010-evaluation-fixes.md)
- Plan approved: yes
- Result: updated `prompts/shared_rules.md` with the two new rules (no numbers of deaths/people/places unless in the agreed facts, describe scale in words; no claims of armies/allies/time/options unless the agreed facts or TV show show it, state inferences as inferences), nothing else changed; modified `static/app.js` to always append a fourth marker column (`test-marker` with "TEST DATA" when test mode, else empty `test-marker-empty`); modified `static/style.css` to use four fixed column tracks for `.run-link`, hide the empty marker slot's visuals, and lay status and marker in fixed slots on narrow screens; extended `tests/test_frontend.py` (marker slot always rendered and fixed track sizing) and `tests/test_prompts.py` (both new rules reach all 4 advocates and all 3 judges); created `docs/plans/010-evaluation-fixes.md`. No Python files changed. Coding model: DeepSeek V4.1 Flash 1214 (reasoning: high) via OpenRouter.
- Verification (engineer): ran pytest, 108 passed; git status showed only the prompt, static files, two test files and the plan changed. The two rules sit directly after the prediction rule, verbatim. Mutation: deleted one rule and the prompt test failed; restored. Browser check: past-runs columns line up with and without the test-data marker. Cost of this run on the instructor key: about 0.009 USD.
- Commit after run: 1f2b926

---

## 2026-12-25 00:03 · Two versions back end: one model vs seven models
- Intent: implement the back end for spec section 18 (versions 1 and 2), with tests and no real model calls: version 1 uses `TRIBUNAL_MODEL` + `TRIBUNAL_FALLBACK_MODEL`, version 2 uses seven distinct per-agent models with no fallback, runs record their version, and version 2 problems never stop the app or version 1.
- Commit before run: 9091a58
- Prompt to OpenCode: [docs/plans/011-two-versions-backend.md](plans/011-two-versions-backend.md)
- Plan approved: yes
- Result: updated `.env.example` (removed `ADVOCATE_MODEL`/`JUDGE_MODEL`, added seven blank `V2_MODEL_*` lines); `app/config.py` (version 2 model map, availability/reason validation, `agent_models`/`fallback_model`/`model_for_agent`, removed role overrides); `app/llm.py` (`call_agent` takes required `model` and optional `fallback_model`, one attempt when no fallback, model named in single-model failure reason); `app/schema.sql` (repeatable `version` column default 1 with 1/2 check) and `app/db.py` (`create_run` version, version returned by `get_run`/`list_runs`); `app/workflow.py` (`VersionUnavailableError`, versioned `start_run`, per-version model selection in `execute_run`, CLI `--version` default 1); `app/main.py` (`POST /api/runs` version rules and 409 reason, `GET /api/versions`, version in run views/lists); `static/app.js` (added `version: 1` to both existing run requests); tests updated/added in `tests/test_config.py`, `tests/test_llm.py`, `tests/test_db.py`, `tests/test_workflow.py`, `tests/test_api.py`, `tests/test_frontend.py`; created `docs/plans/011-two-versions-backend.md`. `.env` untouched. Coding model: DeepSeek V4.1 Flash 1214 (reasoning: high) via OpenRouter.
- Verification (engineer): ran pytest, 130 passed; git status showed no .env. Production database: server startup ran the migration, all 4 existing runs kept and read as version 1, run 4 intact. /api/versions: version 1 available (Nemotron for all 7, Gemma fallback); version 2 unavailable, naming all seven missing variables. Mutation: forced a fallback model at workflow.py line 221 and test_version2_uses_seven_distinct_models_recorded_per_agent and test_version2_failure_uses_no_fallback_and_stops_judges failed; restored. A first mutation attempt hit an unused default (line 22) and caught nothing, so it was redone at the real decision point.
- Commit after run: f8d87d0

---

## 2026-12-26 23:00 · Deployed to Render (no agent run)
- Intent: put the app on a public URL (definition of done, item 6).
- Live URL: https://tribunal-unnn.onrender.com (Render free web service, Singapore, one Uvicorn worker, health check /health, auto-deploy from main).
- Environment set in Render: OPENROUTER_API_KEY (instructor key), DATABASE_URL (Neon production), TRIBUNAL_MODEL, TRIBUNAL_FALLBACK_MODEL, TEST_MODE=false. No TEST_DATABASE_URL. Version 2 models not yet set.
- First build failed: Render used a newer default Python, for which psycopg-binary 3.2.3 has no wheel. Fixed by committing .python-version (3.12); the next build succeeded.
- Verification: deploy log shows "Your service is live" and passing /health checks; live home page, past runs (4 runs, run 4 with real rulings) and /api/versions checked in the browser.

---

## 2026-12-26 23:35 · Chose the seven version 2 models (no agent run)
- Intent: configure version 2 (spec section 18).
- Models: Jon deepseek/deepseek-v4.1-flash-1214; Tyrion mistralai/mistral-5-flash; Daenerys z-ai/glm-5.3-flash; Grey Worm google/gemma-4-31b-it; Judge A anthropic/claude-haiku-5.5; Judge B nvidia/nemotron-3-ultra-550b-a55b; Judge C openai/gpt-6-luna. IDs copied from each model's OpenRouter page.
- Reasoning: seven different providers; paid, pinned versions rather than free ones, because version 2 has no fallback and free endpoints are rate-limited; advocates on comparable low-cost models so neither side is favoured; judges on a comparable mid tier so a split reflects the framework more than the model. Estimated 1-3 US cents per run against the $5 key.
- Set in .env locally and in Render's environment; never committed.
- Verification: /api/versions shows version 2 available with all seven models, locally and on the live site.

---

## 2026-12-26 23:46 · Two versions front end
- Intent: build the interface for spec section 18 (two versions) on top of the existing API, keeping the design, typography and layout; no Python files changed.
- Commit before run: <hash>
- Prompt to OpenCode: [docs/plans/012-two-versions-frontend.md](plans/012-two-versions-frontend.md)
- Plan approved: yes, with one change: model labels always use `agent.model_used` for participants that ran (done or failed), using the configured model from `/api/versions` only for participants still waiting or running in an in-progress run, worded "will be played by <model>"; a finished or failed run never falls back to current configuration and a participant that did not run shows no model, only "not run".
- Result: modified `static/app.js` (home loads `/api/versions` and replaces the single run button with two equal choices — "One model for all seven" with the model named under it, "Seven different models" with "Each advocate and judge is played by a different model."; unavailable versions show a disabled button and plain reason; own-sheet form has two version radios with version 1 default and version 2 disabled with reason when unavailable; run POSTs send the chosen version; run page shows "Version 1 · one model for all seven" or "Version 2 · seven different models" under the title and question; each advocate card, judge column and live progress row shows `played by <model_used>` or, in an in-progress run for waiting/running participants, `will be played by <configured model>`; version 1 fallback mark kept; version 2 failures name the model and reason from `failure_reason`; past runs show a Version 1 / Version 2 column), `static/style.css` (styles for version choices, radio options, run version line, model labels, progress model text and the five-track past-runs grid with matching narrow-screen rules), `tests/test_frontend.py` (static checks for `/api/versions`, version 1 and 2 in run requests, no tally words retained) and created `docs/plans/012-two-versions-frontend.md`. Coding model: DeepSeek V4.1 Flash 1214 (reasoning: high) via OpenRouter.
- Verification (engineer): ran pytest, 130 passed; the version test in tests/test_frontend.py was rewritten (not added), checking /api/versions and both versions in requests, with the tally check kept. Browser check in test mode: home shows both choices with the version 1 model named; version 2 test run shows the version line and played-by labels from model_used (test-mode); past runs show a version column, existing runs as Version 1. Minor: test-run budget label says free models; cosmetic, left. Cost about 0.045 USD.
- Commit after run: 3a40db6

## 2026-12-27 00:30 · Real runs of both versions; version 1 moved off free models (engineer)
- Intent: run both versions for real on the live site and compare them (definition of done item 7).
- Prompt: none. Engineer step, no coding agent.
- Result:
  - Runs 6 and 8 (version 1, free Nemotron with free Gemma fallback) failed at the first advocate: "advocate Jon Snow (jon) failed: rate limit reached". The app stopped before the judges and showed the failure plainly, as spec section 10 requires. Record: docs/verification/run-6-version-1-rate-limit.pdf.
  - Version 1 moved to the paid endpoints of the same two models. Environment change only, in .env, .env.example and Render; no code change. .env.example now also lists the seven version 2 models.
  - Run 7 (version 2, seven models): complete, 2 min 5 s, 46,677 tokens, 0.0124 USD. Record: docs/verification/run-7-version-2.pdf.
  - Run 9 (version 1, paid Nemotron for all seven): complete, 1 min 6 s, 31,884 tokens, 0.0226 USD. Record: docs/verification/run-9-version-1.pdf.
- Evaluation:
  - Verdicts in both runs, as in run 4: Judge A NOT JUSTIFIED, Judge B JUSTIFIED, Judge C NOT JUSTIFIED. The verdicts follow each judge's philosophy, not the model.
  - Version 1: Judge B repeated Jon Snow's strongest objection, answer and doubt word for word. Tyrion said "the threat to millions was immediate and certain" and Jon said "thousands more would die", so the run 10 rules on numbers and labelled guesses did not hold for Nemotron. Daenerys added a detail not in the agreed facts (Drogon not airborne). Grey Worm presented his own brief ("no immediate physical threat", charge sheet line 119) as an agreed fact.
  - Version 2: all four advocates labelled guesses as guesses and stated no numbers. Judge B (Nemotron again) stated imminence and the failure of alternatives as fact. Judge A quoted "equally strong guesses" as a concession by the defence, but the phrase comes from its own prompt (judge_a_duty.md line 23). Grey Worm (Gemma) was much thinner than the other advocates.
  - Conclusion: the evidence rules hold for most models but not for Nemotron, in either version, and one model playing all seven let a judge echo an advocate. Recorded as a finding; no further prompt change before the deadline.
- Verification (engineer): pytest 130 passed after the .env.example change; read both runs in full against the agreed facts and the shared rules; traced the two quoted phrases with grep. Key usage after these runs: 0.137 USD of 5.
- Commit before: 87f234d
- Commit after: the commit that adds this entry.

## 2026-12-28 10:10 · Definition of done check and final README (engineer)
- Intent: check the definition of done on the live app, and finish the README for submission.
- Prompt: none. Engineer step, no coding agent.
- Result:
  - Definition of done items 1 to 7 all met; the evidence for each item is in docs/verification/definition-of-done.md.
  - New evidence: a broken charge sheet submitted on the live site was rejected before any model call, with each missing field listed (dod-1-invalid-charge-sheet.png); the live result page of run 7 shows the three judges in three columns, each with its own verdict (dod-4-judges-side-by-side.png); the repository opens in a private browser window without signing in.
  - README rewritten for submission: live URL, the two versions and their models, how a run works, what the comparison showed, how to run it locally, the repository guide and how it was built.
  - Spec: the 26.12 and 27.12 decision log rows had been added at the end of the file, outside the table; moved into the decision log table in section 17.
  - Addition to the run 9 evaluation: Grey Worm also proposed arresting Daenerys "with the Unsullied present", although the Unsullied were her own army.
- Verification (engineer): checked each definition of done item on the live app; checked that the decision log rows now sit in the table; key usage 0.137 USD of 5.
- Commit before: 40d494e
- Commit after: the commit that adds this entry.
