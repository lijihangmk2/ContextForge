"""Project and profile handling shared by CLI commands."""

from __future__ import annotations

import sys

import typer
from rich.console import Console

from ctxforge.core.injection import SimpleInjection
from ctxforge.core.profile import ProfileManager
from ctxforge.core.project import Project
from ctxforge.exceptions import CForgeError, ProjectNotFoundError
from ctxforge.spec.schema import ProfileConfig

console = Console()


def get_project() -> Project:
    try:
        return Project.load()
    except ProjectNotFoundError as exc:
        console.print(
            "[red]Error:[/red] No ctxforge project found. Run [bold]ctxforge init[/bold] first."
        )
        raise typer.Exit(1) from exc
    except CForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc


def resolve_profiles(
    pm: ProfileManager,
    profile: str | None,
    *,
    allow_all: bool = False,
    all_profiles: bool = False,
    allow_number: bool = False,
) -> list[str]:
    """Resolve explicit names before offering an interactive selection."""
    if profile and all_profiles:
        raise typer.BadParameter("Choose a profile name or --all.")
    if profile:
        try:
            return [pm.resolve(profile)]
        except CForgeError as exc:
            console.print(f"[red]Error:[/red] {exc}")
            raise typer.Exit(1) from exc

    names = pm.list_names()
    if not names:
        console.print("[red]Error:[/red] No profiles found.")
        raise typer.Exit(1)
    if all_profiles or len(names) == 1:
        return names
    if not sys.stdin.isatty():
        if allow_number:
            for index, name in enumerate(names, 1):
                console.print(f"  [{index}] {name}")
            choice = sys.stdin.readline().strip()
            if choice.isdecimal() and 1 <= int(choice) <= len(names):
                return [names[int(choice) - 1]]
        hint = " or use --all" if allow_all else ""
        console.print(f"[red]Error:[/red] Multiple profiles. Specify a profile name{hint}.")
        raise typer.Exit(1)

    import questionary

    choices = names + ["* all"] if allow_all else names
    selected = questionary.select("Select profile:", choices=choices).ask()
    if selected is None:
        raise typer.Exit(0)
    return names if selected == "* all" else [selected]


def show_profile(config: ProfileConfig) -> None:
    console.print(f"[bold]{config.profile.name}[/bold]")
    if config.profile.description:
        console.print(f"  Description: {config.profile.description}")
    if config.role.prompt:
        console.print(f"  Role prompt: {config.role.prompt}")
    if config.cli.name:
        console.print(f"  CLI: {config.cli.name}")
    records = SimpleInjection.work_record_paths(config)
    if records:
        console.print(f"  Work record: {', '.join(records)}")
    if config.key_files.paths:
        console.print(f"  Key files: {', '.join(config.key_files.paths)}")
    console.print(f"  Injection: {config.injection.strategy} ({config.injection.order})")
