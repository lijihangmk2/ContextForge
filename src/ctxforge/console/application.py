"""ctxforge CLI application."""

from __future__ import annotations

import typer
from setproctitle import setproctitle

from ctxforge.__version__ import __version__
from ctxforge.console.commands.clean import clean_command
from ctxforge.console.commands.cred import cred_app
from ctxforge.console.commands.ctx import ctx_app
from ctxforge.console.commands.hook import hook_app
from ctxforge.console.commands.init import init_command
from ctxforge.console.commands.mempalace import app as mempalace_app
from ctxforge.console.commands.profile import profile_app
from ctxforge.console.commands.run import run_command
from ctxforge.console.commands.tool import tool_app

app = typer.Typer(
    name="ctxforge",
    help="Manage project context and profiles for Claude Code and Codex.",
    no_args_is_help=True,
    add_completion=False,
)


def version_callback(value: bool) -> None:
    if value:
        typer.echo(f"ctxforge {__version__}")
        raise typer.Exit()


@app.callback()
def main_callback(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show version and exit.",
        callback=version_callback,
        is_eager=True,
    ),
) -> None:
    """Handle global options before dispatching the command."""


app.command(name="init")(init_command)
app.command(name="run")(run_command)
app.command(name="clean")(clean_command)
app.add_typer(cred_app, name="cred")
app.add_typer(profile_app, name="profile")
app.add_typer(ctx_app, name="ctx")
app.add_typer(tool_app, name="tool")
app.add_typer(mempalace_app, name="mempalace")
app.add_typer(hook_app, name="hook", hidden=True)


def main() -> None:
    setproctitle("ctxforge")
    app()
