import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import (  # noqa: E402
    ConfigError,
    V2_AGENT_ENV,
    load_config,
    load_database_urls,
)

V2_MODELS = {
    "jon": "v2-jon-model",
    "tyrion": "v2-tyrion-model",
    "daenerys": "v2-daenerys-model",
    "grey-worm": "v2-grey-worm-model",
    "judge_a_duty": "v2-judge-a-model",
    "judge_b_harm": "v2-judge-b-model",
    "judge_c_power": "v2-judge-c-model",
}

ENV_NAMES = (
    "TRIBUNAL_MODEL",
    "TRIBUNAL_FALLBACK_MODEL",
    "V2_MODEL_JON",
    "V2_MODEL_TYRION",
    "V2_MODEL_DAENERYS",
    "V2_MODEL_GREY_WORM",
    "V2_MODEL_JUDGE_A",
    "V2_MODEL_JUDGE_B",
    "V2_MODEL_JUDGE_C",
    "TEST_MODE",
    "OPENROUTER_API_KEY",
    "DATABASE_URL",
    "TEST_DATABASE_URL",
)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def set_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_MODEL", "main-model")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "fallback-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-key")


def set_v2_models(
    monkeypatch: pytest.MonkeyPatch,
    **overrides: str | None,
) -> None:
    for agent_id, env_name in V2_AGENT_ENV.items():
        if agent_id in overrides:
            value = overrides[agent_id]
            if value is None:
                monkeypatch.delenv(env_name, raising=False)
            else:
                monkeypatch.setenv(env_name, value)
        else:
            monkeypatch.setenv(env_name, V2_MODELS[agent_id])


def test_version1_uses_tribunal_model_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)

    config = load_config(load_env_file=False)

    assert config.tribunal_model == "main-model"
    assert config.tribunal_fallback_model == "fallback-model"
    assert config.agent_models(1) == {
        agent_id: "main-model" for agent_id in V2_MODELS
    }
    assert config.fallback_model(1) == "fallback-model"
    assert config.model_for_agent(1, "jon") == "main-model"
    assert config.model_for_agent(1, "judge_a_duty") == "main-model"


def test_removed_override_variables_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("ADVOCATE_MODEL", "old-advocate-model")
    monkeypatch.setenv("JUDGE_MODEL", "old-judge-model")

    config = load_config(load_env_file=False)

    assert not hasattr(config, "advocate_model")
    assert not hasattr(config, "judge_model")
    assert config.model_for_agent(1, "jon") == "main-model"
    assert config.model_for_agent(1, "judge_a_duty") == "main-model"


def test_version2_available_when_all_seven_set_and_distinct(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    set_v2_models(monkeypatch)

    config = load_config(load_env_file=False)

    assert config.version2_available is True
    assert config.version2_reason is None
    assert config.agent_models(2) == V2_MODELS
    assert config.fallback_model(2) is None
    assert config.model_for_agent(2, "jon") == "v2-jon-model"
    assert config.model_for_agent(2, "judge_c_power") == "v2-judge-c-model"
    assert len(set(config.agent_models(2).values())) == 7


def test_version2_unavailable_when_one_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    set_v2_models(monkeypatch, **{"grey-worm": None})

    config = load_config(load_env_file=False)

    assert config.version2_available is False
    assert config.version2_reason == "V2_MODEL_GREY_WORM is not set"
    assert config.model_for_agent(1, "jon") == "main-model"


def test_version2_unavailable_when_one_blank(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    set_v2_models(monkeypatch, daenerys="   ")

    config = load_config(load_env_file=False)

    assert config.version2_available is False
    assert "V2_MODEL_DAENERYS" in (config.version2_reason or "")
    assert "not set" in (config.version2_reason or "")


def test_version2_unavailable_when_duplicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    set_v2_models(monkeypatch, tyrion="v2-jon-model")

    config = load_config(load_env_file=False)

    assert config.version2_available is False
    reason = config.version2_reason or ""
    assert "V2_MODEL_JON" in reason
    assert "V2_MODEL_TYRION" in reason
    assert "same model" in reason
    assert config.model_for_agent(1, "jon") == "main-model"
    assert config.fallback_model(1) == "fallback-model"


def test_version2_reason_lists_all_missing_variables(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    set_v2_models(
        monkeypatch,
        jon=None,
        daenerys=None,
        **{"judge_b_harm": None},
    )

    config = load_config(load_env_file=False)

    assert config.version2_available is False
    reason = config.version2_reason or ""
    assert "V2_MODEL_JON" in reason
    assert "V2_MODEL_DAENERYS" in reason
    assert "V2_MODEL_JUDGE_B" in reason
    assert "are not set" in reason


def test_test_mode_defaults_to_false(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    assert load_config(load_env_file=False).test_mode is False


def test_test_mode_reads_true(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("TEST_MODE", "TRUE")
    assert load_config(load_env_file=False).test_mode is True


def test_missing_api_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_MODEL", "main-model")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "fallback-model")

    with pytest.raises(ConfigError) as exc:
        load_config(load_env_file=False)

    assert "OPENROUTER_API_KEY" in str(exc.value)


def test_missing_api_key_is_allowed_in_test_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_MODEL", "main-model")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "fallback-model")
    monkeypatch.setenv("TEST_MODE", "true")

    config = load_config(load_env_file=False)

    assert config.test_mode is True
    assert config.openrouter_api_key == ""


def test_missing_tribunal_model_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "fallback-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-key")

    with pytest.raises(ConfigError) as exc:
        load_config(load_env_file=False)

    assert "TRIBUNAL_MODEL" in str(exc.value)


def test_blank_tribunal_model_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_MODEL", "   ")
    monkeypatch.setenv("TRIBUNAL_FALLBACK_MODEL", "fallback-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-key")

    with pytest.raises(ConfigError) as exc:
        load_config(load_env_file=False)

    assert "TRIBUNAL_MODEL" in str(exc.value)


def test_missing_fallback_model_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TRIBUNAL_MODEL", "main-model")
    monkeypatch.setenv("OPENROUTER_API_KEY", "secret-key")

    with pytest.raises(ConfigError) as exc:
        load_config(load_env_file=False)

    assert "TRIBUNAL_FALLBACK_MODEL" in str(exc.value)


def test_database_url_is_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    config = load_config(load_env_file=False)
    assert config.database_url is None


def test_database_url_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host/db")
    config = load_config(load_env_file=False)
    assert config.database_url == "postgresql://user:pass@host/db"


def test_test_database_url_is_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    config = load_config(load_env_file=False)
    assert config.test_database_url is None


def test_test_database_url_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://user:pass@host/testdb")
    config = load_config(load_env_file=False)
    assert config.test_database_url == "postgresql://user:pass@host/testdb"


def test_load_database_urls_does_not_require_model_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@host/db")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://user:pass@host/testdb")

    urls = load_database_urls(load_env_file=False)

    assert urls.database_url == "postgresql://user:pass@host/db"
    assert urls.test_database_url == "postgresql://user:pass@host/testdb"


def test_error_message_never_contains_the_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    secret = "sk-or-very-secret-value"
    monkeypatch.setenv("OPENROUTER_API_KEY", secret)

    with pytest.raises(ConfigError) as exc:
        load_config(load_env_file=False)

    assert secret not in str(exc.value)


def test_unknown_agent_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    config = load_config(load_env_file=False)

    with pytest.raises(ValueError):
        config.model_for_agent(1, "clerk")


def test_unknown_version_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    config = load_config(load_env_file=False)

    with pytest.raises(ValueError):
        config.agent_models(3)
    with pytest.raises(ValueError):
        config.fallback_model(0)
