from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from app.config import Config, load_config
from app.formats import FormatError

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
REQUEST_TIMEOUT_SECONDS = 90.0
ROOT = Path(__file__).resolve().parents[1]
FIXTURES_DIR = ROOT / "tests" / "fixtures"

ParseFunction = Callable[[str], dict[str, Any]]

_OUTCOMES = ("ok", "error", "invalid_format", "rate_limited", "timeout")


class ModelError(Exception):
    pass


@dataclass
class CallRecord:
    agent_id: str
    attempt: int
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost_usd: float
    latency_ms: int
    outcome: str
    error_message: str | None
    raw_text: str | None


@dataclass
class AgentResult:
    role: str
    agent_id: str
    status: str
    output: dict[str, Any] | None
    model_used: str | None
    fallback_used: bool
    failure_reason: str | None
    calls: list[CallRecord]
    test_mode: bool


def _redact(text: str | None, secret: str) -> str | None:
    if text is None or not secret:
        return text
    return text.replace(secret, "[redacted]")


def _latency_ms(started: float) -> int:
    return int(round((time.perf_counter() - started) * 1000))


def _as_int(value: Any) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _payload(model: str, messages: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "model": model,
        "messages": messages,
        "usage": {"include": True},
    }


def _record(
    *,
    agent_id: str,
    attempt: int,
    model: str,
    latency_ms: int,
    outcome: str,
    error_message: str | None = None,
    raw_text: str | None = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    cost_usd: float = 0.0,
) -> CallRecord:
    if outcome not in _OUTCOMES:
        raise ValueError(f"unknown outcome {outcome!r}")
    return CallRecord(
        agent_id=agent_id,
        attempt=attempt,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        outcome=outcome,
        error_message=error_message,
        raw_text=raw_text,
    )


def _attempt(
    http: httpx.Client,
    *,
    agent_id: str,
    attempt: int,
    model: str,
    messages: list[dict[str, str]],
    parse: ParseFunction,
    api_key: str,
) -> tuple[CallRecord, dict[str, Any] | None]:
    started = time.perf_counter()
    try:
        response = http.post(
            OPENROUTER_URL,
            json=_payload(model, messages),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
        )
    except httpx.TimeoutException:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=_latency_ms(started),
                outcome="timeout",
                error_message="the model took too long to answer",
            ),
            None,
        )
    except httpx.HTTPError as exc:
        message = _redact(f"the model call failed: {exc}", api_key)
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=_latency_ms(started),
                outcome="error",
                error_message=message,
            ),
            None,
        )

    latency = _latency_ms(started)

    if response.status_code == 429:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="rate_limited",
                error_message="rate limit reached",
            ),
            None,
        )

    if response.status_code >= 400:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="error",
                error_message=f"the model service returned HTTP {response.status_code}",
            ),
            None,
        )

    try:
        data = response.json()
    except ValueError:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="error",
                error_message="the model service returned a response that was not JSON",
            ),
            None,
        )

    content: Any = None
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        content = None

    if not isinstance(content, str) or not content.strip():
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="error",
                error_message="the model response did not contain any text",
            ),
            None,
        )

    raw_text = _redact(content, api_key)
    usage = data.get("usage") or {}
    prompt_tokens = _as_int(usage.get("prompt_tokens"))
    completion_tokens = _as_int(usage.get("completion_tokens"))
    cost_usd = _as_float(usage.get("cost", usage.get("total_cost")))

    try:
        output = parse(content)
    except FormatError as exc:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="invalid_format",
                error_message=_redact(str(exc), api_key),
                raw_text=raw_text,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost_usd,
            ),
            None,
        )
    except Exception as exc:
        return (
            _record(
                agent_id=agent_id,
                attempt=attempt,
                model=model,
                latency_ms=latency,
                outcome="invalid_format",
                error_message=_redact(f"the output could not be read: {exc}", api_key),
                raw_text=raw_text,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                cost_usd=cost_usd,
            ),
            None,
        )

    return (
        _record(
            agent_id=agent_id,
            attempt=attempt,
            model=model,
            latency_ms=latency,
            outcome="ok",
            raw_text=raw_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cost_usd=cost_usd,
        ),
        output,
    )


