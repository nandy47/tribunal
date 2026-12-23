# Plan 009: Front-end polish

## Task

Small polish to the front end following the engineer's review of run 8 (spec
section 13). Keep the existing design; change only what is listed. No Python
files change.

## Plan

1. `static/app.js` — judges: add a fixed `JUDGE_FRAMEWORKS` map by `judge_id`
   (`judge_a_duty`: Duty and Right, Kant; `judge_b_harm`: Harm and Liberty,
   Mill; `judge_c_power`: Power and Responsibility, Arendt). Under each judge
   name show `<framework> · drawing on <thinker>`, never wording that suggests
   the judge is the thinker. Fall back to the existing split framework for an
   unknown id.
2. `static/app.js` and `static/style.css` — own charge sheet: add a secondary
   "Load the Jon Snow sheet as a template" button in a small action row beside
   the existing submit button directly below the textarea. On click fetch
   `GET /api/case/default`, fill the textarea with the pretty-printed JSON,
   clear old problems and notice, and show the existing error/retry block on
   failure.
3. Header: verify the existing `.brand` link in `static/index.html` points to
   `#/` (already true); no change.
4. `static/app.js` — budget cost: in `formatCost`, show
   `"$0.00 (free models)"` when cost is exactly `0`; otherwise keep four
   decimal places.
5. `tests/test_frontend.py` — add a test that `app.js` names Kant, Mill and
   Arendt; keep the existing test that it contains no tally words.
6. Run the full `pytest` suite and report; append the audit-log entry per
   AGENTS.md rule 6 with Verification and both commit hashes as TODO.

## API check

No API changes needed: `GET /api/case/default` already returns the bundled
charge sheet.
