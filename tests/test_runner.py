import threading
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from skillbench import runner
from skillbench.agents.base import AgentRequest, AgentResult
from skillbench.assign import (
    EVENT_SKILL_EXPOSED,
    EVENT_TASK_PASSED,
    EVENT_WITHIN_TOKEN_BUDGET,
    Assignment,
)
from skillbench.config import MAX_RUNS_PER_VARIANT, SkillBenchConfig
from skillbench.runner import Job, RunDeps, RunPlan
from skillbench.store import RunRecord
from skillbench.suite import Suite, Task

TEST_FILE = "from starter import answer\n\ndef test_answer():\n    assert answer() == 42\n"
CORRECT = "def answer():\n    return 42\n"
WRONG = "def answer():\n    return 0\n"


@dataclass
class FakeAssigner:
    variant: str = "v2"
    events: list[tuple[str, str]] = field(default_factory=list)
    flushed: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def assign(self, identity: str, traits: dict[str, str | int]) -> Assignment:
        return Assignment(identity, self.variant, True, 7, "experiment")

    def track(self, identity: str, event: str, traits: object = None) -> None:
        with self.lock:
            self.events.append((identity, event))

    def flush(self) -> None:
        self.flushed += 1

    def event_names(self) -> list[str]:
        return [event for _, event in self.events]


@dataclass
class FakeAgent:
    code: str | None = CORRECT
    tokens: tuple[int, int] = (100, 50)
    error: Exception | None = None

    def run(self, request: AgentRequest) -> AgentResult:
        if self.error:
            raise self.error
        if self.code is not None:
            (request.workspace / request.target_file).write_text(self.code)
        return AgentResult(*self.tokens, response_text="", wrote_file=self.code is not None)


@dataclass
class FakeStore:
    records: list[RunRecord] = field(default_factory=list)

    def record(self, run: RunRecord) -> int:
        self.records.append(run)
        return len(self.records)


def make_task(task_id: str) -> Task:
    return Task(id=task_id, prompt="p", files=["starter.py"], check="pytest -q tests/test_x.py")


@pytest.fixture
def suite(tmp_path: Path) -> Suite:
    root = tmp_path / "demo"
    (root / "starters").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "starters" / "starter.py").write_text("def answer():\n    pass\n")
    (root / "tests" / "test_x.py").write_text(TEST_FILE)
    return Suite(name="demo", root=root, tasks=[make_task("a"), make_task("b")])


def make_plan(suite: Suite, **overrides: object) -> RunPlan:
    values: dict[str, object] = dict(
        suite=suite, seeds=2, concurrency=2, model="m", token_budget=1000
    )
    values.update(overrides)
    return RunPlan(**values)  # type: ignore[arg-type]


def make_deps(assigner: FakeAssigner, agent: FakeAgent) -> RunDeps:
    skills = {"control": "CONTROL SKILL", "v2": "V2 SKILL"}
    return RunDeps(assigner, agent, FakeStore(), skills)  # type: ignore[arg-type]


def first_job(plan: RunPlan) -> Job:
    return runner.jobs(plan)[0]


def test_jobs_are_task_major_with_traits(suite: Suite) -> None:
    identities = [job.identity for job in runner.jobs(make_plan(suite))]
    assert identities == ["run-demo-a-0", "run-demo-a-1", "run-demo-b-0", "run-demo-b-1"]
    assert first_job(make_plan(suite)).traits == {
        "suite": "demo",
        "task_id": "a",
        "seed": 0,
        "model": "m",
    }


def test_jobs_skip_completed_identities(suite: Suite) -> None:
    plan = make_plan(suite, skip_identities={"run-demo-a-1"})
    assert [job.identity for job in runner.jobs(plan)] == [
        "run-demo-a-0",
        "run-demo-b-0",
        "run-demo-b-1",
    ]


def test_jobs_over_cap_raise(suite: Suite) -> None:
    with pytest.raises(ValueError, match="cap"):
        runner.jobs(make_plan(suite, seeds=MAX_RUNS_PER_VARIANT + 1))


def test_run_one_sends_all_events_when_check_passes_under_budget(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner()
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, FakeAgent()))
    assert record.passed and record.within_budget and record.error is None
    assert record.variant == "v2" and record.experiment_id == 7
    assert (record.input_tokens, record.output_tokens) == (100, 50)
    assert assigner.event_names() == [
        EVENT_SKILL_EXPOSED,
        EVENT_TASK_PASSED,
        EVENT_WITHIN_TOKEN_BUDGET,
    ]


def test_run_one_sends_no_task_passed_when_check_fails(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner()
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, FakeAgent(code=WRONG)))
    assert not record.passed
    assert EVENT_TASK_PASSED not in assigner.event_names()


def test_run_one_sends_no_budget_event_at_or_over_budget(suite: Suite) -> None:
    plan = make_plan(suite, token_budget=150)
    assigner = FakeAssigner()
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, FakeAgent()))
    assert record.passed and not record.within_budget
    assert assigner.event_names() == [EVENT_SKILL_EXPOSED, EVENT_TASK_PASSED]


def test_run_one_fails_without_check_when_no_file_written(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner()
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, FakeAgent(code=None)))
    assert not record.passed
    assert EVENT_TASK_PASSED not in assigner.event_names()


def test_agent_error_yields_error_record_and_no_success_events(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner()
    agent = FakeAgent(error=OSError("disk full"))
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, agent))
    assert record.error == "OSError: disk full"
    assert not record.passed and not record.within_budget
    assert record.total_tokens == 0
    assert assigner.event_names() == [EVENT_SKILL_EXPOSED]


def test_unknown_variant_yields_error_record_and_no_events(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner(variant="v9")
    record = runner.run_one(first_job(plan), plan, make_deps(assigner, FakeAgent()))
    assert record.error == "unknown variant v9"
    assert assigner.events == []


def test_run_all_records_every_job_and_flushes(suite: Suite) -> None:
    plan = make_plan(suite)
    assigner = FakeAssigner()
    deps = make_deps(assigner, FakeAgent())
    seen: list[RunRecord] = []
    progress: list[tuple[int, int]] = []
    deps.on_record = seen.append
    records = runner.run_all(plan, deps, lambda rec, done, total: progress.append((done, total)))
    assert len(records) == 4
    assert deps.store.records == records == seen  # type: ignore[attr-defined]
    assert progress == [(1, 4), (2, 4), (3, 4), (4, 4)]
    assert assigner.flushed == 1


def test_load_skills_keys_by_variant(tmp_path: Path) -> None:
    cfg = SkillBenchConfig(skill="s", suite="x", skills_dir=tmp_path)
    for variant, text in (("control", "A"), ("v2", "B")):
        cfg.skill_path(variant).parent.mkdir(parents=True)
        cfg.skill_path(variant).write_text(text)
    assert runner.load_skills(cfg) == {"control": "A", "v2": "B"}
