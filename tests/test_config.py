import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import ConfigError, load_config, load_database_urls  # noqa: E402

ENV_NAMES = (
    "TRIBUNAL_MODEL",
    "TRIBUNAL_FALLBACK_MODEL",
    "ADVOCATE_MODEL",
    "JUDGE_MODEL",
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


def test_blank_role_models_fall_back_to_tribunal_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("ADVOCATE_MODEL", "")
    monkeypatch.setenv("JUDGE_MODEL", "   ")

    config = load_config(load_env_file=False)

    assert config.tribunal_model == "main-model"
    assert config.advocate_model == "main-model"
    assert config.judge_model == "main-model"
    assert config.model_for_role("advocate") == "main-model"
    assert config.model_for_role("judge") == "main-model"


def test_role_models_override_tribunal_model(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    monkeypatch.setenv("ADVOCATE_MODEL", "advocate-model")
    monkeypatch.setenv("JUDGE_MODEL", "judge-model")

    config = load_config(load_env_file=False)

    assert config.advocate_model == "advocate-model"
    assert config.judge_model == "judge-model"
    assert config.tribunal_model == "main-model"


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


def test_unknown_role_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    set_required(monkeypatch)
    config = load_config(load_env_file=False)

    with pytest.raises(ValueError):
        config.model_for_role("clerk")
