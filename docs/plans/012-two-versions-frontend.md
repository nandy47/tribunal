# Plan 012: Two versions — front end

## Task

Build the interface for spec section 18 (two versions) on top of the existing
API, keeping the design, typography and layout unchanged. No Python files
change. The API already provides `POST /api/runs` with required `version`,
`version` in run views and past-run rows, and `GET /api/versions` with each
version's `available`, `reason`, `models` per agent and `fallback_model`.

## Plan

1. `static/app.js` — home page version choice:
   - Load `GET /api/versions` (cached per page load) and fill a two-column,
     equal-width choice row replacing the single "Run the Jon Snow case"
     button.
   - Version 1 choice: "One model for all seven", with one line naming the
     model from `/api/versions`.
   - Version 2 choice: "Seven different models", with the line "Each advocate
     and judge is played by a different model."
   - If a version is unavailable, show its button disabled with the reason
     from `/api/versions` in plain words.
   - Each available button posts to `/api/runs` with `use_default: true` and
     the chosen `version` (1 or 2), reusing the existing busy, conflict,
     validation and network error handling.
   - The own-charge-sheet form gets two radio options for the version
     ("Version 1 · one model for all seven", "Version 2 · seven different
     models"), version 1 selected by default; version 2 is disabled with the
     reason when unavailable. The form posts `charge_sheet` with the chosen
     version.

2. `static/app.js` — run page version and models:
   - Directly under the case title and question, show
     "Version 1 · one model for all seven" or
     "Version 2 · seven different models" from the run's `version`.
   - Show each participant's model next to their name on every advocate card
     and every judge column, in the small sans label style, e.g.
     "played by deepseek/deepseek-v4.1-flash-1214".
   - Model-label rule (approved change): for participants that ran (done or
     failed), always use `agent.model_used`, never the current configuration.
     For a participant still waiting or running in a run that is in progress,
     use the configured model from `/api/versions`, worded
     "will be played by <model>". For a finished or failed run, never fall
     back to current configuration; a participant that did not run shows no
     model, only "not run".
   - In version 1, keep marking a participant whose fallback model was used.
   - The live progress list while a run is in progress also shows each
     participant's model under the same rule.

3. `static/app.js` — version 2 failures:
   - A failed participant's failure block names the model and the reason from
     `failure_reason` (version 2's `failure_reason` already names the model;
     if `model_used` is present it is prefixed). Never show a placeholder or
     invented verdict. Version 1 failure display stays as is.

4. `static/app.js` and `static/style.css` — past runs version column:
   - Add a "Version 1" / "Version 2" cell to each past-run row from
     `row.version`, and add a fixed track to the `.run-link` grid so all
     columns stay aligned, with matching narrow-screen rules.

5. `static/style.css` — minimal additions for the home version choices,
   radio options, the run page version line, the model labels on cards,
   judge columns and progress rows, and the past-runs version column. No
   changes to existing typography or layout beyond the past-runs grid tracks.

6. `tests/test_frontend.py` — extend static checks: `app.js` calls
   `/api/versions`, sends version 1 and version 2 in run requests (option
   definitions and request bodies), and still contains none of the tally
   words.

7. Save this plan to `docs/plans/012-two-versions-frontend.md`, run the full
   `pytest` suite and report results and what was not tested, then draft the
   audit-log entry in `docs/audit-log.md` per AGENTS.md rule 6, noting the
   coding model as DeepSeek V4.1 Flash 1214 via OpenRouter, with Verification
   and commit hashes left as TODO.
