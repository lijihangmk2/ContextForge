"""ctxforge profile sub-commands (create / list / show / edit)."""

from __future__ import annotations

import typer
from rich.console import Console
from rich.table import Table

from ctxforge.analysis.cli_detector import detect_ai_clis
from ctxforge.console.common import get_project, show_profile
from ctxforge.core.profile import ProfileManager
from ctxforge.exceptions import CForgeError
from ctxforge.interaction import confirm, prompt, select_cli

console = Console()
profile_app = typer.Typer(
    name="profile",
    help="Manage AI role profiles.",
    no_args_is_help=True,
)


@profile_app.command("list")
def list_command() -> None:
    """List all profiles."""
    project = get_project()
    pm = ProfileManager(project.profiles_dir)

    names = pm.list_names()
    if not names:
        console.print("[yellow]No profiles found.[/yellow]")
        return

    table = Table(title="Profiles")
    table.add_column("Name")
    for name in names:
        table.add_row(name)
    console.print(table)


@profile_app.command("create")
def create_command(
    name: str = typer.Argument(..., help="Profile name."),
    description: str = typer.Option("", "--desc", "-d", help="Role description."),
    role_prompt: str = typer.Option("", "--prompt", "-p", help="Role prompt."),
    key_files: str = typer.Option("", "--files", "-f", help="Comma-separated key file paths."),
) -> None:
    """Create a new profile."""
    project = get_project()
    pm = ProfileManager(project.profiles_dir)

    files = [f.strip() for f in key_files.split(",") if f.strip()] if key_files else []
    cli = project.config.cli
    cli_name = cli.active
    if not cli_name and len(cli.detected) == 1:
        cli_name = cli.detected[0]
    try:
        pm.create(
            name=name, description=description, role_prompt=role_prompt,
            key_files=files, cli_name=cli_name,
        )
    except CForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    console.print(f"[green]Created profile '{name}'.[/green]")
    if not cli_name:
        console.print(f"Select a CLI with [bold]ctxforge profile edit {name}[/bold].")


@profile_app.command("edit")
def edit_command(
    name: str = typer.Argument(..., help="Profile name to edit."),
) -> None:
    """Interactively edit a profile's settings."""
    project = get_project()
    pm = ProfileManager(project.profiles_dir)

    try:
        config = pm.load(name)
    except CForgeError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    console.print(f"[bold]Editing profile '{name}'[/bold]\n")

    new_name = prompt("Profile name", default=config.profile.name)
    description = prompt("Description", default=config.profile.description)
    role_prompt = prompt("Role prompt", default=config.role.prompt)

    # CLI selection
    detected_clis = detect_ai_clis()
    cli_name = select_cli(detected_clis, current=config.cli.name)

    # Auto-approve
    auto_approve = confirm(
        "Auto-approve CLI operations?",
        default=config.cli.auto_approve,
    )

    try:
        updated = pm.edit(
            name,
            new_name=new_name if new_name != name else None,
            description=description,
            role_prompt=role_prompt,
            cli_name=cli_name,
            auto_approve=auto_approve,
        )
    except CForgeError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    display_name = updated.profile.name
    if new_name != name:
        console.print(f"\n[green]Renamed and updated profile '{name}' → '{display_name}'.[/green]")
    else:
        console.print(f"\n[green]Updated profile '{display_name}'.[/green]")


@profile_app.command("show")
def show_command(
    name: str = typer.Argument(..., help="Profile name."),
) -> None:
    """Show profile details."""
    project = get_project()
    pm = ProfileManager(project.profiles_dir)

    try:
        profile = pm.load(name)
    except CForgeError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    show_profile(profile)
