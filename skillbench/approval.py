"""Decision card and the typed-approval gate for changes to Flagsmith."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from rich.console import Group, RenderableType
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

APPROVE_WORD = "approve"


@dataclass(frozen=True)
class ApprovalRecord:
    approver: str
    timestamp: str
    action: str
    change: dict[str, object]
    approved: bool


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _format_rate(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _metric_table(snapshot: dict, variant: str) -> Table:
    table = Table(box=None, pad_edge=False, show_edge=False)
    for column in ("metric", "role", "control", variant, "lift", "95% CI", "chance to win"):
        table.add_column(column)
    for metric in snapshot["metrics"]:
        inference = metric.get("inference")
        table.add_row(
            metric["key"],
            metric["role"],
            f"{_format_rate(metric['control']['rate'])} (n={metric['control']['n']})",
            f"{_format_rate(metric['variant']['rate'])} (n={metric['variant']['n']})",
            _format_rate(inference["lift"]) if inference else "collecting data",
            f"[{inference['ci_low']:+.1%}, {inference['ci_high']:+.1%}]" if inference else "-",
            _format_rate(inference["chance_to_win"]) if inference else "-",
        )
    return table


def _srm_line(snapshot: dict) -> Text:
    local = snapshot["local_srm"]
    flagsmith_p = snapshot.get("flagsmith_srm_p_value")
    flagsmith_part = (
        f"Flagsmith SRM p={flagsmith_p:.3f}"
        if flagsmith_p is not None
        else ("Flagsmith SRM: not reported")
    )
    local_part = (
        f"local SRM p={local['p_value']:.3f} ({'ok' if local['passed'] else 'MISMATCH'})"
        if local.get("p_value") is not None
        else f"local SRM: {local.get('note') or 'n/a'}"
    )
    return Text(f"{flagsmith_part} | {local_part} | exposures {snapshot['exposures']}")


def render_decision_card(snapshot: dict, variant: str) -> Panel:
    """Boxed card: Flagsmith's numbers, the verdict, and what approval would change."""
    verdict = snapshot["verdict"]
    status = {"ship": "green", "keep_control": "red"}.get(verdict["status"], "yellow")
    header = Text.assemble(
        (f"{snapshot['experiment_name']}  ", "bold"),
        (f"status={snapshot['status']}  as of {snapshot.get('as_of') or 'never'}", "dim"),
    )
    verdict_text = Text(f"verdict: {verdict['status']}", style=f"bold {status}")
    reasons = Text("\n".join(f"- {reason}" for reason in verdict["reasons"]))
    body: list[RenderableType] = [header, _metric_table(snapshot, variant), _srm_line(snapshot)]
    body += [verdict_text, reasons]
    return Panel(Group(*body), title="Decision card (numbers from Flagsmith)", expand=False)


def request_approval(ask: Callable[[str], str], action: str) -> bool:
    """Only the literal word 'approve' counts; anything else is a rejection."""
    answer = ask(f"Type '{APPROVE_WORD}' to {action}, anything else to abort: ")
    return answer.strip().lower() == APPROVE_WORD


def record_approval(path: Path, record: ApprovalRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(asdict(record)) + "\n")
