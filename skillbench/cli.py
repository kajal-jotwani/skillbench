"""Typer commands. Each one parses options, builds dependencies and calls one function."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from skillbench import commands, context
from skillbench.config import DEFAULT_CONFIG_PATH, ConfigError
from skillbench.flagsmith_admin import FlagsmithAdminError

app = typer.Typer(
    help="A/B test agent skills with Flagsmith experiments.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()

ConfigOption = Annotated[Path, typer.Option("--config", "-c", help="Path to skillbench.yaml")]
VerboseOption = Annotated[bool, typer.Option("--verbose", "-v", help="Debug logging")]
DryRunOption = Annotated[bool, typer.Option("--dry-run", help="Print the change, make none")]
ApproverOption = Annotated[str | None, typer.Option("--approver", help="Name recorded on approval")]


def _run(action: Callable[[], int]) -> None:
    try:
        raise typer.Exit(code=action())
    except (ConfigError, FlagsmithAdminError) as exc:
        console.print(f"[red]error:[/red] {exc}")
        raise typer.Exit(code=2) from exc


@app.command()
def init(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    dry_run: DryRunOption = False,
    approver: ApproverOption = None,
    verbose: VerboseOption = False,
) -> None:
    """Create the flag, variant, metrics and experiment in Flagsmith, then start it."""
    context.configure_logging(verbose)
    _run(lambda: commands.init(console, config, dry_run, approver))


@app.command()
def run(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    seeds: Annotated[int | None, typer.Option(help="Override seeds from skillbench.yaml")] = None,
    verbose: VerboseOption = False,
) -> None:
    """Run the task suite; Flagsmith assigns a skill version per run and receives the events."""
    context.configure_logging(verbose)
    _run(lambda: commands.run(console, config, seeds))


@app.command()
def results(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    refresh: Annotated[bool, typer.Option(help="Ask Flagsmith to recompute first")] = True,
    verbose: VerboseOption = False,
) -> None:
    """Read Flagsmith's analysis and apply the decision rule."""
    context.configure_logging(verbose)
    _run(lambda: commands.results(console, config, refresh))


@app.command()
def promote(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    dry_run: DryRunOption = False,
    keep_control: Annotated[
        bool, typer.Option("--keep-control", help="End the experiment serving control")
    ] = False,
    approver: ApproverOption = None,
    verbose: VerboseOption = False,
) -> None:
    """Show the decision card; after a typed approve, roll the winner out and write the report."""
    context.configure_logging(verbose)
    _run(lambda: commands.promote(console, config, dry_run, keep_control, approver))


@app.command()
def rollback(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    dry_run: DryRunOption = False,
    approver: ApproverOption = None,
    verbose: VerboseOption = False,
) -> None:
    """Restore control to 100% of traffic (typed approve required)."""
    context.configure_logging(verbose)
    _run(lambda: commands.rollback(console, config, dry_run, approver))


@app.command()
def dashboard(
    config: ConfigOption = DEFAULT_CONFIG_PATH,
    port: Annotated[int, typer.Option(help="Port for the local dashboard")] = 8765,
    verbose: VerboseOption = False,
) -> None:
    """Serve the live dashboard: local run feed plus Flagsmith's results."""
    context.configure_logging(verbose)
    _run(lambda: commands.dashboard(console, config, port))


if __name__ == "__main__":
    app()
