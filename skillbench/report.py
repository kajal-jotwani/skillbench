"""Render EXPERIMENT_REPORT-<skill>.md from the saved Flagsmith snapshot and local counts."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from skillbench.approval import ApprovalRecord
from skillbench.store import VariantSummary


@dataclass(frozen=True)
class ReportInput:
    skill: str
    control: str
    variant: str
    model: str
    token_budget: int
    hypothesis: str
    snapshot: dict
    local: list[VariantSummary]
    approval: ApprovalRecord | None


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def _flagsmith_table(snapshot: dict, variant: str) -> list[str]:
    lines = [
        f"| Metric (Flagsmith) | Role | control | {variant} | Lift | 95% CI | Chance to win |",
        "|---|---|---|---|---|---|---|",
    ]
    for metric in snapshot["metrics"]:
        inference = metric.get("inference")
        lift = _pct(inference["lift"]) if inference else "collecting data"
        ci = f"[{inference['ci_low']:+.1%}, {inference['ci_high']:+.1%}]" if inference else "-"
        chance = _pct(inference["chance_to_win"]) if inference else "-"
        lines.append(
            f"| {metric['key']} | {metric['role']} | "
            f"{_pct(metric['control']['rate'])} (n={metric['control']['n']}) | "
            f"{_pct(metric['variant']['rate'])} (n={metric['variant']['n']}) | "
            f"{lift} | {ci} | {chance} |"
        )
    return lines


def _local_table(local: list[VariantSummary]) -> list[str]:
    lines = [
        "| Variant (local) | Runs | Pass rate | Within budget | Errors | Mean tokens |",
        "|---|---|---|---|---|---|",
    ]
    for row in local:
        lines.append(
            f"| {row.variant} | {row.runs} | {_pct(row.pass_rate)} | "
            f"{_pct(row.budget_rate)} | {row.errors} | {row.mean_total_tokens:.0f} |"
        )
    return lines


def _srm_lines(snapshot: dict) -> list[str]:
    local = snapshot["local_srm"]
    flagsmith_p = snapshot.get("flagsmith_srm_p_value")
    lines = [
        "Flagsmith sample ratio p-value: "
        + (f"{flagsmith_p:.3f}" if flagsmith_p is not None else "not reported"),
    ]
    if local.get("p_value") is None:
        lines.append(f"Local sample ratio check: {local.get('note') or 'n/a'}")
    else:
        state = "passed" if local["passed"] else "MISMATCH, do not trust the result"
        lines.append(f"Local sample ratio check: p={local['p_value']:.3f} ({state})")
    lines.append(f"Local identity counts: {local['counts']}")
    return lines


def _decision_lines(data: ReportInput) -> list[str]:
    verdict = data.snapshot["verdict"]
    lines = [f"Verdict: **{verdict['status']}**", ""]
    lines += [f"- {reason}" for reason in verdict["reasons"]]
    if data.approval is None:
        lines += ["", "No rollout action has been approved yet."]
        return lines
    state = "approved" if data.approval.approved else "rejected"
    lines += [
        "",
        f"Action `{data.approval.action}` {state} by {data.approval.approver} "
        f"at {data.approval.timestamp}.",
        f"Change: `{data.approval.change}`",
    ]
    return lines


def render_report(data: ReportInput) -> str:
    snapshot = data.snapshot
    sections = [
        f"# Experiment report: {data.skill}",
        "",
        f"Flagsmith experiment `{snapshot['experiment_name']}` (id {snapshot['experiment_id']}), "
        f"status `{snapshot['status']}`, results as of {snapshot.get('as_of') or 'never'}.",
        "",
        "## Hypothesis",
        "",
        data.hypothesis,
        "",
        "## Setup",
        "",
        f"- Skill `{data.skill}`: `{data.control}` (control) vs `{data.variant}`",
        f"- Model `{data.model}`, token budget {data.token_budget} tokens per run",
        "- Assignment: Flagsmith multivariate flag `skill_variant`, 100% enrolled, 50/50 split",
        f"- Exposures (Flagsmith): {snapshot['exposures']}",
        "",
        "## Results (Flagsmith)",
        "",
        *_flagsmith_table(snapshot, data.variant),
        "",
        *_srm_lines(snapshot),
        "",
        "## Local run log (SQLite, for cross-checking only)",
        "",
        *_local_table(data.local),
        "",
        "## Decision",
        "",
        *_decision_lines(data),
        "",
    ]
    return "\n".join(sections)


def report_path(skill: str, root: Path = Path(".")) -> Path:
    return root / f"EXPERIMENT_REPORT-{skill}.md"


def write_report(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
