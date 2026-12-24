import json
import sys
from functools import partial
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Config  # noqa: E402
from app.formats import parse_advocate_output, parse_judge_output  # noqa: E402
from app.llm import AgentResult, call_agent  # noqa: E402

ALLOWED_VERDICTS = ["JUSTIFIED", "NOT JUSTIFIED"]
MESSAGES = [{"role": "user", "content": "test messages"}]
API_KEY = "sk-or-test-secret-value"
PRIMARY_MODEL = "primary-model"
FALLBACK_MODEL = "fallback-model"

ADVOCATE_OUTPUT: dict[str, Any] = {
    "position": "The killing was justified because it stopped a massacre.",
    "points": ["first point", "second point", "third point"],
    "strongest_point_against": {
        "objection": "Jon acted without any lawful process.",
        "answer": "No lawful process was left that could stop her.",
    },
    "doubt": "If Daenerys could have been restrained without killing her.",
    "closing": "A short closing argument within the limit.",
}

JUDGE_OUTPUT: dict[str, Any] = {
    "verdict": "JUSTIFIED",
    "main_principle": "Protect people from a close and clear danger.",
    "reasons": ["first reason", "second reason"],
    "strongest_objection": {
        "objection": "Jon used private violence.",
        "answer": "The facts show no public authority could act.",
    },
    "doubt": "If more killing was not likely, the verdict would flip.",
}


def make_config(**overrides: Any) -> Config:
    values: dict[str, Any] = {
        "openrouter_api_key": API_KEY,
        "database_url": None,
        "tribunal_model": PRIMARY_MODEL,
        "tribunal_fallback_model": FALLBACK_MODEL,
        "v2_models": {},
        "test_mode": False,
    }
    values.update(overrides)
    return Config(**values)


def chat_response(
    content: str,
    *,
    status: int = 200,
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
    cost: float | None = 0.001,
) -> httpx.Response:
    usage: dict[str, Any] = {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
    }
    if cost is not None:
        usage["cost"] = cost
    return httpx.Response(
        status,
        json={"choices": [{"message": {"content": content}}], "usage": usage},
    )


def make_client(handler: Callable[[httpx.Request], httpx.Response]) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def request_body(request: httpx.Request) -> dict[str, Any]:
    return json.loads(request.content)


def test_success_on_first_model() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return chat_response(json.dumps(ADVOCATE_OUTPUT))

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.output == ADVOCATE_OUTPUT
    assert result.model_used == PRIMARY_MODEL
    assert result.fallback_used is False
    assert result.failure_reason is None
    assert result.test_mode is False
    assert len(result.calls) == 1
    assert len(requests) == 1

    record = result.calls[0]
    assert record.agent_id == "jon"
    assert record.attempt == 1
    assert record.model == PRIMARY_MODEL
    assert record.prompt_tokens == 10
    assert record.completion_tokens == 5
    assert record.cost_usd == 0.001
    assert record.outcome == "ok"
    assert record.error_message is None
    assert record.raw_text == json.dumps(ADVOCATE_OUTPUT)
    assert record.latency_ms >= 0

    body = request_body(requests[0])
    assert body["model"] == PRIMARY_MODEL
    assert body["usage"] == {"include": True}


def test_cost_is_zero_when_not_given() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return chat_response(json.dumps(ADVOCATE_OUTPUT), cost=None)

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.calls[0].cost_usd == 0.0


def test_invalid_format_then_fallback_succeeds() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model = request_body(request)["model"]
        models.append(model)
        if model == PRIMARY_MODEL:
            return chat_response("this is not JSON")
        return chat_response(json.dumps(ADVOCATE_OUTPUT))

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.output == ADVOCATE_OUTPUT
    assert result.model_used == FALLBACK_MODEL
    assert result.fallback_used is True
    assert result.failure_reason is None
    assert models == [PRIMARY_MODEL, FALLBACK_MODEL]
    assert [record.outcome for record in result.calls] == ["invalid_format", "ok"]
    assert result.calls[0].raw_text == "this is not JSON"
    assert result.calls[0].error_message
    assert result.calls[1].attempt == 2
    assert result.calls[1].model == FALLBACK_MODEL


