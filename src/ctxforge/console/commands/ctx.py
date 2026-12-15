"""Inspect and maintain profile context."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from ctxforge.console.common import get_project, resolve_profiles, show_profile
from ctxforge.core.injection import SimpleInjection
from ctxforge.core.maintenance import Action, maintenance_prompt
from ctxforge.core.profile import ProfileManager
from ctxforge.exceptions import CForgeError
from ctxforge.runner.registry import get_runner
from ctxforge.spec.schema import ProfileConfig

console = Console()
ctx_app = typer.Typer(
    name="ctx",
    help="Context inspection and AI-driven maintenance.",
    no_args_is_help=True,
)


def _inspect_profile(profile: str | None) -> tuple[Path, ProfileConfig]:
    project = get_project()
    pm = ProfileManager(project.profiles_dir)
    (name,) = resolve_profiles(pm, profile)
    try:
        return project.root, pm.load(name)
    except CForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc


@ctx_app.command("profile")
def profile_command(
    profile: str | None = typer.Argument(None, help="Profile name."),
) -> None:
    """Show profile configuration details."""
    _, config = _inspect_profile(profile)
    show_profile(config)


def _file_table(title: str, root: Path, paths: list[str]) -> Table:
    table = Table(title=title)
    table.add_column("File", style="cyan")
    table.add_column("Status", justify="center")
    table.add_column("Lines", justify="right")
    table.add_column("Chars", justify="right")
    for path in paths:
        file = root / path
        if not file.is_file():
            table.add_row(path, "[red]no[/red]", "-", "-")
            continue
        content = file.read_text(encoding="utf-8", errors="replace")
        status = "[green]yes[/green]" if content else "[yellow]empty[/yellow]"
        table.add_row(path, status, str(len(content.splitlines())), f"{len(content):,}")
    return table


@ctx_app.command("files")
def files_command(
    profile: str | None = typer.Argument(None, help="Profile name."),
) -> None:
    """List work records and key files with their sizes."""
    root, config = _inspect_profile(profile)
    name = config.profile.name
    records = SimpleInjection.work_record_paths(config)
    console.print(_file_table(f"Work record — {name}", root, records))
    if config.key_files.paths:
        console.print(_file_table(f"Key files — {name}", root, config.key_files.paths))
    else:
        console.print(f"[yellow]No key files configured for profile '{name}'.[/yellow]")


def _maintain(action: Action, profile: str | None, all_profiles: bool) -> None:
    project = get_project()
    pm = ProfileManager(project.profiles_dir)
    targets = resolve_profiles(pm, profile, allow_all=True, all_profiles=all_profiles)
    label = "Updating" if action == "update" else "Compressing"
    for name in targets:
        try:
            config = pm.prepare(name, project.config)
            cli_name = config.cli.name or project.config.cli.active
            if not cli_name:
                raise CForgeError(f"No CLI configured. Run ctxforge profile edit {name}.")
            prompt = maintenance_prompt(action, name, config.work_record.files)
            console.print(f"[bold]{label}[/bold] profile=[cyan]{name}[/cyan]")
            result = get_runner(cli_name).run_oneshot(prompt, auto_approve=config.cli.auto_approve)
        except CForgeError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(1) from exc
        if not result.ok:
            raise typer.Exit(result.exit_code)


@ctx_app.command("update")
def update_command(
    profile: str | None = typer.Argument(None, help="Profile name."),
    all_: bool = typer.Option(False, "--all", help="Process all profiles."),
) -> None:
    """Ask the AI to update work records and outdated key files."""
    _maintain("update", profile, all_)


@ctx_app.command("compress")
def compress_command(
    profile: str | None = typer.Argument(None, help="Profile name."),
    all_: bool = typer.Option(False, "--all", help="Process all profiles."),
) -> None:
    """Ask the AI to review and condense work records and key files."""
    _maintain("compress", profile, all_)
