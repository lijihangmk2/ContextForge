"""ctxforge clean command."""

from __future__ import annotations

import shutil
from pathlib import Path

import typer
from rich.console import Console

from ctxforge.core.project import CTXFORGE_DIR
from ctxforge.interaction import confirm
from ctxforge.storage.claude_settings import sync_claude_memory_hooks
from ctxforge.storage.commands_writer import COMMAND_FILES

console = Console()


def clean_command(
    path: Path = typer.Argument(
        Path("."),
        help="Project root directory.",
        exists=True,
        file_okay=False,
        resolve_path=True,
    ),
) -> None:
    """Remove all ctxforge configuration (.ctxforge/ directory)."""
    ctxforge_dir = path / CTXFORGE_DIR

    if not ctxforge_dir.exists():
        console.print(f"[yellow]Nothing to clean:[/yellow] {CTXFORGE_DIR}/ not found.")
        return

    if not confirm(f"Delete {ctxforge_dir} and all its contents?"):
        console.print("Cancelled.")
        return

    sync_claude_memory_hooks(path, None)
    shutil.rmtree(ctxforge_dir)
    console.print(f"[bold green]Removed[/bold green] {CTXFORGE_DIR}/")

    # Clean up generated slash commands
    commands_dir = path / ".claude" / "commands"
    if commands_dir.is_dir():
        removed = []
        for name in COMMAND_FILES.values():
            cmd_file = commands_dir / name
            if cmd_file.exists():
                cmd_file.unlink()
                removed.append(name)
        if removed:
            console.print(
                f"[bold green]Removed[/bold green] {len(removed)} slash command(s) "
                f"from .claude/commands/"
            )