def test_rate_limit_goes_straight_to_fallback() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model = request_body(request)["model"]
        models.append(model)
        if model == PRIMARY_MODEL:
            return httpx.Response(429, json={"error": {"message": "rate limited"}})
        return chat_response(json.dumps(ADVOCATE_OUTPUT))

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.model_used == FALLBACK_MODEL
    assert result.fallback_used is True
    assert models == [PRIMARY_MODEL, FALLBACK_MODEL]
    assert models.count(PRIMARY_MODEL) == 1
    assert result.calls[0].outcome == "rate_limited"
    assert result.calls[0].error_message == "rate limit reached"


def test_both_attempts_fail() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return chat_response("still not JSON")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "failed"
    assert result.output is None
    assert result.model_used is None
    assert result.failure_reason
    assert "required format" in result.failure_reason
    assert len(result.calls) == 2
    assert all(record.outcome == "invalid_format" for record in result.calls)
    assert result.calls[-1].model == FALLBACK_MODEL


def test_timeout_is_recorded_as_timeout() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        model = request_body(request)["model"]
        models.append(model)
        if model == PRIMARY_MODEL:
            raise httpx.ReadTimeout("timed out")
        return chat_response(json.dumps(ADVOCATE_OUTPUT))

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.fallback_used is True
    assert result.model_used == FALLBACK_MODEL
    assert models == [PRIMARY_MODEL, FALLBACK_MODEL]
    assert result.calls[0].outcome == "timeout"
    assert result.calls[1].outcome == "ok"


def test_timeout_on_both_attempts_fails_with_reason() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert result.status == "failed"
    assert result.output is None
    assert result.failure_reason
    assert "too long" in result.failure_reason
    assert [record.outcome for record in result.calls] == ["timeout", "timeout"]


def test_test_mode_makes_no_network_call() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("test mode must not use the network")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(openrouter_api_key="", test_mode=True),
            client=client,
        )

    assert result.test_mode is True
    assert result.status == "ok"
    assert result.model_used == "test-mode"
    assert result.output is not None
    assert result.output["position"].startswith("TEST DATA:")
    assert result.calls[0].raw_text.startswith("{")


@pytest.mark.parametrize("agent_id", ["jon", "tyrion", "daenerys", "grey-worm"])
def test_test_mode_advocate_fixtures_are_valid(agent_id: str) -> None:
    result = call_agent(
        "advocate",
        agent_id,
        MESSAGES,
        parse_advocate_output,
        model=PRIMARY_MODEL,
        fallback_model=FALLBACK_MODEL,
        config=make_config(openrouter_api_key="", test_mode=True),
    )

    assert result.test_mode is True
    assert result.status == "ok"
    assert result.output is not None
    assert result.output["position"].startswith("TEST DATA:")
    assert result.output["doubt"].startswith("TEST DATA:")
    assert result.output["closing"].startswith("TEST DATA:")
    assert all(point.startswith("TEST DATA:") for point in result.output["points"])
    objection = result.output["strongest_point_against"]
    assert objection["objection"].startswith("TEST DATA:")
    assert objection["answer"].startswith("TEST DATA:")


@pytest.mark.parametrize(
    "agent_id,verdict",
    [
        ("judge_a_duty", "JUSTIFIED"),
        ("judge_b_harm", "JUSTIFIED"),
        ("judge_c_power", "NOT JUSTIFIED"),
    ],
)
def test_test_mode_judge_fixtures_are_valid(agent_id: str, verdict: str) -> None:
    parse = partial(parse_judge_output, allowed_verdicts=ALLOWED_VERDICTS)

    result = call_agent(
        "judge",
        agent_id,
        MESSAGES,
        parse,
        model=PRIMARY_MODEL,
        fallback_model=FALLBACK_MODEL,
        config=make_config(openrouter_api_key="", test_mode=True),
    )

    assert result.test_mode is True
    assert result.status == "ok"
    assert result.output is not None
    assert result.output["verdict"] == verdict
    assert result.output["main_principle"].startswith("TEST DATA:")
    assert result.output["doubt"].startswith("TEST DATA:")
    assert all(reason.startswith("TEST DATA:") for reason in result.output["reasons"])
    objection = result.output["strongest_objection"]
    assert objection["objection"].startswith("TEST DATA:")
    assert objection["answer"].startswith("TEST DATA:")


