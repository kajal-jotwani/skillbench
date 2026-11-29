from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from skillbench import commands
from skillbench.cli import app
from skillbench.config import Secrets, SkillBenchConfig
from skillbench.context import Context
from skillbench.flagsmith_admin import ExperimentInfo


def _ctx() -> Context:
    cfg = SkillBenchConfig(skill="date-utils", suite="python-basics")
    return Context(cfg=cfg, secrets=Secrets("k", "env", "a"))


def _experiment(status: str = "running") -> ExperimentInfo:
    return ExperimentInfo(
        id=1,
        name="skillbench-date-utils-20261129",
        status=status,
        feature_id=5,
        metrics=[],
        started_at=None,
        ended_at=None,
        rollout_decision=None,
        rollout_variant=None,
    )


def test_promotion_requires_a_ship_verdict(snapshot_dict: dict) -> None:
    action, change = commands._promotion_change(_ctx(), _experiment(), snapshot_dict, False)
    assert action is None
    assert change == {}


def test_promotion_rolls_out_the_variant_when_shipping(snapshot_dict: dict) -> None:
    snapshot_dict["verdict"] = {"ship": True, "status": "ship", "reasons": []}
    action, change = commands._promotion_change(_ctx(), _experiment(), snapshot_dict, False)
    assert action is not None
    assert "roll v2 out to 100%" in action
    assert change["rollout_decision"] == "variant"


def test_keep_control_completes_serving_control(snapshot_dict: dict) -> None:
    action, change = commands._promotion_change(_ctx(), _experiment(), snapshot_dict, True)
    assert action is not None
    assert change["rollout_decision"] == "control"


def test_cli_fails_loudly_without_config(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["init", "--dry-run", "--config", str(tmp_path / "none.yaml")])
    assert result.exit_code == 2
    assert "not found" in result.output
