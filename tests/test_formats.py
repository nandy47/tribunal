import copy
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.formats import (  # noqa: E402
    FormatError,
    parse_advocate_output,
    parse_judge_output,
    validate_charge_sheet,
)

CASE_PATH = ROOT / "cases" / "trb-js-001.json"
ALLOWED_VERDICTS = ["JUSTIFIED", "NOT JUSTIFIED"]


def load_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def words(count: int) -> str:
    return " ".join(f"word{index}" for index in range(count))


def advocate_output() -> dict[str, Any]:
    return {
        "position": "The killing was justified because it stopped a massacre.",
        "points": ["first point", "second point", "third point"],
        "strongest_point_against": {
            "objection": "Jon acted without any lawful process.",
            "answer": "No lawful process was left that could stop her.",
        },
        "doubt": "If Daenerys could have been restrained without killing her.",
        "closing": words(120),
    }


def judge_output() -> dict[str, Any]:
    return {
        "verdict": "JUSTIFIED",
        "main_principle": "Protect people from a danger that is close and clear.",
        "reasons": ["first reason", "second reason"],
        "strongest_objection": {
            "objection": "Jon used private violence.",
            "answer": "The facts show no public authority was able to act.",
        },
        "doubt": "If more killing was not likely, the verdict would flip.",
    }


def test_bundled_charge_sheet_is_valid() -> None:
    assert validate_charge_sheet(load_case()) == []


def test_charge_sheet_rejects_missing_field() -> None:
    case = load_case()
    del case["case_id"]
    problems = validate_charge_sheet(case)
    assert any("case_id" in problem for problem in problems)


def test_charge_sheet_rejects_empty_field() -> None:
    case = load_case()
    case["title"] = "   "
    problems = validate_charge_sheet(case)
    assert any("title" in problem for problem in problems)


def test_charge_sheet_rejects_wrong_number_of_allowed_verdicts() -> None:
    case = load_case()
    case["allowed_verdicts"] = ["JUSTIFIED"]
    problems = validate_charge_sheet(case)
    assert any("allowed_verdicts" in problem for problem in problems)


def test_charge_sheet_rejects_wrong_number_of_advocates() -> None:
    case = load_case()
    case["advocates"].pop()
    problems = validate_charge_sheet(case)
    assert any("advocates" in problem and "4" in problem for problem in problems)


def test_charge_sheet_rejects_unbalanced_sides() -> None:
    case = load_case()
    case["advocates"][2]["side"] = "defence"
    problems = validate_charge_sheet(case)
    assert any("defence" in problem and "prosecution" in problem for problem in problems)


def test_charge_sheet_rejects_duplicate_advocate_ids() -> None:
    case = load_case()
    case["advocates"][1]["id"] = case["advocates"][0]["id"]
    problems = validate_charge_sheet(case)
    assert any("unique" in problem and "id" in problem for problem in problems)


def test_charge_sheet_rejects_empty_advocate_field() -> None:
    case = load_case()
    case["advocates"][0]["task"] = ""
    problems = validate_charge_sheet(case)
    assert any("task" in problem for problem in problems)


def test_charge_sheet_rejects_empty_list_field() -> None:
    case = load_case()
    case["agreed_facts"] = []
    problems = validate_charge_sheet(case)
    assert any("agreed_facts" in problem for problem in problems)


def test_charge_sheet_rejects_empty_open_question_field() -> None:
    case = load_case()
    case["open_questions"][0]["text"] = "  "
    problems = validate_charge_sheet(case)
    assert any("open_questions[0].text" in problem for problem in problems)


def test_charge_sheet_rejects_invalid_side_value() -> None:
    case = load_case()
    case["advocates"][0]["side"] = "Defense"
    problems = validate_charge_sheet(case)
    assert any("advocates[0].side" in problem for problem in problems)


def test_advocate_output_is_valid() -> None:
    data = advocate_output()
    assert parse_advocate_output(json.dumps(data)) == data


@pytest.mark.parametrize("fence", ["```json", "```"])
def test_advocate_output_accepts_code_fence(fence: str) -> None:
    data = advocate_output()
    text = f"  \n{fence}\n{json.dumps(data)}\n```\n  "
    assert parse_advocate_output(text) == data