def test_api_key_never_appears_in_records_or_errors() -> None:
    secret = "sk-or-super-secret-api-key"
    sent_auth_headers: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent_auth_headers.append(request.headers.get("authorization"))
        return httpx.Response(500, text=f"server error echoing {secret}")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(openrouter_api_key=secret),
            client=client,
        )

    assert sent_auth_headers
    assert sent_auth_headers[0] == f"Bearer {secret}"
    assert result.status == "failed"
    assert result.output is None
    combined = repr(result.calls) + repr(result.failure_reason)
    assert secret not in combined


def test_api_key_never_appears_in_invalid_format_records() -> None:
    secret = "sk-or-super-secret-api-key"

    def handler(request: httpx.Request) -> httpx.Response:
        return chat_response(json.dumps(ADVOCATE_OUTPUT | {"points": ["one"]}))

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(openrouter_api_key=secret),
            client=client,
        )

    assert result.status == "failed"
    combined = repr(result.calls) + repr(result.failure_reason)
    assert secret not in combined


def test_caller_supplied_model_is_used_for_judge() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        models.append(request_body(request)["model"])
        return chat_response(json.dumps(JUDGE_OUTPUT))

    with make_client(handler) as client:
        result = call_agent(
            "judge",
            "judge_a_duty",
            MESSAGES,
            partial(parse_judge_output, allowed_verdicts=ALLOWED_VERDICTS),
            model="judge-model",
            fallback_model=None,
            config=make_config(),
            client=client,
        )

    assert result.status == "ok"
    assert result.model_used == "judge-model"
    assert models == ["judge-model"]


def test_no_fallback_fails_after_one_attempt_on_rate_limit() -> None:
    models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        models.append(request_body(request)["model"])
        return httpx.Response(429, json={"error": {"message": "rate limited"}})

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model="only-model",
            fallback_model=None,
            config=make_config(),
            client=client,
        )

    assert result.status == "failed"
    assert result.output is None
    assert result.model_used is None
    assert result.fallback_used is False
    assert len(result.calls) == 1
    assert models == ["only-model"]
    assert result.calls[0].model == "only-model"
    assert result.calls[0].outcome == "rate_limited"
    assert "only-model" in (result.failure_reason or "")
    assert "rate limit reached" in (result.failure_reason or "")


def test_no_fallback_fails_after_one_attempt_on_invalid_format() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return chat_response("this is not JSON")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model="only-model",
            fallback_model=None,
            config=make_config(),
            client=client,
        )

    assert result.status == "failed"
    assert result.output is None
    assert result.fallback_used is False
    assert len(requests) == 1
    assert len(result.calls) == 1
    assert result.calls[0].outcome == "invalid_format"
    assert "required format" in (result.failure_reason or "")


def test_unknown_role_raises() -> None:
    with pytest.raises(ValueError):
        call_agent(
            "clerk",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
        )


def test_failed_result_has_expected_shape() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="unavailable")

    with make_client(handler) as client:
        result = call_agent(
            "advocate",
            "jon",
            MESSAGES,
            parse_advocate_output,
            model=PRIMARY_MODEL,
            fallback_model=FALLBACK_MODEL,
            config=make_config(),
            client=client,
        )

    assert isinstance(result, AgentResult)
    assert result.status == "failed"
    assert result.output is None
    assert result.fallback_used is True
    assert len(result.calls) == 2
    assert all(record.outcome == "error" for record in result.calls)
    assert all("503" in (record.error_message or "") for record in result.calls)
