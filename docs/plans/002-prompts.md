# Plan 002: prompt files

## Task

Create the prompt files the agents will use. Only create files in `prompts/`; no Python code.

## Plan

1. `prompts/judges/judge_a_duty.md`, `prompts/judges/judge_b_harm.md`, `prompts/judges/judge_c_power.md`: one file per judge from Assets 06–08 — title, "Judge profile based on …", Main focus, the three-book table, Questions this judge must ask, What matters most, Limits, Your ruling. Content copied word for word; markdown headings and tables used only for structure.
2. `prompts/shared_rules.md`: the conduct rules from `docs/spec.md` section 8, written as short direct instructions to an agent. Case-specific evidence rules are not repeated; they come from the charge sheet.
3. `prompts/advocate_format.md`: the section 7 advocate JSON schema, the instruction to return only one JSON object with no surrounding text, and all rules (exactly 3 points, every field non-empty, closing of 120 words or fewer), using the asset pack's "Required advocate output" descriptions.
4. `prompts/judge_format.md`: the section 7 judge JSON schema, the same JSON-only instruction, and all rules (verdict exactly one of the charge sheet's `allowed_verdicts`, at least 2 reasons, every field non-empty), using the asset pack's "Required judge output" descriptions.
5. Verify the files and compare copied judge text against the asset pack. Run `pytest` if tests exist.
6. Save this plan and draft the audit log entry.

## Approved decisions

1. **Book tables:** keep them as markdown tables with the same headers and cell text, not flattened to prose.
2. **Judge verdicts:** `prompts/judge_format.md` does not hard-code the verdicts. The placeholder `{{allowed_verdicts}}` is used wherever the allowed verdicts are named, and the placeholder is noted in one line at the top of the file. `app/prompts.py` will fill it from the charge sheet later.
