"""Dashboard server. Local counts come from the run log, Flagsmith numbers from the snapshot."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, StreamingResponse

from skillbench.store import RunStore

SNAPSHOT_RUNS = 50
POLL_SECONDS = 1.0
KEEP_ALIVE_SECONDS = 15.0
PAGE_SIZE = 200
INDEX_PATH = Path(__file__).parent / "index.html"


def sse_message(event: str, data: object) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def last_runs(store: RunStore, count: int) -> list[dict[str, object]]:
    """Newest `count` rows in id order, found by paging since the store has no tail query."""
    rows: list[dict[str, object]] = []
    last_id = 0
    while page := store.runs_after(last_id, PAGE_SIZE):
        rows = (rows + page)[-count:]
        last_id = int(str(page[-1]["id"]))
    return rows


async def event_stream(
    request: Request, db_path: Path, poll_seconds: float = POLL_SECONDS
) -> AsyncIterator[str]:
    store: RunStore | None = None
    last_id = 0
    idle = 0.0
    try:
        while not await request.is_disconnected():
            if store is None and db_path.exists():
                store = RunStore(db_path)
                snapshot = last_runs(store, SNAPSHOT_RUNS)
                last_id = int(str(snapshot[-1]["id"])) if snapshot else 0
                yield sse_message("snapshot", snapshot)
            elif store is not None:
                for row in store.runs_after(last_id):
                    last_id = int(str(row["id"]))
                    idle = 0.0
                    yield sse_message("run", row)
            if idle >= KEEP_ALIVE_SECONDS:
                idle = 0.0
                yield ": keep-alive\n\n"
            await asyncio.sleep(poll_seconds)
            idle += poll_seconds
    finally:
        if store is not None:
            store.close()


def snapshot_experiment_id(snapshot_path: Path) -> int | None:
    """The experiment the last `results` call looked at; local cards are scoped to it."""
    if not snapshot_path.exists():
        return None
    data = json.loads(snapshot_path.read_text(encoding="utf-8"))
    value = data.get("experiment_id")
    return int(value) if isinstance(value, int) else None


def read_summary(db_path: Path, experiment_id: int | None = None) -> dict[str, Any]:
    if not db_path.exists():
        return {"variants": [], "counts": {}}
    store = RunStore(db_path)
    try:
        variants = [
            {**asdict(s), "pass_rate": s.pass_rate, "budget_rate": s.budget_rate}
            for s in store.summaries(experiment_id)
        ]
        return {"variants": variants, "counts": store.counts_by_variant(experiment_id)}
    finally:
        store.close()


def create_app(db_path: Path, snapshot_path: Path) -> FastAPI:
    app = FastAPI(title="SkillBench dashboard")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return INDEX_PATH.read_text(encoding="utf-8")

    @app.get("/api/summary")
    def summary() -> dict[str, Any]:
        # identities repeat across experiments, so the cards follow the snapshot's experiment
        return read_summary(db_path, snapshot_experiment_id(snapshot_path))

    @app.get("/api/flagsmith")
    def flagsmith() -> dict[str, Any]:
        if not snapshot_path.exists():
            return {"available": False}
        data: dict[str, Any] = json.loads(snapshot_path.read_text(encoding="utf-8"))
        return data

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        return StreamingResponse(
            event_stream(request, db_path), media_type="text/event-stream", headers=headers
        )

    return app


def run_server(
    db_path: Path, snapshot_path: Path, host: str = "127.0.0.1", port: int = 8765
) -> None:
    uvicorn.run(create_app(db_path, snapshot_path), host=host, port=port, log_level="warning")
