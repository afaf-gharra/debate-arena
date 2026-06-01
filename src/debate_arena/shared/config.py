"""Config loader: strict Pydantic-validated views over JSON files in ``config/``.

No defaults are hardcoded outside the JSON files themselves.
"""

from __future__ import annotations

import json
import os
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, field_validator

# --------------------------------------------------------------------------- #
# Path resolution
# --------------------------------------------------------------------------- #

_REPO_ROOT_ENV = "DEBATE_REPO_ROOT"
_CONFIG_DIR_ENV = "DEBATE_CONFIG_DIR"


def repo_root() -> Path:
    """Return the repository root. Overridable via ``DEBATE_REPO_ROOT``."""
    env = os.environ.get(_REPO_ROOT_ENV)
    if env:
        return Path(env).resolve()
    # ``shared/config.py`` -> ``shared`` -> ``debate_arena`` -> ``src`` -> repo root
    return Path(__file__).resolve().parents[3]


def config_dir() -> Path:
    env = os.environ.get(_CONFIG_DIR_ENV)
    if env:
        return Path(env).resolve()
    return repo_root() / "config"


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class AppConfig(_Frozen):
    name: str
    version: str


class PathsConfig(_Frozen):
    logs_dir: str
    transcripts_dir: str
    prompts_dir: str


class ProviderConfig(_Frozen):
    model: str
    max_tokens: int = Field(gt=0)
    temperature: float = Field(ge=0.0, le=2.0)
    request_timeout_seconds: float = Field(gt=0)


class AgentConfig(_Frozen):
    provider: str
    persona_file: str | None = None
    rubric_file: str | None = None


class WebSearchConfig(_Frozen):
    primary: str
    fallback: str
    max_results: int = Field(gt=0)
    timeout_seconds: float = Field(gt=0)


class WatchdogConfig(_Frozen):
    keepalive_interval_seconds: float = Field(gt=0)
    missed_keepalives_before_restart: int = Field(gt=0)
    max_restarts_per_child: int = Field(ge=0)


class SetupConfig(_Frozen):
    app: AppConfig
    paths: PathsConfig
    providers: dict[str, ProviderConfig]
    agents: dict[str, AgentConfig]
    web_search: WebSearchConfig
    watchdog: WatchdogConfig

    @field_validator("agents")
    @classmethod
    def _validate_agent_providers(
        cls, agents: dict[str, AgentConfig], info
    ) -> dict[str, AgentConfig]:
        providers = info.data.get("providers", {})
        for role, agent in agents.items():
            if agent.provider not in providers:
                raise ValueError(
                    f"Agent '{role}' references unknown provider '{agent.provider}'."
                )
        return agents


class ProviderLimits(_Frozen):
    requests_per_minute: int = Field(gt=0)
    tokens_per_minute: int | None = Field(default=None, gt=0)
    input_price_per_1k_tokens_usd: float | None = Field(default=None, ge=0)
    output_price_per_1k_tokens_usd: float | None = Field(default=None, ge=0)
    max_retries: int = Field(ge=0)
    retry_base_delay_seconds: float = Field(ge=0)
    retry_max_delay_seconds: float = Field(ge=0)


class RateLimitsConfig(_Frozen):
    monthly_budget_usd: float = Field(gt=0)
    providers: dict[str, ProviderLimits]


class LoggingConfig(_Frozen):
    level: str
    directory: str
    max_lines_per_file: int = Field(gt=0)
    max_files: int = Field(gt=0)
    filename_prefix: str


class JudgeConfig(_Frozen):
    rubric_weights: dict[str, float]
    tiebreak_order: list[str]

    @field_validator("rubric_weights")
    @classmethod
    def _weights_sum_to_one(cls, weights: dict[str, float]) -> dict[str, float]:
        total = sum(weights.values())
        if not 0.99 <= total <= 1.01:
            raise ValueError(f"rubric_weights must sum to 1.0 (got {total}).")
        return weights


class DebateConfig(_Frozen):
    topic: str
    pings_per_side: int = Field(gt=0)
    opening_statement_max_words: int = Field(gt=0)
    ping_max_words: int = Field(gt=0)
    require_citations: bool
    min_citations_per_ping: int = Field(ge=0)
    judge: JudgeConfig


# --------------------------------------------------------------------------- #
# Loader
# --------------------------------------------------------------------------- #


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"Config file not found: {path}")
    with path.open(encoding="utf-8") as f:
        return json.load(f)


@cache
def load_setup() -> SetupConfig:
    return SetupConfig.model_validate(_load_json(config_dir() / "setup.json"))


@cache
def load_rate_limits() -> RateLimitsConfig:
    return RateLimitsConfig.model_validate(_load_json(config_dir() / "rate_limits.json"))


@cache
def load_logging() -> LoggingConfig:
    return LoggingConfig.model_validate(_load_json(config_dir() / "logging_config.json"))


@cache
def load_debate() -> DebateConfig:
    return DebateConfig.model_validate(_load_json(config_dir() / "debate.json"))


def clear_cache() -> None:
    """Drop cached configs (useful for tests that mutate ``DEBATE_CONFIG_DIR``)."""
    load_setup.cache_clear()
    load_rate_limits.cache_clear()
    load_logging.cache_clear()
    load_debate.cache_clear()
