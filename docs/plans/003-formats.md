# Plan 003: validation layer and tests

## Task

Create the validation layer and its tests (spec sections 5, 7 and 10). Do not create any other app modules yet.

## Plan

1. `requirements.txt`: pin project dependencies — `fastapi`, `uvicorn`, `httpx`, `psycopg[binary]`, `python-dotenv`, `pytest` (Pydantic comes transitively with FastAPI and is used in code).
2. `app/__init__.py` (empty) and `app/formats.py`:
   - `FormatError`, `validate_charge_sheet(data) -> list[str]`, `parse_advocate_output(text)`, `parse_judge_output(text, allowed_verdicts)`.
   - Charge sheet: check all section 5 fields present/non-empty, nested open questions, non-empty list items, exactly 2 verdicts, exactly 4 advocates (2 `defence`, 2 `prosecution`), unique ids, and all 14 advocate fields non-empty. Messages name the field.
   - Outputs: strip outer whitespace and one surrounding markdown fence, parse JSON, validate with Pydantic v2 models (`extra="ignore"`), convert errors to `FormatError` naming the field and problem. Required fields stay strictly validated; values are not repaired. Enforce exactly 3 points, ≤120 closing words (`split()`), verdict exact membership, ≥2 reasons, and non-empty strings/sub-fields. Whitespace-only counts as empty.
3. `tests/test_formats.py`: bundled charge sheet passes; one failure test per charge-sheet rule; valid advocate/judge outputs pass with and without fences; every listed failure (2 points, 4 points, 121-word closing, empty field, `"MOSTLY JUSTIFIED"`, lowercase verdict, 1 reason, text before JSON, invalid JSON); plus text after JSON and nested-empty checks; plus an extra `"confidence"` field on a valid judge output passing and being absent from the result.
4. After approval: create `.venv` with `python3.12` (system `python3` is 3.14), install `requirements.txt`, run `pytest`, report the full result, then draft the audit log entry with Verification and commit hashes as TODO.

## Approved decision

1. **Extra fields:** use `extra="ignore"` instead of `extra="forbid"` for the output models. An extra field must not fail an otherwise valid output (each failure costs a call from the 50-per-day quota). Required fields stay strictly validated, and the raw text is stored anyway (spec section 11). Test: a valid judge output with an extra `"confidence"` field passes, and the extra field is not in the returned result.
