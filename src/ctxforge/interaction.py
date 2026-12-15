"""Shared terminal prompts for CLI commands and configuration migrations."""

from __future__ import annotations

import sys

import typer
from rich.console import Console

console = Console()


def prompt(text: str, default: str = "", *, exit_on_cancel: bool = False) -> str:
    """Prompt for input with proper CJK wide-character handling."""
    if sys.stdin.isatty():
        import questionary

        result = questionary.text(text, default=default).ask()
        if result is None:
            if exit_on_cancel:
                raise typer.Exit(0)
            return default
        return result.strip() or default
    # Fallback for piped input (tests, CI)
    if default:
        console.print(f"{text} \\[{default}]: ", end="")
    else:
        console.print(f"{text}: ", end="")
    value = sys.stdin.readline().strip()
    return value if value else default


def confirm(text: str, default: bool = False) -> bool:
    """Yes/no prompt bypassing readline."""
    hint = "Y/n" if default else "y/N"
    console.print(f"{text} \\[{hint}]: ", end="")
    value = sys.stdin.readline().strip().lower()
    if not value:
        return default
    return value in ("y", "yes")


def select_cli(detected: list[str], current: str | None = None) -> str | None:
    """Choose a CLI, using the configured one as the default when available."""
    if not detected:
        return current
    if len(detected) == 1:
        console.print(f"  CLI: [bold]{detected[0]}[/bold]")
        return detected[0]

    console.print("  Select CLI for this profile:")
    for index, name in enumerate(detected, 1):
        marker = " (current)" if name == current else ""
        note = " [yellow](unmaintained integration)[/yellow]" if name == "claude" else ""
        console.print(f"    [{index}] {name}{marker}{note}")
    default = detected.index(current) + 1 if current in detected else 1
    choice = prompt("  Choice", default=str(default))
    if choice.isdecimal() and 1 <= int(choice) <= len(detected):
        return detected[int(choice) - 1]
    return current or detected[0]
