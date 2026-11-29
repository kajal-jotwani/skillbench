"""Small JSON files under state_dir: the experiment init wrote, and the last results snapshot."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

EXPERIMENT_FILE = "experiment.json"
SNAPSHOT_FILE = "results.json"
APPROVALS_FILE = "approvals.jsonl"


@dataclass(frozen=True)
class ExperimentState:
    experiment_id: int
    experiment_name: str
    feature_id: int
    environment_name: str
    variant_option_id: int
    created_at: str


def experiment_path(state_dir: Path) -> Path:
    return state_dir / EXPERIMENT_FILE


def snapshot_path(state_dir: Path) -> Path:
    return state_dir / SNAPSHOT_FILE


def approvals_path(state_dir: Path) -> Path:
    return state_dir / APPROVALS_FILE


def save_experiment(state_dir: Path, state: ExperimentState) -> None:
    state_dir.mkdir(parents=True, exist_ok=True)
    experiment_path(state_dir).write_text(json.dumps(asdict(state), indent=2))


def load_experiment(state_dir: Path) -> ExperimentState | None:
    path = experiment_path(state_dir)
    if not path.exists():
        return None
    return ExperimentState(**json.loads(path.read_text()))
