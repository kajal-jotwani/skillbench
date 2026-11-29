from __future__ import annotations

from skillbench.approval import ApprovalRecord
from skillbench.report import ReportInput, render_report
from skillbench.store import VariantSummary


def _report_input(snapshot_dict: dict, approval: ApprovalRecord | None) -> ReportInput:
    return ReportInput(
        skill="date-utils",
        control="control",
        variant="v2",
        model="claude-haiku-5-5",
        token_budget=3000,
        hypothesis="v2 raises pass rate.",
        snapshot=snapshot_dict,
        local=[
            VariantSummary("control", 98, 70, 88, 1, 2100.4),
            VariantSummary("v2", 102, 87, 99, 0, 1500.0),
        ],
        approval=approval,
    )


def test_report_labels_flagsmith_and_local_numbers(snapshot_dict: dict) -> None:
    text = render_report(_report_input(snapshot_dict, None))
    assert "## Results (Flagsmith)" in text
    assert "| task_pass_rate | primary | 71.4% (n=98) | 85.3% (n=102) | 19.4% |" in text
    assert "collecting data" in text
    assert "| control | 98 | 71.4% |" in text
    assert "No rollout action has been approved yet." in text


def test_report_records_the_approval(snapshot_dict: dict) -> None:
    approval = ApprovalRecord(
        "kaj", "2026-11-29T10:00:00+00:00", "promote", {"variant": "v2"}, True
    )
    text = render_report(_report_input(snapshot_dict, approval))
    assert "Action `promote` approved by kaj at 2026-11-29T10:00:00+00:00." in text