def test_advocate_output_accepts_120_word_closing() -> None:
    data = advocate_output()
    data["closing"] = words(120)
    assert parse_advocate_output(json.dumps(data)) == data


def test_advocate_output_rejects_two_points() -> None:
    data = advocate_output()
    data["points"] = ["first point", "second point"]
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(json.dumps(data))
    assert "points" in str(exc.value)


def test_advocate_output_rejects_four_points() -> None:
    data = advocate_output()
    data["points"].append("fourth point")
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(json.dumps(data))
    assert "points" in str(exc.value)


def test_advocate_output_rejects_121_word_closing() -> None:
    data = advocate_output()
    data["closing"] = words(121)
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(json.dumps(data))
    assert "closing" in str(exc.value)


def test_advocate_output_rejects_empty_field() -> None:
    data = advocate_output()
    data["position"] = " "
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(json.dumps(data))
    assert "position" in str(exc.value)


def test_advocate_output_rejects_empty_nested_field() -> None:
    data = advocate_output()
    data["strongest_point_against"]["answer"] = ""
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(json.dumps(data))
    assert "answer" in str(exc.value)


def test_advocate_output_rejects_text_before_json() -> None:
    text = "Here is my argument:\n" + json.dumps(advocate_output())
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(text)
    assert "JSON" in str(exc.value)


def test_advocate_output_rejects_text_after_json() -> None:
    text = json.dumps(advocate_output()) + "\nThat is my view."
    with pytest.raises(FormatError) as exc:
        parse_advocate_output(text)
    assert "JSON" in str(exc.value)


def test_advocate_output_rejects_invalid_json() -> None:
    with pytest.raises(FormatError) as exc:
        parse_advocate_output('{"position": "unfinished"')
    assert "JSON" in str(exc.value)


def test_advocate_output_rejects_text_after_code_fence() -> None:
    text = f"```json\n{json.dumps(advocate_output())}\n```\nExtra text."
    with pytest.raises(FormatError):
        parse_advocate_output(text)


def test_judge_output_is_valid() -> None:
    data = judge_output()
    assert parse_judge_output(json.dumps(data), ALLOWED_VERDICTS) == data


@pytest.mark.parametrize("fence", ["```json", "```"])
def test_judge_output_accepts_code_fence(fence: str) -> None:
    data = judge_output()
    text = f"{fence}\n{json.dumps(data)}\n```"
    assert parse_judge_output(text, ALLOWED_VERDICTS) == data


def test_judge_output_rejects_verdict_not_allowed() -> None:
    data = judge_output()
    data["verdict"] = "MOSTLY JUSTIFIED"
    with pytest.raises(FormatError) as exc:
        parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "verdict" in str(exc.value)


def test_judge_output_rejects_lowercase_verdict() -> None:
    data = judge_output()
    data["verdict"] = "justified"
    with pytest.raises(FormatError) as exc:
        parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "verdict" in str(exc.value)


def test_judge_output_rejects_one_reason() -> None:
    data = judge_output()
    data["reasons"] = ["only one reason"]
    with pytest.raises(FormatError) as exc:
        parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "reasons" in str(exc.value)


def test_judge_output_rejects_empty_field() -> None:
    data = judge_output()
    data["doubt"] = "   "
    with pytest.raises(FormatError) as exc:
        parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "doubt" in str(exc.value)


def test_judge_output_rejects_empty_nested_field() -> None:
    data = judge_output()
    data["strongest_objection"]["objection"] = ""
    with pytest.raises(FormatError) as exc:
        parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "objection" in str(exc.value)


def test_judge_output_rejects_text_before_json() -> None:
    text = "Ruling:\n" + json.dumps(judge_output())
    with pytest.raises(FormatError) as exc:
        parse_judge_output(text, ALLOWED_VERDICTS)
    assert "JSON" in str(exc.value)


def test_judge_output_rejects_invalid_json() -> None:
    with pytest.raises(FormatError) as exc:
        parse_judge_output('{"verdict": }', ALLOWED_VERDICTS)
    assert "JSON" in str(exc.value)


def test_judge_output_ignores_and_drops_extra_field() -> None:
    data = judge_output()
    data["confidence"] = "high"
    result = parse_judge_output(json.dumps(data), ALLOWED_VERDICTS)
    assert "confidence" not in result
    expected = copy.deepcopy(judge_output())
    assert result == expected
