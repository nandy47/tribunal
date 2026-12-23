# Plan 008: Front end and tests

## Task

Build the plain HTML, CSS and JavaScript front end in `static/` for the
Tribunal, plus frontend tests in `tests/test_frontend.py` (spec sections 12
and 13, AGENTS.md rules 1, 2, 3, 6 and 7). No Python files change.

## Layout of the run page

```
[fixed TEST DATA strip, when test_mode]
Case title + exact question (large)
Run status in words (In progress / Complete / Failed), elapsed while running
7-agent vertical status list while running (waiting / running / done / failed / not run)
"These are three separate rulings. They are not combined; the judgment is yours."
[Judge A] [Judge B] [Judge C]      three equal columns, stacked on a phone
[Defence advocates] [Prosecution advocates]    two columns, details on click
Run details, collapsed: models per agent, fallback marks, budget, raw JSON link
```

## Plan

1. `static/index.html` (new): one page shell with Google Fonts (Source Serif 4
   and Inter, Georgia and system-ui fallbacks), a fixed hidden test-mode strip,
   header navigation, a main view container and deferred `app.js`. No data
   rendered as HTML.
2. `static/app.js` (new): plain JavaScript hash router for `#/`, `#/run/<id>`
   and `#/runs`. All content built with `createElement`/`textContent`.
   - Home: title "The Tribunal"; two sentences from the README; primary
     "Run the Jon Snow case" posting `{"use_default": true}`; secondary
     "Submit your own charge sheet" showing a JSON textarea and posting
     `{"charge_sheet": ...}`; 422 `problems` listed under the textarea; 409
     explains a run is in progress and links to the running run found from
     `GET /api/runs`; link to past runs.
   - Run: fetch `/api/runs/{id}/protocol` once per run per page load for case
     title, question and advocate labels; poll only `/api/runs/{id}` every 3 s
     while status is `running`, stopping on a terminal status or navigation.
     Show the test strip when `test_mode`; title and question; status words;
     while-running 7-agent list; the exact three-rulings line; three equal judge
     columns (name and framework, neutral verdict label, main principle,
     reasons, strongest objection and answer, doubt); defence left and
     prosecution right advocate columns (name, label and position up front;
     points, strongest point against and answer, doubt and closing expand on
     click); collapsed run details (model per agent, fallback marked, budget
     calls/tokens/cost/time, raw protocol JSON link).
   - Failures: failed agents show name and `failure_reason` styled as an error,
     never as a result; judges not run after an advocate failure say so;
     `rate_limited` shows "The free model limit for today has been reached. Try
     again after 05:30 IST."; network errors show a short message and retry
     button; never a placeholder, default or invented verdict.
   - Past runs: date, case id, status words, test-data marker; "No runs yet"
     when empty.
3. `static/style.css` (new): editorial, quiet typography and layout: narrow
   prose width, serif argument and ruling text at least 17px with 1.6 line
   height, sans labels, near-white/near-black palette, one muted accent, calm
   distinct defence and prosecution tints, identical neutral verdict labels,
   thin rules and spacing, no heavy shadows or rounded-card clutter, responsive
   stacking, visible keyboard focus, error styling.
4. `tests/test_frontend.py` (new): `TestClient` with `TEST_DATABASE_URL` only
   (skip if unset, refuse if equal to `DATABASE_URL`): `GET /` returns the
   page; static files are served; `app.js` contains no majority/tally wording.
5. Run `pytest`, report results, then append the audit-log entry per AGENTS.md
   rule 6 with Verification and commit hashes left as TODO.

## API check

No API changes needed: `GET /api/runs/{id}/protocol` supplies charge-sheet
metadata; `GET /api/runs/{id}` supplies statuses, validated outputs, fallback
flags, failures and budget; `GET /api/runs` supplies the runs list and the
running run id for the 409 link.
