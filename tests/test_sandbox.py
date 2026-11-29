from pathlib import Path

import pytest

from skillbench import sandbox
from skillbench.suite import Suite, Task

PASSING_TEST = "from starter import answer\n\ndef test_answer():\n    assert answer() == 42\n"


@pytest.fixture
def suite(tmp_path: Path) -> Suite:
    root = tmp_path / "suite"
    (root / "starters").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "starters" / "starter.py").write_text("def answer():\n    return 42\n")
    (root / "tests" / "test_x.py").write_text(PASSING_TEST)
    task = Task(id="t1", prompt="p", files=["starter.py"], check="pytest -q tests/test_x.py")
    return Suite(name="demo", root=root, tasks=[task])


def test_workspace_copies_starters_and_tests_then_cleans_up(suite: Suite) -> None:
    with sandbox.workspace(suite, suite.tasks[0]) as ws:
        assert (ws / "starter.py").read_text().startswith("def answer")
        assert (ws / "tests" / "test_x.py").exists()
    assert not ws.exists()


def test_workspace_cleans_up_on_error(suite: Suite) -> None:
    with pytest.raises(RuntimeError), sandbox.workspace(suite, suite.tasks[0]) as ws:
        raise RuntimeError("boom")
    assert not ws.exists()


def test_run_check_passes_on_passing_tests(suite: Suite) -> None:
    with sandbox.workspace(suite, suite.tasks[0]) as ws:
        result = sandbox.run_check(ws, "pytest -q tests/test_x.py", timeout_s=30)
        assert not (ws / ".pytest_cache").exists()
    assert result.passed
    assert result.returncode == 0
    assert not result.timed_out


def test_run_check_fails_on_failing_tests(suite: Suite) -> None:
    with sandbox.workspace(suite, suite.tasks[0]) as ws:
        (ws / "starter.py").write_text("def answer():\n    return 0\n")
        result = sandbox.run_check(ws, "pytest -q tests/test_x.py", timeout_s=30)
    assert not result.passed
    assert result.returncode == 1
    assert "assert 0 == 42" in result.output_tail


def test_run_check_times_out(tmp_path: Path) -> None:
    result = sandbox.run_check(tmp_path, 'python -c "import time; time.sleep(5)"', timeout_s=1)
    assert result.timed_out
    assert not result.passed
    assert result.returncode is None


def test_checker_env_holds_no_secrets(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    env = sandbox.checker_env(tmp_path)
    assert set(env) == {"PATH", "HOME", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE"}


def test_checker_argv_uses_current_interpreter_for_pytest() -> None:
    argv = sandbox.checker_argv("pytest -q tests/test_x.py")
    assert argv[1:4] == ["-m", "pytest", "-q"]
    assert argv[-2:] == ["-p", "no:cacheprovider"]
    assert sandbox.checker_argv("python -c 'x'") == ["python", "-c", "x"]
