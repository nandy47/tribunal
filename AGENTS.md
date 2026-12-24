# AGENTS.md: context for the coding agent

Read this file and `docs/spec.md` before every task. If they disagree, `docs/spec.md` wins; tell the engineer about the conflict.

## What this project is

The Tribunal: a web app that puts a decision before 4 advocate agents and 3 judge agents, then shows the 3 judges' verdicts side by side, never combined. The final judgment stays with the user. Full specification: `docs/spec.md`.

## Stack (fixed: do not change without asking)

- Python 3.12, FastAPI, Uvicorn
- PostgreSQL via `psycopg` (v3); no ORM
- Plain HTML, CSS and JavaScript in `static/`, served by FastAPI; no front-end framework, no build step
- OpenRouter's OpenAI-compatible API via `httpx`
- Tests: `pytest`
- Config from environment variables via `python-dotenv`
- Deployed on Render; database on Neon

Do not add a dependency without asking first. If you need one, say which and why.

## Repository layout

```
app/
  main.py        FastAPI app and routes
  config.py      reads all environment variables (the only place that does)
  llm.py         the ONLY module that calls a model (retries, fallback, call logging)
  workflow.py    the run protocol: advocates, then judges
  formats.py     charge sheet and output schemas and validation
  prompts.py     builds each agent's prompt from files in prompts/
  db.py          the ONLY module that talks to Postgres
static/          index.html, app.js, style.css
prompts/
  shared_rules.md
  advocate_format.md
  judge_format.md
  judges/        judge_a_duty.md, judge_b_harm.md, judge_c_power.md
cases/           trb-js-001.json (the bundled charge sheet)
tests/           pytest tests; tests/fixtures/ holds canned outputs for test mode
docs/            spec.md, audit-log.md, plans/, verification/
```

## Fixed points: reuse, do not duplicate

- **One model client.** Every model call goes through `app/llm.py`. Never call OpenRouter from anywhere else.
- **One data store.** Every read and write goes through `app/db.py` and Postgres. Before creating a new table, file or cache, look for an existing home for the data and ask.
- **One config reader.** Only `app/config.py` reads environment variables.
- **Prompts are files.** Agent instructions live in `prompts/` and in the charge sheet, never as long strings in Python code.

## Rules the code must never break

1. Never merge, average, count or rank the judges' verdicts, in code or in the interface.
2. Never show a verdict that did not come from a validated model output. No defaults, no placeholders, no "UNKNOWN" verdict.
3. A failure is shown as a failure, naming the agent and the reason.
4. A judge's prompt never contains another judge's output.
5. If any advocate fails, no judge is called.
6. Test-mode output is always labelled "TEST DATA: not a real ruling."
7. Secrets: never print, log, return to the browser or commit the API key or database URL. Never edit or create `.env`; use `.env.example` for new variables. This security rule applies to this and every task: never open, read, print, edit or create `.env`; get settings only through `app/config.py`.

## How to work

1. **Plan first.** For every task, reply with a short numbered plan (files to change, what each change does) and wait for approval before editing.
2. **Small steps.** One task per plan. Do not change files outside the plan.
3. **Check your work.** Run `pytest` after changes and report the result. Say what you did not test.
4. **Ask rather than guess** when the spec is silent or unclear.
5. **Do not commit or push.** The engineer commits.
6. **Draft the audit log entry.** At the end of every task, add an entry at the bottom of `docs/audit-log.md` using its template, with the date and start time in IST (`## YYYY-MM-DD HH:MM · <title>`). Fill in Intent, Prompt, Plan approved and Result. Leave Verification and both commit hashes as TODO: the engineer fills them in after checking the work.

## Commands

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload        # run locally at http://127.0.0.1:8000
pytest                               # run tests
```

Run the app with one Uvicorn worker (no `--workers`). Startup marks any run still marked running as failed, so a second worker would kill a live run.

Free models allow only 50 requests per day. During development, run with `TEST_MODE=true` unless the task is specifically about real model calls.

## Style

- Type hints on all functions; short functions; clear names.
- Errors are explicit exceptions with readable messages, not silent `None` returns.
- Interface text is plain and short; no jargon on screen.

## Project log

- Coding agent: OpenCode, model DeepSeek V4.1 Flash 1214 (reasoning: high), via OpenRouter with the instructor-provided key since 24.12 (previously OpenCode's free provider, which kept hitting its usage limit). Update this line if the model changes.
- Status: specification written; no application code yet.
