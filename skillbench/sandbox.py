"""Temp workspace and checker subprocess: the only place agent-written code runs."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from skillbench.suite import TESTS_DIR, Suite, Task

OUTPUT_TAIL_CHARS = 2000
WORKSPACE_PREFIX = "skillbench-"


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    returncode: int | None
    output_tail: str
    timed_out: bool


@contextmanager
def workspace(suite: Suite, task: Task) -> Iterator[Path]:
    """A fresh temp dir with the task's starters at the root and the suite tests under tests/."""
    root = Path(tempfile.mkdtemp(prefix=WORKSPACE_PREFIX))
    try:
        for file_name in task.files:
            shutil.copy2(suite.starter_path(file_name), root / file_name)
        shutil.copytree(suite.tests_dir(), root / TESTS_DIR)
        yield root
    finally:
        shutil.rmtree(root, ignore_errors=True)


def checker_argv(command: str) -> list[str]:
    argv = shlex.split(command)
    if not argv or argv[0] != "pytest":
        return argv
    # the venv's pytest, whatever is first on PATH; no cache dir left in the workspace
    return [sys.executable, "-m", "pytest", *argv[1:], "-p", "no:cacheprovider"]


def checker_env(root: Path) -> dict[str, str]:
    # Minimal env so API keys in the parent process never reach agent-written code;
    # HOME points at the workspace so the code cannot read the user's dotfiles.
    return {
        "PATH": os.environ.get("PATH", os.defpath),
        "HOME": str(root),
        "PYTHONPATH": str(root),
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _tail(output: bytes | str | None) -> str:
    if output is None:
        return ""
    text = output.decode("utf-8", errors="replace") if isinstance(output, bytes) else output
    return text[-OUTPUT_TAIL_CHARS:]


def run_check(root: Path, command: str, timeout_s: int) -> CheckResult:
    try:
        completed = subprocess.run(
            checker_argv(command),
            cwd=root,
            env=checker_env(root),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_s,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return CheckResult(
            passed=False, returncode=None, output_tail=_tail(exc.output), timed_out=True
        )
    return CheckResult(
        passed=completed.returncode == 0,
        returncode=completed.returncode,
        output_tail=_tail(completed.stdout),
        timed_out=False,
    )
