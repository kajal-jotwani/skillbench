"""Load and validate skillbench.yaml and the secrets in .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError, field_validator

DEFAULT_CONFIG_PATH = Path("skillbench.yaml")
MAX_RUNS_PER_VARIANT = 120
MAX_CONCURRENCY = 4

ENV_FLAGSMITH_API_KEY = "FLAGSMITH_API_KEY"
ENV_FLAGSMITH_ENVIRONMENT_KEY = "FLAGSMITH_ENVIRONMENT_KEY"
ENV_ANTHROPIC_API_KEY = "ANTHROPIC_API_KEY"


class ConfigError(Exception):
    """Bad config or missing secret; the message names the fix."""


class DecisionRule(BaseModel):
    min_chance_to_win: float = Field(default=0.95, ge=0.5, le=1.0)
    guardrail_min_chance_to_win: float = Field(default=0.05, ge=0.0, le=1.0)


class FlagsmithConfig(BaseModel):
    api_url: str = "https://api.flagsmith.com/api/v1/"
    edge_api_url: str = "https://edge.api.flagsmith.com/api/v1/"
    events_api_url: str = "https://events.api.flagsmith.com/"

    @field_validator("api_url", "edge_api_url", "events_api_url")
    @classmethod
    def ends_with_slash(cls, value: str) -> str:
        return value if value.endswith("/") else value + "/"


class SkillBenchConfig(BaseModel):
    skill: str
    skills_dir: Path = Path("skills")
    control: str = "control"
    variant: str = "v2"
    suite: str
    suites_dir: Path = Path("suites")
    seeds: int = Field(default=5, ge=1)
    concurrency: int = Field(default=4, ge=1, le=MAX_CONCURRENCY)
    model: str = "claude-haiku-5-5"
    token_budget: int = Field(default=3000, ge=1)
    decision: DecisionRule = DecisionRule()
    flagsmith: FlagsmithConfig = FlagsmithConfig()
    state_dir: Path = Path(".skillbench")
    # optional suffix so a second experiment on the same skill and day has its own name
    experiment_suffix: str = ""
    hypothesis: str = (
        "The shorter {variant} skill with one worked example raises the task pass rate "
        "over {control} without lowering the share of runs within the token budget."
    )

    @field_validator("variant")
    @classmethod
    def variant_is_not_control(cls, value: str) -> str:
        if value == "control":
            raise ValueError("variant must not be named 'control'; Flagsmith reserves that key")
        return value

    def skill_path(self, variant: str) -> Path:
        return self.skills_dir / self.skill / variant / "SKILL.md"

    def suite_path(self) -> Path:
        return self.suites_dir / self.suite

    def db_path(self) -> Path:
        return self.state_dir / "runs.sqlite"

    def experiment_name(self, date_yyyymmdd: str) -> str:
        suffix = f"-{self.experiment_suffix}" if self.experiment_suffix else ""
        return f"skillbench-{self.skill}-{date_yyyymmdd}{suffix}"

    def hypothesis_text(self) -> str:
        return self.hypothesis.format(variant=self.variant, control=self.control)


def load_config(path: Path = DEFAULT_CONFIG_PATH) -> SkillBenchConfig:
    if not path.exists():
        raise ConfigError(f"{path} not found. Run from the repo root or pass --config.")
    try:
        raw = yaml.safe_load(path.read_text()) or {}
        cfg = SkillBenchConfig.model_validate(raw)
    except (yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"{path} is invalid: {exc}") from exc
    for variant in (cfg.control, cfg.variant):
        if not cfg.skill_path(variant).exists():
            raise ConfigError(f"missing skill file {cfg.skill_path(variant)}")
    if not cfg.suite_path().is_dir():
        raise ConfigError(f"missing suite directory {cfg.suite_path()}")
    return cfg


@dataclass(frozen=True)
class Secrets:
    flagsmith_api_key: str
    flagsmith_environment_key: str
    anthropic_api_key: str


def load_secrets(
    required: tuple[str, ...] = (
        ENV_FLAGSMITH_API_KEY,
        ENV_FLAGSMITH_ENVIRONMENT_KEY,
        ENV_ANTHROPIC_API_KEY,
    ),
) -> Secrets:
    """Read secrets from .env (or the process environment); fail naming the missing one."""
    # explicit path: dotenv would otherwise walk up from this file and find the repo .env in tests
    load_dotenv(Path.cwd() / ".env")
    missing = [name for name in required if not os.environ.get(name)]
    if missing:
        raise ConfigError(
            f"missing {', '.join(missing)}. Copy .env.example to .env and fill it in."
        )
    return Secrets(
        flagsmith_api_key=os.environ.get(ENV_FLAGSMITH_API_KEY, ""),
        flagsmith_environment_key=os.environ.get(ENV_FLAGSMITH_ENVIRONMENT_KEY, ""),
        anthropic_api_key=os.environ.get(ENV_ANTHROPIC_API_KEY, ""),
    )
