"""SQLite run log. One row per agent run; local counts only, never Flagsmith's numbers."""

from __future__ import annotations

import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    identity TEXT NOT NULL,
    suite TEXT NOT NULL,
    task_id TEXT NOT NULL,
    seed INTEGER NOT NULL,
    variant TEXT NOT NULL,
    in_experiment INTEGER NOT NULL,
    experiment_id INTEGER,
    passed INTEGER NOT NULL,
    within_budget INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    duration_ms INTEGER NOT NULL,
    error TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS runs_identity ON runs(identity);
"""


@dataclass(frozen=True)
class RunRecord:
    identity: str
    suite: str
    task_id: str
    seed: int
    variant: str
    in_experiment: bool
    experiment_id: int | None
    passed: bool
    within_budget: bool
    input_tokens: int
    output_tokens: int
    duration_ms: int
    error: str | None
    started_at: str
    finished_at: str

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class VariantSummary:
    variant: str
    runs: int
    passed: int
    within_budget: int
    errors: int
    mean_total_tokens: float

    @property
    def pass_rate(self) -> float:
        return self.passed / self.runs if self.runs else 0.0

    @property
    def budget_rate(self) -> float:
        return self.within_budget / self.runs if self.runs else 0.0


def _scope(condition: str | None, experiment_id: int | None) -> tuple[str, tuple[int, ...]]:
    """WHERE clause and params; identities repeat across experiments, so queries scope by id."""
    clauses = [condition] if condition else []
    params: tuple[int, ...] = ()
    if experiment_id is not None:
        clauses.append("experiment_id = ?")
        params = (experiment_id,)
    return ("WHERE " + " AND ".join(clauses)) if clauses else "", params


class RunStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # One connection shared across runner threads; sqlite serialises writes itself.
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    def record(self, run: RunRecord) -> int:
        row = asdict(run)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{key}" for key in row)
        cursor = self._conn.execute(f"INSERT INTO runs ({columns}) VALUES ({placeholders})", row)
        return int(cursor.lastrowid or 0)

    def completed_identities(self, experiment_id: int | None = None) -> set[str]:
        """Identities with an error-free run in this experiment; reruns skip these."""
        where, params = _scope("error IS NULL", experiment_id)
        rows = self._conn.execute(f"SELECT identity FROM runs {where}", params).fetchall()
        return {row["identity"] for row in rows}

    def errored_identities(self, experiment_id: int | None = None) -> set[str]:
        """Identities whose only runs errored; a rerun retries them under the same identity."""
        where, params = _scope("error IS NOT NULL", experiment_id)
        rows = self._conn.execute(f"SELECT identity FROM runs {where}", params).fetchall()
        return {row["identity"] for row in rows} - self.completed_identities(experiment_id)

    def summaries(self, experiment_id: int | None = None) -> list[VariantSummary]:
        where, params = _scope(None, experiment_id)
        rows = self._conn.execute(
            f"""
            SELECT variant, COUNT(*) AS runs, SUM(passed) AS passed,
                   SUM(within_budget) AS within_budget,
                   SUM(error IS NOT NULL) AS errors,
                   AVG(input_tokens + output_tokens) AS mean_total_tokens
            FROM runs {where} GROUP BY variant ORDER BY variant
            """,
            params,
        ).fetchall()
        return [
            VariantSummary(
                variant=row["variant"],
                runs=row["runs"],
                passed=row["passed"] or 0,
                within_budget=row["within_budget"] or 0,
                errors=row["errors"] or 0,
                mean_total_tokens=float(row["mean_total_tokens"] or 0.0),
            )
            for row in rows
        ]

    def counts_by_variant(self, experiment_id: int | None = None) -> dict[str, int]:
        """Distinct enrolled identities per variant, the local input to the sample ratio check."""
        where, params = _scope("in_experiment = 1", experiment_id)
        rows = self._conn.execute(
            f"SELECT variant, COUNT(DISTINCT identity) AS n FROM runs {where} GROUP BY variant",
            params,
        ).fetchall()
        return {row["variant"]: row["n"] for row in rows}

    def runs_after(self, last_id: int, limit: int = 200) -> list[dict[str, object]]:
        rows = self._conn.execute(
            "SELECT * FROM runs WHERE id > ? ORDER BY id LIMIT ?", (last_id, limit)
        ).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        self._conn.close()
