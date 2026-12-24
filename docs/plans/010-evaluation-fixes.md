# Plan 010: Evaluation fixes

## Task

Two small fixes from the engineer's evaluation of the first real run (audit log
entry 2026-12-23 13:15). No Python files change.

## Plan

1. `prompts/shared_rules.md` — after the existing rule about labelling
   predictions, add exactly these two rules as bullets:
   - "Do not state numbers of deaths, people or places unless the agreed facts give them. Describe scale in words such as many or very many."
   - "Do not claim that anyone had armies, allies, time or options unless the agreed facts or the TV series show it. If you are inferring, say that it is an inference."

   Change nothing else in the file.
2. `static/app.js` — in `buildRunRow`, always append the fourth column: a
   `test-marker` span with "TEST DATA" when `test_mode` is true, otherwise an
   empty `test-marker-empty` span so the marker's space is reserved.
3. `static/style.css` — give `.run-link` four fixed tracks
   (`minmax(0, 1.15fr) minmax(0, 1fr) 5.75rem 7rem`) so date, case, status and
   marker line up across rows whether or not the marker is present; style
   `.test-marker-empty` as an empty block; on the narrow breakpoint keep date
   and case across the row and put status and marker in tidy fixed slots.
4. `tests/test_frontend.py` — add a simple static check that the marker slot is
   always rendered (`test-marker-empty` in `app.js` and `style.css`) and the
   fixed track sizing is present; keep existing tests.
5. `tests/test_prompts.py` — add a test confirming both new rules reach every
   agent's messages (all 4 advocates and all 3 judges).
6. Run the full `pytest` suite and report; append the audit-log entry per
   AGENTS.md rule 6, recording the coding model as DeepSeek V4.1 Flash 1214
   via OpenRouter, with Verification and both commit hashes as TODO.
