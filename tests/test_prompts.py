import inspect
import json
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.prompts import (  # noqa: E402
    JUDGE_IDS,
    PromptError,
    build_advocate_messages,
    build_judge_messages,
)

CASE_PATH = ROOT / "cases" / "trb-js-001.json"
ALLOWED_VERDICTS = ["JUSTIFIED", "NOT JUSTIFIED"]
JUDGE_MARKERS = {
    "judge_a_duty": "# Judge A — Duty and Right",
    "judge_b_harm": "# Judge B — Harm and Liberty",
    "judge_c_power": "# Judge C — Power and Responsibility",
}


def load_case() -> dict[str, Any]:
    return json.loads(CASE_PATH.read_text(encoding="utf-8"))


def advocate_profile(case: dict[str, Any], advocate_id: str) -> dict[str, Any]:
    for advocate in case["advocates"]:
        if advocate["id"] == advocate_id:
            return advocate
    raise AssertionError(f"missing advocate {advocate_id}")


def message_text(messages: list[dict[str, str]]) -> str:
    return "\n\n".join(message["content"] for message in messages)


def output_with_marker(marker: str) -> dict[str, Any]:
    return {
        "position": marker,
        "points": [f"{marker}-1", f"{marker}-2", f"{marker}-3"],
        "strongest_point_against": {
            "objection": f"{marker}-objection",
            "answer": f"{marker}-answer",
        },
        "doubt": f"{marker}-doubt",
        "closing": f"{marker}-closing",
    }


def all_advocate_outputs() -> dict[str, dict[str, Any]]:
    return {
        "jon": output_with_marker("MARKER-JON"),
        "tyrion": output_with_marker("MARKER-TYRION"),
        "daenerys": output_with_marker("MARKER-DAENERYS"),
        "grey-worm": output_with_marker("MARKER-GREY-WORM"),
    }


def test_html_comments_are_stripped() -> None:
    case = load_case()
    messages = build_judge_messages(case, "judge_a_duty", all_advocate_outputs())
    text = message_text(messages)

    assert "<!--" not in text
    assert "-->" not in text
    assert "HTML comments are stripped" not in text


def test_allowed_verdicts_placeholder_is_filled() -> None:
    case = load_case()
    messages = build_judge_messages(case, "judge_a_duty", all_advocate_outputs())
    text = message_text(messages)

    assert "{{allowed_verdicts}}" not in text
    assert '"JUSTIFIED" or "NOT JUSTIFIED"' in text


def test_advocate_messages_contain_own_profile_only() -> None:
    case = load_case()
    own = advocate_profile(case, "jon")
    messages = build_advocate_messages(case, "jon")
    text = message_text(messages)

    assert own["background"] in text
    assert own["must_admit"] in text

    for other_id in ("tyrion", "daenerys", "grey-worm"):
        other = advocate_profile(case, other_id)
        assert other["background"] not in text
        assert other["must_admit"] not in text


def test_advocate_messages_include_charge_sheet_without_profiles() -> None:
    case = load_case()
    text = message_text(build_advocate_messages(case, "jon"))

    assert case["act"] in text
    assert case["question"] in text
    assert '"advocates"' not in text


def test_judge_messages_contain_own_profile_only() -> None:
    case = load_case()
    outputs = all_advocate_outputs()

    for judge_id in JUDGE_IDS:
        text = message_text(build_judge_messages(case, judge_id, outputs))
        assert JUDGE_MARKERS[judge_id] in text
        for other_id in JUDGE_IDS:
            if other_id == judge_id:
                continue
            assert JUDGE_MARKERS[other_id] not in text


def test_judge_messages_contain_all_outputs_in_fixed_order() -> None:
    case = load_case()
    messages = build_judge_messages(case, "judge_a_duty", all_advocate_outputs())
    text = message_text(messages)

    markers = [
        "MARKER-JON",
        "MARKER-TYRION",
        "MARKER-DAENERYS",
        "MARKER-GREY-WORM",
    ]
    positions = [text.index(marker) for marker in markers]
    assert positions == sorted(positions)

    assert "Jon Snow (defence)" in text
    assert "Tyrion Lannister (defence)" in text
    assert "Daenerys Targaryen (prosecution)" in text
    assert "Grey Worm (prosecution)" in text


def test_judge_builder_takes_only_advocate_outputs() -> None:
    parameters = list(inspect.signature(build_judge_messages).parameters)
    assert parameters == ["charge_sheet", "judge_id", "advocate_outputs"]


def test_judge_messages_exclude_advocate_profiles() -> None:
    case = load_case()
    text = message_text(build_judge_messages(case, "judge_b_harm", all_advocate_outputs()))

    assert '"advocates"' not in text
    for advocate in case["advocates"]:
        assert advocate["background"] not in text
        assert advocate["must_not"] not in text


def test_missing_advocate_output_raises() -> None:
    case = load_case()
    outputs = all_advocate_outputs()
    del outputs["grey-worm"]

    with pytest.raises(PromptError) as exc:
        build_judge_messages(case, "judge_c_power", outputs)

    assert "grey-worm" in str(exc.value)


def test_unknown_judge_raises() -> None:
    case = load_case()
    with pytest.raises(PromptError):
        build_judge_messages(case, "judge_d_unknown", all_advocate_outputs())


def test_unknown_advocate_raises() -> None:
    case = load_case()
    with pytest.raises(PromptError):
        build_advocate_messages(case, "nobody")


NEW_SHARED_RULES = (
    "Do not state numbers of deaths, people or places unless the agreed facts give them. "
    "Describe scale in words such as many or very many.",
    "Do not claim that anyone had armies, allies, time or options unless the agreed facts "
    "or the TV series show it. If you are inferring, say that it is an inference.",
)


def test_new_shared_rules_reach_every_agent() -> None:
    case = load_case()
    outputs = all_advocate_outputs()
    messages = [
        build_advocate_messages(case, advocate["id"])
        for advocate in case["advocates"]
    ]
    messages.extend(
        build_judge_messages(case, judge_id, outputs) for judge_id in JUDGE_IDS
    )
    for agent_messages in messages:
        text = message_text(agent_messages)
        for rule in NEW_SHARED_RULES:
            assert rule in text
