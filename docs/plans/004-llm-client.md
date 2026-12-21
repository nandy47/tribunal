# Plan 004: config, prompt assembly and model client

## Task

Build the configuration reader, prompt assembly and the single model client, with
tests (spec sections 6, 9, 10, 11 and 12). No real model calls in this task.

## Plan

1. `app/config.py`: the only module that reads environment variables (via
   `python-dotenv`). A `Config` dataclass with `openrouter_api_key`,
   `database_url`, `tribunal_model`, `tribunal_fallback_model`, `advocate_model`,
   `judge_model`, `test_mode`, plus `model_for_role(role)`.
   `load_config(load_env_file=True)` resolves blank `ADVOCATE_MODEL` /
   `JUDGE_MODEL` to `TRIBUNAL_MODEL`, parses `TEST_MODE` (default false), requires
   `OPENROUTER_API_KEY` unless test mode, and leaves `DATABASE_URL` optional.
   `ConfigError` messages never contain a secret.
2. `app/prompts.py`: builds chat messages from `prompts/` and the charge sheet.
   HTML comments are stripped before use. `{{allowed_verdicts}}` is filled as
   `"JUSTIFIED" or "NOT JUSTIFIED"`. Advocate messages contain the shared rules,
   that advocate's own profile, the charge sheet without any advocate profiles,
   and the advocate output format. Judge messages contain the shared rules, that
   judge's own profile, the charge sheet without advocate profiles, all 4
   advocate outputs labelled by name and side in the order defence, defence,
   prosecution, prosecution, and the judge output format. The judge builder
   accepts only advocate outputs. Judges are fixed: `judge_a_duty`,
   `judge_b_harm`, `judge_c_power`.
3. `app/llm.py`: the only module that calls a model (OpenRouter chat completions
   via `httpx`). `call_agent(role, agent_id, messages, parse)` attempts the role's
   model, then the fallback model once. 90 s timeout. A 429 is never retried on
   the same model. Invalid format, error or timeout also go to the fallback. One
   `CallRecord` per attempt. Results carry status, validated output (only on ok),
   model used, fallback-used flag, plain failure reason, the call records, and a
   `test_mode` flag. TEST_MODE makes no network call and returns canned outputs
   from `tests/fixtures/<agent_id>.json` through the same parse function.
4. `tests/fixtures/`: one valid canned output per agent (`jon`, `tyrion`,
   `daenerys`, `grey-worm`, `judge_a_duty`, `judge_b_harm`, `judge_c_power`).
   Every free-text field starts with `"TEST DATA:"`.
5. Tests (pytest, no network, `httpx.MockTransport`, no new dependencies): config,
   prompt assembly and the model client as listed in the task.
6. After approval: write the code and tests, run the full `pytest` suite and
   report the result, then draft the audit log entry.

## Approved decisions

1. **No model defaults in code.** The specification says models come from
   environment variables, never code. If `TRIBUNAL_MODEL` or
   `TRIBUNAL_FALLBACK_MODEL` is missing or blank, `load_config` raises
   `ConfigError` naming the variable. Tests set them explicitly.
2. **Fixture verdict exception.** `parse_judge_output` requires `verdict` to be
   exactly one allowed value, so the fixture `verdict` stays an exact allowed
   value. Every other free-text field starts with `"TEST DATA:"`, and the
   `test_mode` flag plus the banner carry the label. Panel split:
   `judge_a_duty` and `judge_b_harm` rule `JUSTIFIED`; `judge_c_power` rules
   `NOT JUSTIFIED`.
3. **Additional prompt tests.** An advocate's messages contain its own profile;
   a judge's messages contain its own profile and neither of the other two
   judges' profiles.
4. **Usage accounting.** The OpenRouter request asks for usage accounting with
   `usage: {"include": true}` so token counts and cost are returned; `cost_usd`
   is recorded as 0 when the response does not give it.
