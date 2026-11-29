from __future__ import annotations

from pathlib import Path

import pytest

from skillbench.config import ConfigError
from skillbench.suite import load_suite


def _suite(root: Path, task_yaml: str, starter: str = "mod.py") -> Path:
    (root / "tasks").mkdir(parents=True)
    (root / "starters").mkdir()
    (root / "tests").mkdir()
    (root / "tasks" / "my-task.yaml").write_text(task_yaml)
    if starter:
        (root / "starters" / starter).write_text("def f():\n    raise NotImplementedError\n")
    return root


def test_loads_tasks_and_paths(tmp_path: Path) -> None:
    root = _suite(
        tmp_path / "basic",
        "id: my-task\nprompt: do it\nfiles: [mod.py]\ncheck: pytest -q tests/test_mod.py\n",
    )
    suite = load_suite(root)
    assert suite.name == "basic"
    assert suite.tasks[0].timeout_s == 60
    assert suite.starter_path("mod.py") == root / "starters" / "mod.py"


def test_id_must_match_file_name(tmp_path: Path) -> None:
    root = _suite(tmp_path / "s", "id: other\nprompt: p\nfiles: [mod.py]\ncheck: pytest\n")
    with pytest.raises(ConfigError, match="must match the file name"):
        load_suite(root)


def test_missing_starter_is_an_error(tmp_path: Path) -> None:
    root = _suite(tmp_path / "s", "id: my-task\nprompt: p\nfiles: [gone.py]\ncheck: pytest\n")
    with pytest.raises(ConfigError, match="missing starter"):
        load_suite(root)
