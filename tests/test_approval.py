from __future__ import annotations

import json
from pathlib import Path

from rich.console import Console

from skillbench.approval import (
    ApprovalRecord,
    record_approval,
    render_decision_card,
    request_approval,
)


def test_only_the_word_approve_approves() -> None:
    assert request_approval(lambda _: "approve", "roll out") is True
    assert request_approval(lambda _: "  Approve ", "roll out") is True
    assert request_approval(lambda _: "yes", "roll out") is False
    assert request_approval(lambda _: "", "roll out") is False


def test_decision_card_shows_flagsmith_numbers_and_verdict(snapshot_dict: dict) -> None:
    console = Console(record=True, width=140)
    console.print(render_decision_card(snapshot_dict, "v2"))
    text = console.export_text()
    assert "task_pass_rate" in text
    assert "99.1%" in text
    assert "collecting data" in text
    assert "inconclusive" in text
    assert "Flagsmith" in text


def test_record_approval_appends_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "state" / "approvals.jsonl"
    record = ApprovalRecord("kaj", "2026-11-29T10:00:00+00:00", "promote", {"to": "v2"}, True)
    record_approval(path, record)
    record_approval(path, record)
    lines = path.read_text().splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["action"] == "promote"
