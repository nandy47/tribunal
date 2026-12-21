from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping

ROOT = Path(__file__).resolve().parents[1]
PROMPTS_DIR = ROOT / "prompts"

JUDGE_IDS = ("judge_a_duty", "judge_b_harm", "judge_c_power")
_SIDE_ORDER = {"defence": 0, "prosecution": 1}
_COMMENT_PATTERN = re.compile(r"<!--.*?-->", re.DOTALL)
_PLACEHOLDER = "{{allowed_verdicts}}"


class PromptError(Exception):
    pass


def _read_prompt(relative_path: str) -> str:
    path = PROMPTS_DIR / relative_path
    if not path.is_file():
        raise PromptError(f"prompt file is missing: {relative_path}")
    text = path.read_text(encoding="utf-8")
    return _COMMENT_PATTERN.sub("", text).strip()


def _allowed_verdicts_text(charge_sheet: Mapping[str, Any]) -> str:
    verdicts = charge_sheet.get("allowed_verdicts") or []
    if not verdicts:
        raise PromptError("charge sheet has no allowed_verdicts")
    return " or ".join(f'"{verdict}"' for verdict in verdicts)


def _fill_placeholders(text: str, charge_sheet: Mapping[str, Any]) -> str:
    filled = text.replace(_PLACEHOLDER, _allowed_verdicts_text(charge_sheet))
    if _PLACEHOLDER in filled:
        raise PromptError(f"{_PLACEHOLDER} was not filled")
    return filled


def _charge_sheet_text(charge_sheet: Mapping[str, Any]) -> str:
    data = {key: value for key, value in charge_sheet.items() if key != "advocates"}
    return json.dumps(data, indent=2, ensure_ascii=False)


def _find_advocate(charge_sheet: Mapping[str, Any], advocate_id: str) -> dict[str, Any]:
    for advocate in charge_sheet.get("advocates") or []:
        if advocate.get("id") == advocate_id:
            return advocate
    raise PromptError(f"charge sheet has no advocate with id {advocate_id!r}")


def _messages(system_text: str, user_sections: list[str]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_text},
        {"role": "user", "content": "\n\n".join(user_sections)},
    ]


def _advocate_outputs_text(
    charge_sheet: Mapping[str, Any],
    advocate_outputs: Mapping[str, dict[str, Any]],
) -> str:
    profiles = list(charge_sheet.get("advocates") or [])
    if len(profiles) != 4:
        raise PromptError(f"charge sheet must have exactly 4 advocates, got {len(profiles)}")

    ordered = sorted(profiles, key=lambda profile: _SIDE_ORDER.get(profile.get("side"), 99))

    blocks: list[str] = []
    for profile in ordered:
        advocate_id = profile.get("id")
        if advocate_id not in advocate_outputs:
            raise PromptError(f"missing output for advocate {advocate_id!r}")
        label = f"### {profile.get('name')} ({profile.get('side')})"
        body = json.dumps(advocate_outputs[advocate_id], indent=2, ensure_ascii=False)
        blocks.append(f"{label}\n\n{body}")

    return "## Advocate arguments\n\n" + "\n\n".join(blocks)


def build_advocate_messages(
    charge_sheet: Mapping[str, Any],
    advocate_id: str,
) -> list[dict[str, str]]:
    profile = _find_advocate(charge_sheet, advocate_id)
    shared_rules = _read_prompt("shared_rules.md")
    advocate_format = _fill_placeholders(_read_prompt("advocate_format.md"), charge_sheet)

    sections = [
        f"## Your profile\n\n{json.dumps(profile, indent=2, ensure_ascii=False)}",
        f"## Charge sheet\n\n{_charge_sheet_text(charge_sheet)}",
        advocate_format,
    ]
    return _messages(shared_rules, sections)


def build_judge_messages(
    charge_sheet: Mapping[str, Any],
    judge_id: str,
    advocate_outputs: Mapping[str, dict[str, Any]],
) -> list[dict[str, str]]:
    if judge_id not in JUDGE_IDS:
        raise PromptError(f"unknown judge {judge_id!r}; expected one of: {', '.join(JUDGE_IDS)}")

    shared_rules = _read_prompt("shared_rules.md")
    judge_profile = _read_prompt(f"judges/{judge_id}.md")
    judge_format = _fill_placeholders(_read_prompt("judge_format.md"), charge_sheet)
    outputs_section = _advocate_outputs_text(charge_sheet, advocate_outputs)

    sections = [
        judge_profile,
        f"## Charge sheet\n\n{_charge_sheet_text(charge_sheet)}",
        outputs_section,
        judge_format,
    ]
    return _messages(shared_rules, sections)
