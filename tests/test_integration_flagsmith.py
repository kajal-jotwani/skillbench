"""Opt-in: `pytest -m integration` hits the real Flagsmith Admin API with the keys in .env."""

from __future__ import annotations

from pathlib import Path

import pytest

from skillbench.assign import FLAG_SKILL_VARIANT
from skillbench.config import ConfigError, load_config, load_secrets
from skillbench.flagsmith_admin import AdminClient

pytestmark = pytest.mark.integration


@pytest.fixture
def admin() -> tuple[AdminClient, str]:
    try:
        cfg = load_config(Path("skillbench.yaml"))
        secrets = load_secrets(("FLAGSMITH_API_KEY", "FLAGSMITH_ENVIRONMENT_KEY"))
    except ConfigError as exc:
        pytest.skip(str(exc))
    client = AdminClient(secrets.flagsmith_api_key, cfg.flagsmith.api_url)
    return client, secrets.flagsmith_environment_key


def test_environment_and_flag_are_reachable(admin: tuple[AdminClient, str]) -> None:
    client, env_key = admin
    environment = client.get_environment(env_key)
    assert environment.api_key == env_key
    feature = client.find_feature(environment.project_id, FLAG_SKILL_VARIANT)
    if feature is None:
        pytest.skip("run `skillbench init` first")
    assert {option.key for option in feature.options} >= {"v2"}


def test_experiment_metrics_exist(admin: tuple[AdminClient, str]) -> None:
    client, env_key = admin
    names = {metric.name for metric in client.list_metrics(env_key)}
    if not names:
        pytest.skip("run `skillbench init` first")
    assert {"task_pass_rate", "token_efficiency"} <= names
