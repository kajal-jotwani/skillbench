"""Build the real dependencies (Flagsmith, Anthropic, SQLite) the commands need."""

from __future__ import annotations

import getpass
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import anthropic

from skillbench import state
from skillbench.agents.anthropic_agent import AnthropicAgent
from skillbench.assign import Assigner, build_client
from skillbench.config import (
    ENV_FLAGSMITH_API_KEY,
    ENV_FLAGSMITH_ENVIRONMENT_KEY,
    ConfigError,
    Secrets,
    SkillBenchConfig,
    load_config,
    load_secrets,
)
from skillbench.flagsmith_admin import AdminClient, ExperimentInfo, find_active_experiment
from skillbench.store import RunStore

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Context:
    cfg: SkillBenchConfig
    secrets: Secrets

    @property
    def env_key(self) -> str:
        return self.secrets.flagsmith_environment_key

    def admin(self) -> AdminClient:
        return AdminClient(self.secrets.flagsmith_api_key, self.cfg.flagsmith.api_url)

    def assigner(self) -> Assigner:
        client = build_client(
            self.env_key, self.cfg.flagsmith.edge_api_url, self.cfg.flagsmith.events_api_url
        )
        return Assigner(client)

    def agent(self) -> AnthropicAgent:
        client = anthropic.Anthropic(api_key=self.secrets.anthropic_api_key)
        return AnthropicAgent(client, self.cfg.model)

    def store(self) -> RunStore:
        return RunStore(self.cfg.db_path())

    def snapshot_path(self) -> Path:
        return state.snapshot_path(self.cfg.state_dir)

    def approvals_path(self) -> Path:
        return state.approvals_path(self.cfg.state_dir)


def load_context(config_path: Path, need_anthropic: bool) -> Context:
    """Config first, then secrets; both fail with one message naming the fix."""
    cfg = load_config(config_path)
    required = [ENV_FLAGSMITH_API_KEY, ENV_FLAGSMITH_ENVIRONMENT_KEY]
    if need_anthropic:
        required.append("ANTHROPIC_API_KEY")
    return Context(cfg=cfg, secrets=load_secrets(tuple(required)))


def today_yyyymmdd() -> str:
    return datetime.now(UTC).strftime("%Y%m%d")


def approver_name(override: str | None) -> str:
    return override or os.environ.get("SKILLBENCH_APPROVER") or getpass.getuser()


def current_experiment(ctx: Context, admin: AdminClient) -> ExperimentInfo:
    """The experiment init created, re-read from Flagsmith so status and metrics are fresh."""
    saved = state.load_experiment(ctx.cfg.state_dir)
    if saved is not None:
        return admin.get_experiment(ctx.env_key, saved.experiment_id)
    found = find_active_experiment(ctx.cfg, ctx.env_key, admin)
    if found is None:
        raise ConfigError("no experiment found for this skill; run `skillbench init` first")
    return found


def configure_logging(verbose: bool) -> None:
    level = logging.DEBUG if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")
    # the SDKs are chatty at debug; keep the signal on our own modules
    for noisy in ("httpx", "httpcore", "urllib3", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.INFO if verbose else logging.WARNING)
