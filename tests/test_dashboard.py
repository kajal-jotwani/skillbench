import asyncio
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from skillbench.dashboard.app import create_app, event_stream
from skillbench.store import RunRecord, RunStore


def make_run(variant: str, seed: int, passed: bool, error: str | None = None) -> RunRecord:
    return RunRecord(
        identity=f"{variant}-{seed}",
        suite="s",
        task_id="t1",
        seed=seed,
        variant=variant,
        in_experiment=True,
        experiment_id=1,
        passed=passed,
        within_budget=True,
        input_tokens=100,
        output_tokens=50,
        duration_ms=10,
        error=error,
        started_at="2026-01-01T00:00:00",
        finished_at="2026-01-01T00:00:01",
    )


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "runs.sqlite"
    store = RunStore(path)
    for run in (
        make_run("control", 1, True),
        make_run("control", 2, False),
        make_run("v2", 1, True),
    ):
        store.record(run)
    store.close()
    return path


class FakeRequest:
    async def is_disconnected(self) -> bool:
        return False


def test_summary_reports_variants_and_local_counts(db_path: Path, tmp_path: Path) -> None:
    client = TestClient(create_app(db_path, tmp_path / "snap.json"))
    body = client.get("/api/summary").json()
    by_variant = {row["variant"]: row for row in body["variants"]}
    assert by_variant["control"]["runs"] == 2
    assert by_variant["control"]["pass_rate"] == 0.5
    assert by_variant["v2"]["mean_total_tokens"] == 150
    assert body["counts"] == {"control": 2, "v2": 1}


def test_summary_is_empty_before_the_db_exists(tmp_path: Path) -> None:
    client = TestClient(create_app(tmp_path / "none.sqlite", tmp_path / "snap.json"))
    assert client.get("/api/summary").json() == {"variants": [], "counts": {}}


def test_flagsmith_unavailable_without_snapshot(db_path: Path, tmp_path: Path) -> None:
    client = TestClient(create_app(db_path, tmp_path / "snap.json"))
    assert client.get("/api/flagsmith").json() == {"available": False}


def test_flagsmith_returns_snapshot_content(db_path: Path, tmp_path: Path) -> None:
    snapshot = tmp_path / "snap.json"
    content = {"experiment_id": 7, "experiment_name": "x", "metrics": []}
    snapshot.write_text(json.dumps(content))
    client = TestClient(create_app(db_path, snapshot))
    assert client.get("/api/flagsmith").json() == content


def test_index_serves_the_page(db_path: Path, tmp_path: Path) -> None:
    client = TestClient(create_app(db_path, tmp_path / "snap.json"))
    response = client.get("/")
    assert response.status_code == 200
    assert "SkillBench" in response.text


async def read_stream(db_path: Path) -> list[str]:
    stream = event_stream(FakeRequest(), db_path, poll_seconds=0.01)  # type: ignore[arg-type]
    messages = [await anext(stream)]
    store = RunStore(db_path)
    store.record(make_run("v2", 2, True))
    store.close()
    messages.append(await anext(stream))
    await stream.aclose()
    return messages


def test_event_stream_sends_snapshot_then_new_runs(db_path: Path) -> None:
    first, second = asyncio.run(asyncio.wait_for(read_stream(db_path), timeout=3))
    assert first.startswith("event: snapshot")
    assert len(json.loads(first.split("data: ", 1)[1])) == 3
    assert second.startswith("event: run")
    assert json.loads(second.split("data: ", 1)[1])["seed"] == 2


def test_summary_is_scoped_to_the_snapshot_experiment(tmp_path: Path) -> None:
    import json

    from skillbench.store import RunRecord, RunStore

    db_path = tmp_path / "runs.sqlite"
    store = RunStore(db_path)
    base = {
        "suite": "s",
        "task_id": "t",
        "seed": 0,
        "variant": "v2",
        "in_experiment": True,
        "passed": True,
        "within_budget": True,
        "input_tokens": 1,
        "output_tokens": 1,
        "duration_ms": 1,
        "error": None,
        "started_at": "x",
        "finished_at": "y",
    }
    store.record(RunRecord(identity="a", experiment_id=1, **base))
    store.record(RunRecord(identity="a", experiment_id=2, **base))
    store.close()
    snapshot = tmp_path / "snap.json"
    snapshot.write_text(json.dumps({"experiment_id": 2}))
    client = TestClient(create_app(db_path, snapshot))
    assert client.get("/api/summary").json()["variants"][0]["runs"] == 1
