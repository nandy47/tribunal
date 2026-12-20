from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError, ValidationInfo, field_validator


class FormatError(Exception):
    pass


class ObjectionAnswer(BaseModel):
    model_config = ConfigDict(extra="ignore")

    objection: str
    answer: str

    @field_validator("objection", "answer")
    @classmethod
    def _check_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value


class AdvocateOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    position: str
    points: list[str]
    strongest_point_against: ObjectionAnswer
    doubt: str
    closing: str

    @field_validator("position", "doubt")
    @classmethod
    def _check_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("points")
    @classmethod
    def _check_points(cls, points: list[str]) -> list[str]:
        if len(points) != 3:
            raise ValueError(f"must be exactly 3 points, got {len(points)}")
        if any(not point.strip() for point in points):
            raise ValueError("every point must be a non-empty string")
        return points

    @field_validator("closing")
    @classmethod
    def _check_closing(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        words = value.split()
        if len(words) > 120:
            raise ValueError(f"must be 120 words or fewer, got {len(words)}")
        return value


class JudgeOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str
    main_principle: str
    reasons: list[str]
    strongest_objection: ObjectionAnswer
    doubt: str

    @field_validator("verdict")
    @classmethod
    def _check_verdict(cls, value: str, info: ValidationInfo) -> str:
        allowed = info.context.get("allowed_verdicts") if info.context else None
        allowed_list = [str(item) for item in allowed] if allowed is not None else []
        if value not in allowed_list:
            choices = ", ".join(allowed_list) if allowed_list else "(none)"
            raise ValueError(f"must be exactly one of: {choices}; got {value!r}")
        return value

    @field_validator("main_principle", "doubt")
    @classmethod
    def _check_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value

    @field_validator("reasons")
    @classmethod
    def _check_reasons(cls, reasons: list[str]) -> list[str]:
        if len(reasons) < 2:
            raise ValueError(f"must have at least 2 reasons, got {len(reasons)}")
        if any(not reason.strip() for reason in reasons):
            raise ValueError("every reason must be a non-empty string")
        return reasons


_FENCE_PATTERN = re.compile(r"^```(?:json)?[ \t]*\r?\n?(.*?)\r?\n?```$", re.DOTALL)

_CHARGE_SHEET_TEXT_FIELDS = (
    "case_id",
    "title",
    "source",
    "defendant",
    "act",
    "question",
    "type_of_judgment",
    "note_to_judges",
)

_CHARGE_SHEET_STRING_LISTS = ("agreed_facts", "evidence_rules", "excluded_evidence")

_ADVOCATE_FIELDS = (
    "id",
    "name",
    "side",
    "label",
    "speaks_for",
    "task",
    "background",
    "values",
    "key_evidence",
    "how_to_argue",
    "must_admit",
    "blind_spots",
    "tone",
    "must_not",
)


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    match = _FENCE_PATTERN.fullmatch(stripped)
    if match is None:
        raise FormatError("text before or after the JSON object, or a malformed code fence")
    return match.group(1).strip()


def _parse_json_object(text: str) -> dict[str, Any]:
    candidate = _strip_code_fence(text)
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise FormatError(
            f"output must be one valid JSON object with no text before or after it: {exc.msg}"
        ) from exc
    if not isinstance(data, dict):
        raise FormatError("output must be a JSON object")
    return data


def _validation_error_message(error: ValidationError) -> str:
    messages: list[str] = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"])
        message = item["msg"]
        prefix = "Value error, "
        if message.startswith(prefix):
            message = message[len(prefix):]
        if item["type"] == "missing":
            message = "field is required"
        messages.append(f"{location}: {message}" if location else message)
    return "; ".join(messages)


def _check_string_field(
    container: dict[str, Any],
    field: str,
    prefix: str,
    problems: list[str],
) -> None:
    if field not in container:
        problems.append(f"{prefix}{field} is required")
        return
    value = container[field]
    if not isinstance(value, str):
        problems.append(f"{prefix}{field} must be a string")
    elif not value.strip():
        problems.append(f"{prefix}{field} must not be empty")


def _check_string_list(data: dict[str, Any], field: str, problems: list[str]) -> None:
    if field not in data:
        problems.append(f"{field} is required")
        return
    value = data[field]
    if not isinstance(value, list):
        problems.append(f"{field} must be a list")
        return
    if not value:
        problems.append(f"{field} must not be empty")
        return
    for index, item in enumerate(value):
        if not isinstance(item, str):
            problems.append(f"{field}[{index}] must be a string")
        elif not item.strip():
            problems.append(f"{field}[{index}] must not be empty")


def _check_allowed_verdicts(data: dict[str, Any], problems: list[str]) -> None:
    if "allowed_verdicts" not in data:
        problems.append("allowed_verdicts is required")
        return
    value = data["allowed_verdicts"]
    if not isinstance(value, list):
        problems.append("allowed_verdicts must be a list")
        return
    if len(value) != 2:
        problems.append("allowed_verdicts must contain exactly 2 verdicts")
    for index, item in enumerate(value):
        if not isinstance(item, str):
            problems.append(f"allowed_verdicts[{index}] must be a string")
        elif not item.strip():
            problems.append(f"allowed_verdicts[{index}] must not be empty")


def _check_open_questions(data: dict[str, Any], problems: list[str]) -> None:
    if "open_questions" not in data:
        problems.append("open_questions is required")
        return
    value = data["open_questions"]
    if not isinstance(value, list):
        problems.append("open_questions must be a list")
        return
    if not value:
        problems.append("open_questions must not be empty")
        return
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            problems.append(f"open_questions[{index}] must be an object")
            continue
        for field in ("name", "text"):
            _check_string_field(item, field, f"open_questions[{index}].", problems)


def _check_advocates(data: dict[str, Any], problems: list[str]) -> None:
    if "advocates" not in data:
        problems.append("advocates is required")
        return
    value = data["advocates"]
    if not isinstance(value, list):
        problems.append("advocates must be a list")
        return
    if len(value) != 4:
        problems.append("advocates must contain exactly 4 profiles")

    side_counts = {"defence": 0, "prosecution": 0}
    seen_ids: set[str] = set()

    for index, advocate in enumerate(value):
        if not isinstance(advocate, dict):
            problems.append(f"advocates[{index}] must be an object")
            continue
        prefix = f"advocates[{index}]."
        for field in _ADVOCATE_FIELDS:
            _check_string_field(advocate, field, prefix, problems)

        side = advocate.get("side")
        if isinstance(side, str) and side.strip():
            if side not in side_counts:
                problems.append(f"{prefix}side must be 'defence' or 'prosecution'")
            else:
                side_counts[side] += 1

        advocate_id = advocate.get("id")
        if isinstance(advocate_id, str) and advocate_id.strip():
            if advocate_id in seen_ids:
                problems.append(f"{prefix}id must be unique; duplicate '{advocate_id}'")
            seen_ids.add(advocate_id)

    if len(value) == 4 and (
        side_counts["defence"] != 2 or side_counts["prosecution"] != 2
    ):
        problems.append(
            "advocates must have exactly 2 with side 'defence' and 2 with side 'prosecution'"
        )


def validate_charge_sheet(data: Any) -> list[str]:
    if not isinstance(data, dict):
        return ["charge sheet must be a JSON object"]

    problems: list[str] = []
    for field in _CHARGE_SHEET_TEXT_FIELDS:
        _check_string_field(data, field, "", problems)
    _check_allowed_verdicts(data, problems)
    for field in _CHARGE_SHEET_STRING_LISTS:
        _check_string_list(data, field, problems)
    _check_open_questions(data, problems)
    _check_advocates(data, problems)
    return problems


def parse_advocate_output(text: str) -> dict[str, Any]:
    data = _parse_json_object(text)
    try:
        output = AdvocateOutput.model_validate(data)
    except ValidationError as exc:
        raise FormatError(_validation_error_message(exc)) from exc
    return output.model_dump()


def parse_judge_output(text: str, allowed_verdicts: list[str]) -> dict[str, Any]:
    data = _parse_json_object(text)
    try:
        output = JudgeOutput.model_validate(
            data,
            context={"allowed_verdicts": allowed_verdicts},
        )
    except ValidationError as exc:
        raise FormatError(_validation_error_message(exc)) from exc
    return output.model_dump()
