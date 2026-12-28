# Definition of done: check

Checked on 28 December 2026 against the live app at https://tribunal-unnn.onrender.com and the public repository https://github.com/nandy47/tribunal. The items are those in `docs/spec.md`, section 15, plus item 7 from section 18.

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | The user submits a charge sheet in the agreed format, or chooses TRB-JS-001. | Met | Runs 7 and 9 used TRB-JS-001. Submitting a broken charge sheet on the live site was rejected before any model call, with every missing field listed: `dod-1-invalid-charge-sheet.png`. The API tests cover valid submitted charge sheets. |
| 2 | 4 advocates and 3 judges run separately; no judge sees another judge's ruling. | Met | The workflow tests in `tests/test_workflow.py` (OpenCode run 6, recorded in `docs/audit-log.md`). Each real run made 7 separate calls (run pages, Budget section). |
| 3 | Each output follows the required format, checked by the app. | Met | Validation tests in `tests/test_formats.py`, with the mutation check on the word limit recorded for OpenCode run 3. Every output in runs 7 and 9 passed validation. |
| 4 | The result page shows the 3 verdicts side by side, never combined. | Met | The live page shows the three judges in three columns, each with its own verdict, under the line "These are three separate rulings. They are not combined": `dod-4-judges-side-by-side.png`. The front-end tests reject any tally; the "majority" mutation check is recorded for the front-end runs (OpenCode runs 8 and 9). |
| 5 | A failed run is shown as a failure, never as a verdict. | Met | Run 6 failed on a rate limit at the first advocate; the page shows "Run failed" with the reason, and no judge ran: `run-6-version-1-rate-limit.pdf`. |
| 6 | The app is deployed, and the repository is public with its audit trail. | Met | The live URL above. The repository opens in a private browser window without signing in. The audit trail is `docs/audit-log.md`, with the approved plans in `docs/plans/`. |
| 7 | Both versions run from the same deployed app; a version 2 run's protocol shows seven distinct models, one per participant. | Met | Run 9 (version 1): `run-9-version-1.pdf`. Run 7 (version 2), whose Models used list names seven different models: `run-7-version-2.pdf`. |

Test suite at the time of the check: 130 passed.
