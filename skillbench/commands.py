"""One function per CLI command: wire dependencies, print with Rich, return an exit code."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from skillbench import analysis, flagsmith_admin, report, state
from skillbench.approval import (
    ApprovalRecord,
    record_approval,
    render_decision_card,
    request_approval,
    utc_now_iso,
)
from skillbench.context import (
    Context,
    approver_name,
    current_experiment,
    load_context,
    today_yyyymmdd,
)
from skillbench.dashboard.app import run_server
from skillbench.runner import RunDeps, RunPlan, load_skills, run_all
from skillbench.store import RunRecord, VariantSummary
from skillbench.suite import load_suite

EXIT_OK = 0
EXIT_NOT_APPROVED = 1
EXIT_INCONCLUSIVE = 3


def _print_steps(console: Console, lines: list[str], dry_run: bool) -> None:
    title = "Planned Flagsmith changes (dry run)" if dry_run else "Planned Flagsmith changes"
    console.print(Panel("\n".join(f"- {line}" for line in lines) or "- nothing to do", title=title))


def init(console: Console, config_path: Path, dry_run: bool, approver: str | None) -> int:
    ctx = load_context(config_path, need_anthropic=False)
    admin = ctx.admin()
    plan = flagsmith_admin.plan_init(ctx.cfg, ctx.env_key, admin, today_yyyymmdd())
    _print_steps(console, flagsmith_admin.describe(plan), dry_run)
    if dry_run:
        return EXIT_OK
    if plan.steps and not request_approval(console.input, "apply these changes to Flagsmith"):
        console.print("[yellow]not approved; nothing changed[/yellow]")
        return EXIT_NOT_APPROVED
    result = flagsmith_admin.apply_init(plan, admin)
    _save_init(ctx, result, approver)
    for warning in result.warnings:
        console.print(f"[yellow]warning:[/yellow] {warning}")
    console.print(
        f"experiment [bold]{result.experiment.name}[/bold] (id {result.experiment.id}) "
        f"is {result.experiment.status} in environment {plan.environment.name}"
    )
    return EXIT_OK


def _save_init(ctx: Context, result: flagsmith_admin.InitResult, approver: str | None) -> None:
    option = flagsmith_admin.option_for_key(result.feature, ctx.cfg.variant)
    state.save_experiment(
        ctx.cfg.state_dir,
        state.ExperimentState(
            experiment_id=result.experiment.id,
            experiment_name=result.experiment.name,
            feature_id=result.feature.id,
            environment_name=result.environment.name,
            variant_option_id=option.id,
            created_at=utc_now_iso(),
        ),
    )
    if result.created:
        record_approval(
            ctx.approvals_path(),
            ApprovalRecord(
                approver_name(approver), utc_now_iso(), "init", {"created": result.created}, True
            ),
        )


def _local_table(summaries: list[VariantSummary]) -> Table:
    table = Table(title="Local run log (SQLite)")
    for column in ("variant", "runs", "pass rate", "within budget", "errors", "mean tokens"):
        table.add_column(column)
    for row in summaries:
        table.add_row(
            row.variant,
            str(row.runs),
            f"{row.pass_rate:.1%}",
            f"{row.budget_rate:.1%}",
            str(row.errors),
            f"{row.mean_total_tokens:.0f}",
        )
    return table


def run(console: Console, config_path: Path, seeds: int | None) -> int:
    ctx = load_context(config_path, need_anthropic=True)
    experiment = current_experiment(ctx, ctx.admin())
    if experiment.status != "running":
        console.print(
            f"[red]experiment {experiment.name} is {experiment.status}, not running[/red]"
        )
        return EXIT_NOT_APPROVED
    store = ctx.store()
    plan = RunPlan(
        suite=load_suite(ctx.cfg.suite_path()),
        seeds=seeds or ctx.cfg.seeds,
        concurrency=ctx.cfg.concurrency,
        model=ctx.cfg.model,
        token_budget=ctx.cfg.token_budget,
        skip_identities=store.completed_identities(experiment.id),
    )
    assigner = ctx.assigner()
    deps = RunDeps(assigner=assigner, agent=ctx.agent(), store=store, skills=load_skills(ctx.cfg))
    console.print(
        f"experiment {experiment.name}: {len(plan.suite.tasks)} tasks x {plan.seeds} seeds, "
        f"{len(plan.skip_identities)} already done, concurrency {plan.concurrency}"
    )
    try:
        run_all(plan, deps, progress=lambda rec, done, total: _print_run(console, rec, done, total))
    finally:
        assigner.close()
    console.print(_local_table(store.summaries(experiment.id)))
    _warn_errored(console, store.errored_identities(experiment.id))
    console.print("events sent to Flagsmith; run `skillbench results` after a few minutes")
    return EXIT_OK


def _warn_errored(console: Console, errored: set[str]) -> None:
    if not errored:
        return
    # an exposed identity with no outcome counts as a failure in Flagsmith; retry before judging
    console.print(
        f"[yellow]{len(errored)} runs errored and were exposed without an outcome; "
        "rerun `skillbench run` to retry them under the same identities[/yellow]"
    )


def _print_run(console: Console, rec: RunRecord, done: int, total: int) -> None:
    if rec.error:
        outcome = f"[red]error[/red] {rec.error[:80]}"
    else:
        outcome = "[green]pass[/green]" if rec.passed else "[yellow]fail[/yellow]"
    console.print(
        f"[{done}/{total}] {rec.task_id} seed {rec.seed} -> {rec.variant}: {outcome} "
        f"({rec.total_tokens} tokens)"
    )


def _fresh_snapshot(ctx: Context, admin: flagsmith_admin.AdminClient, refresh: bool) -> dict:
    experiment = current_experiment(ctx, admin)
    counts = ctx.store().counts_by_variant(experiment.id)
    snapshot = analysis.fetch_snapshot(
        admin,
        ctx.env_key,
        experiment,
        counts,
        ctx.cfg.decision,
        ctx.cfg.variant,
        refresh,
        utc_now_iso(),
    )
    analysis.write_snapshot(snapshot, ctx.snapshot_path())
    return snapshot.to_dict()


def results(console: Console, config_path: Path, refresh: bool) -> int:
    ctx = load_context(config_path, need_anthropic=False)
    snapshot = _fresh_snapshot(ctx, ctx.admin(), refresh)
    console.print(render_decision_card(snapshot, ctx.cfg.variant))
    store = ctx.store()
    console.print(_local_table(store.summaries(snapshot["experiment_id"])))
    _warn_errored(console, store.errored_identities(snapshot["experiment_id"]))
    return EXIT_OK if snapshot["verdict"]["ship"] else EXIT_INCONCLUSIVE


def _write_report(ctx: Context, snapshot: dict, approval: ApprovalRecord | None) -> Path:
    data = report.ReportInput(
        skill=ctx.cfg.skill,
        control=ctx.cfg.control,
        variant=ctx.cfg.variant,
        model=ctx.cfg.model,
        token_budget=ctx.cfg.token_budget,
        hypothesis=ctx.cfg.hypothesis_text(),
        snapshot=snapshot,
        local=ctx.store().summaries(snapshot["experiment_id"]),
        approval=approval,
    )
    path = report.report_path(ctx.cfg.skill)
    report.write_report(path, report.render_report(data))
    return path


def promote(
    console: Console, config_path: Path, dry_run: bool, keep_control: bool, approver: str | None
) -> int:
    ctx = load_context(config_path, need_anthropic=False)
    admin = ctx.admin()
    experiment = current_experiment(ctx, admin)
    snapshot = _fresh_snapshot(ctx, admin, refresh=False)
    console.print(render_decision_card(snapshot, ctx.cfg.variant))
    action, change = _promotion_change(ctx, experiment, snapshot, keep_control)
    if action is None:
        console.print(
            "[yellow]verdict is not 'ship'; keeping control. Use --keep-control to end "
            "the experiment serving control.[/yellow]"
        )
        _write_report(ctx, snapshot, None)
        return EXIT_INCONCLUSIVE
    _print_steps(console, [f"{action}: {change}"], dry_run)
    if dry_run:
        return EXIT_OK
    approved = request_approval(console.input, action)
    record = ApprovalRecord(approver_name(approver), utc_now_iso(), action, change, approved)
    record_approval(ctx.approvals_path(), record)
    if not approved:
        console.print("[yellow]not approved; nothing changed[/yellow]")
        return EXIT_NOT_APPROVED
    _apply_promotion(admin, ctx, experiment, keep_control)
    path = _write_report(ctx, snapshot, record)
    console.print(f"done; report written to {path}")
    return EXIT_OK


def _promotion_change(
    ctx: Context, experiment: flagsmith_admin.ExperimentInfo, snapshot: dict, keep_control: bool
) -> tuple[str | None, dict]:
    if keep_control:
        return (
            f"complete experiment {experiment.name} serving {ctx.cfg.control}",
            {"experiment_id": experiment.id, "rollout_decision": "control"},
        )
    if not snapshot["verdict"]["ship"]:
        return None, {}
    return (
        f"complete experiment {experiment.name} and roll {ctx.cfg.variant} out to 100%",
        {"experiment_id": experiment.id, "rollout_decision": "variant", "variant": ctx.cfg.variant},
    )


def _apply_promotion(
    admin: flagsmith_admin.AdminClient,
    ctx: Context,
    experiment: flagsmith_admin.ExperimentInfo,
    keep_control: bool,
) -> None:
    if keep_control:
        flagsmith_admin.keep_control(admin, ctx.env_key, experiment)
        return
    flagsmith_admin.promote(admin, ctx.env_key, experiment, ctx.cfg.variant)


def rollback(console: Console, config_path: Path, dry_run: bool, approver: str | None) -> int:
    ctx = load_context(config_path, need_anthropic=False)
    admin = ctx.admin()
    feature = flagsmith_admin.find_skill_feature(ctx.cfg, ctx.env_key, admin)
    change = {
        "feature": feature.name,
        "environment_default": {"value": ctx.cfg.control, "variant_weights": {ctx.cfg.variant: 0}},
    }
    action = f"restore {ctx.cfg.control} to 100% on {feature.name}"
    _print_steps(console, [f"{action}: {change}"], dry_run)
    if dry_run:
        return EXIT_OK
    approved = request_approval(console.input, action)
    record = ApprovalRecord(approver_name(approver), utc_now_iso(), "rollback", change, approved)
    record_approval(ctx.approvals_path(), record)
    if not approved:
        console.print("[yellow]not approved; nothing changed[/yellow]")
        return EXIT_NOT_APPROVED
    flagsmith_admin.rollback(admin, ctx.env_key, feature, ctx.cfg.control)
    console.print(f"{feature.name} now serves {ctx.cfg.control} to everyone")
    return EXIT_OK


def dashboard(console: Console, config_path: Path, port: int) -> int:
    ctx = load_context(config_path, need_anthropic=False)
    console.print(f"dashboard at http://127.0.0.1:{port} (Ctrl+C to stop)")
    run_server(ctx.cfg.db_path(), ctx.snapshot_path(), port=port)
    return EXIT_OK
