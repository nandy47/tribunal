from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


class ConfigError(Exception):
    pass


_TRUE_VALUES = {"1", "true", "yes", "on"}
_ROLE_NAMES = ("advocate", "judge")


@dataclass(frozen=True)
class Config:
    openrouter_api_key: str
    database_url: str | None
    tribunal_model: str
    tribunal_fallback_model: str
    advocate_model: str
    judge_model: str
    test_mode: bool
    test_database_url: str | None = None

    def model_for_role(self, role: str) -> str:
        if role == "advocate":
            return self.advocate_model
        if role == "judge":
            return self.judge_model
        raise ValueError(f"unknown role {role!r}; expected one of: {', '.join(_ROLE_NAMES)}")


@dataclass(frozen=True)
class DatabaseUrls:
    database_url: str | None
    test_database_url: str | None


def _read(name: str) -> str | None:
    value = os.environ.get(name)
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _required(name: str) -> str:
    value = _read(name)
    if value is None:
        raise ConfigError(f"{name} must be set and must not be blank")
    return value


def _read_bool(name: str) -> bool:
    value = _read(name)
    if value is None:
        return False
    return value.lower() in _TRUE_VALUES


def load_database_urls(load_env_file: bool = True) -> DatabaseUrls:
    if load_env_file:
        load_dotenv()
    return DatabaseUrls(
        database_url=_read("DATABASE_URL"),
        test_database_url=_read("TEST_DATABASE_URL"),
    )


def load_config(load_env_file: bool = True) -> Config:
    if load_env_file:
        load_dotenv()

    test_mode = _read_bool("TEST_MODE")
    tribunal_model = _required("TRIBUNAL_MODEL")
    fallback_model = _required("TRIBUNAL_FALLBACK_MODEL")
    database_urls = load_database_urls(load_env_file=False)

    api_key = _read("OPENROUTER_API_KEY")
    if api_key is None and not test_mode:
        raise ConfigError("OPENROUTER_API_KEY must be set unless TEST_MODE is true")

    advocate_model = _read("ADVOCATE_MODEL") or tribunal_model
    judge_model = _read("JUDGE_MODEL") or tribunal_model

    return Config(
        openrouter_api_key=api_key or "",
        database_url=database_urls.database_url,
        test_database_url=database_urls.test_database_url,
        tribunal_model=tribunal_model,
        tribunal_fallback_model=fallback_model,
        advocate_model=advocate_model,
        judge_model=judge_model,
        test_mode=test_mode,
    )
