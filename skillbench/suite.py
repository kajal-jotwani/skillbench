"""Task suite loading: suites/<suite>/tasks/*.yaml plus starters/ and tests/."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from skillbench.config import ConfigError

TASKS_DIR = "tasks"
STARTERS_DIR = "starters"
TESTS_DIR = "tests"


class Task(BaseModel):
    id: str
    prompt: str
    files: list[str] = Field(min_length=1)
    check: str
    timeout_s: int = Field(default=60, ge=1, le=600)


class Suite(BaseModel):
    name: str
    root: Path
    tasks: list[Task]

    def starter_path(self, file_name: str) -> Path:
        return self.root / STARTERS_DIR / file_name

    def tests_dir(self) -> Path:
        return self.root / TESTS_DIR


def load_suite(root: Path) -> Suite:
    task_files = sorted((root / TASKS_DIR).glob("*.yaml"))
    if not task_files:
        raise ConfigError(f"no task files in {root / TASKS_DIR}")
    tasks = [_load_task(path) for path in task_files]
    suite = Suite(name=root.name, root=root, tasks=tasks)
    for task in tasks:
        for file_name in task.files:
            if not suite.starter_path(file_name).exists():
                starter = suite.starter_path(file_name)
                raise ConfigError(f"task {task.id}: missing starter {starter}")
    return suite


def _load_task(path: Path) -> Task:
    try:
        task = Task.model_validate(yaml.safe_load(path.read_text()) or {})
    except (yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"{path} is invalid: {exc}") from exc
    if task.id != path.stem:
        raise ConfigError(f"{path}: id '{task.id}' must match the file name")
    return task
