from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


class ConfigError(Exception):
    pass


_TRUE_VALUES = {"1", "true", "yes", "on"}
V2_AGENT_ENV = {
    "jon": "V2_MODEL_JON",
    "tyrion": "V2_MODEL_TYRION",
    "daenerys": "V2_MODEL_DAENERYS",
    "grey-worm": "V2_MODEL_GREY_WORM",
    "judge_a_duty": "V2_MODEL_JUDGE_A",
    "judge_b_harm": "V2_MODEL_JUDGE_B",
    "judge_c_power": "V2_MODEL_JUDGE_C",
}
AGENT_IDS = tuple(V2_AGENT_ENV)


@dataclass(frozen=True)
class Config:
    openrouter_api_key: str
    database_url: str | None
    tribunal_model: str
    tribunal_fallback_model: str
    v2_models: dict[str, str | None]
    test_mode: bool
    test_database_url: str | None = None

    def _version2_problems(self) -> list[str]:
        missing = [
            V2_AGENT_ENV[agent_id]
            for agent_id in AGENT_IDS
            if not self.v2_models.get(agent_id)
        ]
        problems: list[str] = []
        if missing:
            if len(missing) == 1:
                problems.append(f"{missing[0]} is not set")
            else:
                problems.append(f"{_join_names(missing)} are not set")

        by_model: dict[str, list[str]] = {}
        for agent_id in AGENT_IDS:
            model = self.v2_models.get(agent_id)
            if model:
                by_model.setdefault(model, []).append(V2_AGENT_ENV[agent_id])
        for model, names in by_model.items():
            if len(names) > 1:
                problems.append(f"{_join_names(names)} use the same model ({model})")
        return problems

    @property
    def version2_reason(self) -> str | None:
        problems = self._version2_problems()
        if not problems:
            return None
        return "; ".join(problems)

    @property
    def version2_available(self) -> bool:
        return self.version2_reason is None

    def agent_models(self, version: int) -> dict[str, str | None]:
        _check_version(version)
        if version == 1:
            return {agent_id: self.tribunal_model for agent_id in AGENT_IDS}
        return {agent_id: self.v2_models.get(agent_id) for agent_id in AGENT_IDS}

    def fallback_model(self, version: int) -> str | None:
        _check_version(version)
        if version == 1:
            return self.tribunal_fallback_model
        return None

    def model_for_agent(self, version: int, agent_id: str) -> str:
        if agent_id not in V2_AGENT_ENV:
            raise ValueError(
                f"unknown agent {agent_id!r}; expected one of: {', '.join(AGENT_IDS)}"
            )
        _check_version(version)
        if version == 1:
            return self.tribunal_model
        if not self.version2_available:
            raise ConfigError(f"version 2 is unavailable: {self.version2_reason}")
        model = self.v2_models.get(agent_id)
        if model is None:
            raise ConfigError(f"version 2 has no model for agent {agent_id!r}")
        return model


def _join_names(names: list[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + f" and {names[-1]}"


def _check_version(version: int) -> None:
    if isinstance(version, bool) or version not in (1, 2):
        raise ValueError("version must be 1 or 2")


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

    v2_models = {
        agent_id: _read(env_name)
        for agent_id, env_name in V2_AGENT_ENV.items()
    }

    return Config(
        openrouter_api_key=api_key or "",
        database_url=database_urls.database_url,
        test_database_url=database_urls.test_database_url,
        tribunal_model=tribunal_model,
        tribunal_fallback_model=fallback_model,
        v2_models=v2_models,
        test_mode=test_mode,
    )
