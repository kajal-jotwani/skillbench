"""Task x seed loop: assign via Flagsmith, run the agent in a sandbox, send outcome events."""

from __future__ import annotations

import logging
import sqlite3
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import UTC, datetime

from skillbench import sandbox
from skillbench.agents.base import Agent, AgentRequest
from skillbench.assign import (
    EVENT_SKILL_EXPOSED,
    EVENT_TASK_PASSED,
    EVENT_WITHIN_TOKEN_BUDGET,
    VARIANT_CONTROL,
    Assigner,
    Assignment,
    identity_for,
    traits_for,
)
from skillbench.config import MAX_RUNS_PER_VARIANT, SkillBenchConfig
from skillbench.store import RunRecord, RunStore
from skillbench.suite import Suite, Task

UNASSIGNED_VARIANT = "unassigned"

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RunPlan:
    suite: Suite
    seeds: int
    concurrency: int
    model: str
    token_budget: int
    # Identities are deterministic, so reruns reuse them and Flagsmith bucketing stays stable.
    skip_identities: set[str] = field(default_factory=set)


@dataclass(frozen=True)
class Job:
    task: Task
    seed: int
    identity: str
    traits: dict[str, str | int]


@dataclass
class RunDeps:
    assigner: Assigner
    agent: Agent
    store: RunStore
    skills: dict[str, str]
    on_record: Callable[[RunRecord], None] | None = None


@dataclass(frozen=True)
class Outcome:
    passed: bool = False
    within_budget: bool = False
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None


def jobs(plan: RunPlan) -> list[Job]:
    total = len(plan.suite.tasks) * plan.seeds
    if total > 2 * MAX_RUNS_PER_VARIANT:
        raise ValueError(
            f"{total} runs exceeds the cap of {2 * MAX_RUNS_PER_VARIANT} "
            f"({MAX_RUNS_PER_VARIANT} per variant); lower seeds or tasks"
        )
    name = plan.suite.name
    return [
        Job(
            task=task,
            seed=seed,
            identity=identity_for(name, task.id, seed),
            traits=traits_for(name, task.id, seed, plan.model),
        )
        for task in plan.suite.tasks
        for seed in range(plan.seeds)
        if identity_for(name, task.id, seed) not in plan.skip_identities
    ]


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _attempt(job: Job, plan: RunPlan, deps: RunDeps, assignment: Assignment) -> Outcome:
    system = deps.skills.get(assignment.variant)
    if system is None:
        return Outcome(error=f"unknown variant {assignment.variant}")
    deps.assigner.track(job.identity, EVENT_SKILL_EXPOSED)
    with sandbox.workspace(plan.suite, job.task) as ws:
        request = AgentRequest(system, job.task.prompt, ws, job.task.files[0])
        result = deps.agent.run(request)
        is_passed = False
        if result.wrote_file:
            check = sandbox.run_check(ws, job.task.check, job.task.timeout_s)
            is_passed = check.passed
            logger.debug("%s check output:\n%s", job.identity, check.output_tail)
    # Occurrence metrics only: a yes/no event per run, never a raw token count.
    within_budget = result.total_tokens < plan.token_budget
    if is_passed:
        deps.assigner.track(job.identity, EVENT_TASK_PASSED)
    if within_budget:
        deps.assigner.track(job.identity, EVENT_WITHIN_TOKEN_BUDGET)
    return Outcome(is_passed, within_budget, result.input_tokens, result.output_tokens)


def run_one(job: Job, plan: RunPlan, deps: RunDeps) -> RunRecord:
    started_at = _utc_now()
    start = time.monotonic()
    assignment: Assignment | None = None
    try:
        assignment = deps.assigner.assign(job.identity, job.traits)
        outcome = _attempt(job, plan, deps, assignment)
    # the per-run boundary: anything unexpected is recorded and logged, never swallowed
    except Exception as exc:
        logger.exception("run %s failed", job.identity)
        outcome = Outcome(error=f"{type(exc).__name__}: {exc}")
    return RunRecord(
        identity=job.identity,
        suite=plan.suite.name,
        task_id=job.task.id,
        seed=job.seed,
        variant=assignment.variant if assignment else UNASSIGNED_VARIANT,
        in_experiment=assignment.in_experiment if assignment else False,
        experiment_id=assignment.experiment_id if assignment else None,
        passed=outcome.passed,
        within_budget=outcome.within_budget,
        input_tokens=outcome.input_tokens,
        output_tokens=outcome.output_tokens,
        duration_ms=int((time.monotonic() - start) * 1000),
        error=outcome.error,
        started_at=started_at,
        finished_at=_utc_now(),
    )


def run_all(
    plan: RunPlan,
    deps: RunDeps,
    progress: Callable[[RunRecord, int, int], None] | None = None,
) -> list[RunRecord]:
    pending = jobs(plan)
    records: list[RunRecord] = []
    pool = ThreadPoolExecutor(max_workers=plan.concurrency)
    try:
        futures = [pool.submit(run_one, job, plan, deps) for job in pending]
        for future in as_completed(futures):
            record = future.result()
            records.append(record)
            _publish(record, deps)
            if progress:
                progress(record, len(records), len(pending))
    finally:
        # Ctrl+C or a store failure must not leave queued jobs spending money unrecorded
        pool.shutdown(wait=True, cancel_futures=True)
        deps.assigner.flush()
    return records


def _publish(record: RunRecord, deps: RunDeps) -> None:
    try:
        deps.store.record(record)
    except sqlite3.Error:
        logger.exception("could not store run %s", record.identity)
    if deps.on_record:
        deps.on_record(record)


def load_skills(cfg: SkillBenchConfig) -> dict[str, str]:
    """Flagsmith variant key -> SKILL.md text; the engine always calls the control arm 'control'."""
    return {
        VARIANT_CONTROL: cfg.skill_path(cfg.control).read_text(),
        cfg.variant: cfg.skill_path(cfg.variant).read_text(),
    }