def _failure_reason(record: CallRecord) -> str:
    if record.outcome == "rate_limited":
        return "rate limit reached"
    if record.outcome == "timeout":
        return "the model took too long to answer"
    if record.outcome == "invalid_format":
        detail = f": {record.error_message}" if record.error_message else ""
        return f"output did not match the required format{detail}"
    detail = f": {record.error_message}" if record.error_message else ""
    return f"the model call failed{detail}"


def _test_mode_result(role: str, agent_id: str, parse: ParseFunction) -> AgentResult:
    path = FIXTURES_DIR / f"{agent_id}.json"
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ModelError(f"test fixture is missing for agent {agent_id!r}: {path}") from exc

    try:
        output = parse(raw_text)
    except FormatError as exc:
        record = _record(
            agent_id=agent_id,
            attempt=1,
            model="test-mode",
            latency_ms=0,
            outcome="invalid_format",
            error_message=str(exc),
            raw_text=raw_text,
        )
        return AgentResult(
            role=role,
            agent_id=agent_id,
            status="failed",
            output=None,
            model_used=None,
            fallback_used=False,
            failure_reason=f"test fixture did not match the required format: {exc}",
            calls=[record],
            test_mode=True,
        )

    record = _record(
        agent_id=agent_id,
        attempt=1,
        model="test-mode",
        latency_ms=0,
        outcome="ok",
        raw_text=raw_text,
    )
    return AgentResult(
        role=role,
        agent_id=agent_id,
        status="ok",
        output=output,
        model_used="test-mode",
        fallback_used=False,
        failure_reason=None,
        calls=[record],
        test_mode=True,
    )


def call_agent(
    role: str,
    agent_id: str,
    messages: list[dict[str, str]],
    parse: ParseFunction,
    *,
    model: str,
    fallback_model: str | None = None,
    config: Config | None = None,
    client: httpx.Client | None = None,
) -> AgentResult:
    cfg = config or load_config()

    if not isinstance(model, str) or not model.strip():
        raise ValueError("model must be a non-empty string")
    primary_model = model.strip()

    if cfg.test_mode:
        return _test_mode_result(role, agent_id, parse)

    if role not in ("advocate", "judge"):
        raise ValueError(f"unknown role {role!r}; expected 'advocate' or 'judge'")

    fallback = (
        fallback_model.strip()
        if isinstance(fallback_model, str) and fallback_model.strip()
        else None
    )

    models = [primary_model]
    if fallback is not None and fallback != primary_model:
        models.append(fallback)

    records: list[CallRecord] = []
    owns_client = client is None
    http = client if client is not None else httpx.Client(
        timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS)
    )

    try:
        for index, model_name in enumerate(models, start=1):
            record, output = _attempt(
                http,
                agent_id=agent_id,
                attempt=index,
                model=model_name,
                messages=messages,
                parse=parse,
                api_key=cfg.openrouter_api_key,
            )
            records.append(record)
            if record.outcome == "ok":
                return AgentResult(
                    role=role,
                    agent_id=agent_id,
                    status="ok",
                    output=output,
                    model_used=model_name,
                    fallback_used=index > 1,
                    failure_reason=None,
                    calls=records,
                    test_mode=False,
                )
    finally:
        if owns_client:
            http.close()

    failure_reason = _failure_reason(records[-1])
    if len(models) == 1:
        failure_reason = f"model {primary_model} failed: {failure_reason}"

    return AgentResult(
        role=role,
        agent_id=agent_id,
        status="failed",
        output=None,
        model_used=None,
        fallback_used=len(records) > 1,
        failure_reason=failure_reason,
        calls=records,
        test_mode=False,
    )
