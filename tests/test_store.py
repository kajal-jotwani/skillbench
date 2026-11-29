from __future__ import annotations

from pathlib import Path

from skillbench.store import RunRecord, RunStore


def _record(identity: str, variant: str, passed: bool, error: str | None = None) -> RunRecord:
    return RunRecord(
        identity=identity,
        suite="s",
        task_id="t",
        seed=1,
        variant=variant,
        in_experiment=True,
        experiment_id=1,
        passed=passed,
        within_budget=passed,
        input_tokens=100,
        output_tokens=50,
        duration_ms=10,
        error=error,
        started_at="2026-11-29T00:00:00Z",
        finished_at="2026-11-29T00:00:01Z",
    )


def test_summaries_group_by_variant(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs.sqlite")
    store.record(_record("a", "control", True))
    store.record(_record("b", "control", False))
    store.record(_record("c", "v2", True))
    by_variant = {row.variant: row for row in store.summaries()}
    assert by_variant["control"].runs == 2
    assert by_variant["control"].pass_rate == 0.5
    assert by_variant["v2"].mean_total_tokens == 150.0


def test_completed_identities_excludes_errors(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs.sqlite")
    store.record(_record("ok", "control", True))
    store.record(_record("bad", "v2", False, error="boom"))
    assert store.completed_identities() == {"ok"}
    assert store.counts_by_variant() == {"control": 1, "v2": 1}


def test_runs_after_streams_new_rows(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs.sqlite")
    first = store.record(_record("a", "control", True))
    store.record(_record("b", "v2", True))
    rows = store.runs_after(first)
    assert [row["identity"] for row in rows] == ["b"]


def test_queries_are_scoped_to_the_experiment(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs.sqlite")
    old = _record("a", "control", True)
    store.record(RunRecord(**{**old.__dict__, "experiment_id": 1}))
    store.record(RunRecord(**{**old.__dict__, "identity": "b", "experiment_id": 2}))
    store.record(RunRecord(**{**old.__dict__, "identity": "c", "experiment_id": 2, "error": "x"}))
    assert store.completed_identities(2) == {"b"}
    assert store.errored_identities(2) == {"c"}
    assert store.counts_by_variant(2) == {"control": 2}
    assert store.summaries(1)[0].runs == 1


def test_errored_identity_that_later_succeeds_is_not_errored(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "runs.sqlite")
    store.record(_record("a", "control", False, error="boom"))
    store.record(_record("a", "control", True))
    assert store.errored_identities() == set()
