"""ctxforge run command."""

from __future__ import annotations

import shutil
import sys
import uuid
from collections.abc import Sequence
from pathlib import Path

import typer
from rich.console import Console
from setproctitle import setproctitle

from ctxforge.console.common import get_project, resolve_profiles
from ctxforge.core.injection import SimpleInjection
from ctxforge.core.memory import (
    MemoryBinding,
    build_memory_system_prompt,
    build_mempalace_mcp_server,
    load_memory_preload,
    resolve_memory_binding,
    validate_memory_runtime,
)
from ctxforge.core.profile import ProfileManager
from ctxforge.core.project import Project
from ctxforge.core.prompt_builder import PromptBuilder
from ctxforge.core.toolchain import ToolStatus, build_mcp_config, resolve_tools
from ctxforge.exceptions import CForgeError, CliNotFoundError
from ctxforge.runner.claude import ClaudeRunner, ClaudeSessionInfo
from ctxforge.runner.codex import CodexRunner, CodexSessionInfo
from ctxforge.runner.codex_history import list_codex_threads
from ctxforge.runner.registry import get_runner
from ctxforge.spec.schema import ProfileConfig
from ctxforge.storage import write_text_atomic
from ctxforge.storage.claude_settings import inspect_claude_hooks, sync_claude_memory_hooks
from ctxforge.storage.commands_writer import write_commands
from ctxforge.storage.sessions import (
    SESSION_FILE,
    ProfileSessionEntry,
    load_profile_sessions,
    load_session_id,
    record_session,
)

console = Console()
SESSION_LIST_LIMIT = 20


def _ensure_cli_available(cli_name: str, profile_name: str) -> None:
    """Fail early when the configured CLI is unavailable on the current PATH."""
    if shutil.which(cli_name) is not None:
        return

    raise CliNotFoundError(
        f"Profile '{profile_name}' is configured to use '{cli_name}', "
        f"but '{cli_name}' is not available on PATH."
    )


def _print_injection_summary(
    profile_name: str,
    cli_name: str,
    profile_config: ProfileConfig,
    system_prompt: str,
    language: str | None,
    tool_summary: list[tuple[str, str]] | None = None,
    memory_summary: str | None = None,
) -> None:
    """Print a summary of what is being injected."""
    console.print(f"[bold]ctxforge[/bold] profile=[cyan]{profile_name}[/cyan]"
                  f" cli=[cyan]{cli_name}[/cyan]")

    if profile_config.role.prompt:
        prompt_preview = profile_config.role.prompt.strip()
        if len(prompt_preview) > 60:
            prompt_preview = prompt_preview[:60] + "..."
        console.print(f"  [dim]Role:[/dim] {prompt_preview}")

    record_paths = SimpleInjection.work_record_paths(profile_config)
    console.print("  [dim]Work record:[/dim]")
    for p in record_paths:
        console.print(f"    [dim]{p}[/dim]")

    paths = profile_config.key_files.paths
    if paths:
        console.print(f"  [dim]Key files ({len(paths)}):[/dim]")
        for p in paths:
            console.print(f"    [dim]{p}[/dim]")

    if tool_summary:
        parts = []
        for tname, tstatus in tool_summary:
            if tstatus == "ok":
                parts.append(f"[green]{tname} ✓[/green]")
            else:
                parts.append(f"[yellow]{tname} ✗[/yellow] ({tstatus})")
        console.print(f"  [dim]Tools:[/dim] {', '.join(parts)}")

    if memory_summary:
        console.print(f"  [dim]Memory:[/dim] {memory_summary}")

    if language:
        console.print(f"  [dim]Language:[/dim] {language}")

    prompt_chars = len(system_prompt)
    console.print(f"  [dim]System prompt:[/dim] ~{prompt_chars:,} chars")
    console.print()


def _print_memory_debug(
    *,
    cli_name: str,
    resume_id: str | None,
    memory_binding: MemoryBinding | None,
    runtime_ok: bool,
    runtime_message: str,
    memory_prompt: str,
    preload_status: str | None,
    preload_ok: bool,
    mcp_config_path: Path | None,
    profile_root: Path,
) -> None:
    """Print detailed MemPalace diagnostics for troubleshooting."""
    console.print("[bold]Memory Debug[/bold]")
    console.print(f"  [dim]CLI:[/dim] {cli_name}")
    console.print(f"  [dim]Resume:[/dim] {'yes' if resume_id else 'no'}")
    console.print(f"  [dim]Runtime:[/dim] {'ok' if runtime_ok else 'error'}")
    if runtime_message:
        console.print(f"  [dim]Runtime message:[/dim] {runtime_message}")

    if memory_binding is None:
        console.print("  [dim]Binding:[/dim] disabled")
    else:
        console.print(f"  [dim]Namespace:[/dim] {memory_binding.namespace}")
        console.print(f"  [dim]Wing:[/dim] {memory_binding.wing}")
        console.print(f"  [dim]Palace path:[/dim] {memory_binding.palace_path}")
        console.print(
            f"  [dim]Palace exists:[/dim] "
            f"{'yes' if memory_binding.palace_path.exists() else 'no'}"
        )
        console.print(
            f"  [dim]Memory prompt injected:[/dim] "
            f"{'yes' if bool(memory_prompt) else 'no'}"
        )
        console.print(f"  [dim]Preload status:[/dim] {preload_status or 'skipped'}")
        console.print(f"  [dim]Preload content injected:[/dim] {'yes' if preload_ok else 'no'}")

    console.print(
        f"  [dim]MCP config:[/dim] {mcp_config_path if mcp_config_path else 'none'}"
    )
    if cli_name == "claude":
        managed = inspect_claude_hooks(profile_root).managed
        console.print(f"  [dim]Claude memory hooks:[/dim] {'present' if managed else 'missing'}")
    elif cli_name == "codex":
        console.print("  [dim]Codex MCP handoff:[/dim] unsupported by current runner")
        console.print("  [dim]Autosave hooks:[/dim] unsupported outside Claude")

    console.print()


def _ask_session_action(
    *,
    allow_resume: bool = True,
    allow_list: bool,
    allow_list_all: bool = False,
) -> str:
    """Ask how to start the session based on available choices."""
    if not sys.stdin.isatty():
        return "resume" if allow_resume else "new"
    if allow_resume and allow_list_all:
        options = "Continue, start new, list saved sessions, or list all? \\[C/n/l/la]: "
    elif allow_resume and allow_list:
        options = "Continue, start new, or list sessions? \\[C/n/l]: "
    elif allow_resume:
        options = "Continue or start new? \\[C/n]: "
    elif allow_list and allow_list_all:
        options = "Start new, list project sessions, or list all? \\[N/l/la]: "
    elif allow_list_all:
        options = "Start new, or list all? \\[N/la]: "
    elif allow_list:
        options = "Start new, or list sessions? \\[N/l]: "
    else:
        return "new"

    prefix = "[bold]Previous session found.[/bold] " if allow_resume else ""
    while True:
        console.print(prefix + options, end="")
        response = sys.stdin.readline()
        if not response:
            raise typer.Exit(0)
        value = response.strip().lower()
        if allow_resume and value in ("", "c", "continue", "y", "yes"):
            return "resume"
        if allow_list_all and value in ("la", "list-all", "list all"):
            return "list_all"
        if allow_list and value in ("l", "list"):
            return "list"
        if value in ("", "n", "new", "no"):
            return "new"
        console.print("[yellow]Choose one of the displayed options.[/yellow]")


def _select_saved_session(
    sessions: Sequence[ProfileSessionEntry | ClaudeSessionInfo | CodexSessionInfo],
    title: str,
) -> str | None:
    """Keep numbering stable across pages so each choice maps to one exact ID."""
    if not sessions:
        console.print("[yellow]No matching sessions found.[/yellow]")
        return None

    start = 0
    while True:
        page = sessions[start:start + SESSION_LIST_LIMIT]
        end = start + len(page)
        console.print(f"[bold]{title}[/bold] ({start + 1}–{end} of {len(sessions)})")
        for index, session in enumerate(page, start + 1):
            modified = session.modified_at.astimezone().strftime("%Y-%m-%d %H:%M")
            folder = Path(session.cwd).name or session.cwd
            console.print(
                f"  [{index}] {modified}  {session.session_id[:8]}  {folder}  {session.preview}",
                markup=False,
            )

        navigation = []
        if end < len(sessions):
            navigation.append("N for next")
        if start:
            navigation.append("P for previous")
        hint = ", ".join(["Select a session number", *navigation, "Enter to cancel"])
        while True:
            console.print(f"{hint}: ", end="")
            value = sys.stdin.readline().strip().lower()
            if not value:
                return None
            if value in ("n", "next") and end < len(sessions):
                start = end
                break
            if value in ("p", "prev", "previous") and start:
                start -= SESSION_LIST_LIMIT
                break
            if value.isdecimal() and len(value) <= len(str(len(sessions))):
                number = int(value)
                if start < number <= end:
                    return sessions[number - 1].session_id
            console.print("[yellow]Select a number on this page or use the listed keys.[/yellow]")


def _select_codex_session(profile_dir: Path, cwd: Path) -> str | None:
    """Refresh saved threads without adopting sessions from another profile."""
    saved = load_profile_sessions(profile_dir)
    if saved:
        ids = {entry.session_id for entry in saved}
        live = list_codex_threads(cwd=None, ids=ids)
        return _select_saved_session(saved if live is None else live, "Saved Codex sessions")

    live = list_codex_threads(cwd=cwd)
    if live is None:
        live = CodexRunner().list_sessions(cwd=cwd)
    return _select_saved_session(live, "Project Codex sessions")


def _select_codex_global_session(profile_dir: Path, cwd: Path) -> str | None:
    """Explicitly browse local interactive threads across working directories."""
    live = list_codex_threads(cwd=None)
    if live is None:
        live = CodexRunner().list_sessions(cwd=None)
    return _select_saved_session(live, "All Codex sessions")


def _select_claude_session(profile_dir: Path, cwd: Path) -> str | None:
    saved = load_profile_sessions(profile_dir)
    return _select_saved_session(
        saved or ClaudeRunner().list_sessions(cwd=cwd), "Saved Claude sessions"
    )


def _choose_resume_id(profile_dir: Path, cli_name: str, cwd: Path) -> str | None:
    """Only an explicit new-session choice should start a fresh conversation."""
    saved = load_session_id(profile_dir)
    codex = cli_name == "codex"
    action = _ask_session_action(
        allow_resume=bool(saved), allow_list=bool(saved) or codex, allow_list_all=codex,
    )
    if action == "resume":
        return saved
    if action == "new":
        return None
    if action == "list_all":
        selected = _select_codex_global_session(profile_dir, cwd)
    elif codex:
        selected = _select_codex_session(profile_dir, cwd)
    else:
        selected = _select_claude_session(profile_dir, cwd)
    if selected is None:
        raise typer.Exit(0)
    return selected


def launch_session(
    project_root: Path,
    profile_name: str,
    compress: bool = False,
    debug_memory: bool = False,
) -> int:
    """Launch an AI CLI session. Returns exit code."""
    try:
        project = Project.load(project_root)
        return _launch(project, profile_name, compress=compress, debug_memory=debug_memory)
    except CForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return 1


def _launch(project: Project, profile_name: str, *, compress: bool, debug_memory: bool) -> int:
    pm = ProfileManager(project.profiles_dir)
    profile_config = pm.prepare(profile_name, project.config)
    cli_name = profile_config.cli.name or project.config.cli.active
    if not cli_name:
        raise CliNotFoundError(f"No CLI configured. Run ctxforge profile edit {profile_name}.")
    try:
        _ensure_cli_available(cli_name, profile_name)
    except CliNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        console.print(
            "Run [bold]ctxforge profile edit "
            f"{profile_name}[/bold] to switch this profile to an installed CLI."
        )
        return 1

    profile_dir = pm.profile_path(profile_name).parent

    runner = get_runner(cli_name)
    cwd = Path.cwd()
    resume_id = None if compress else _choose_resume_id(profile_dir, cli_name, cwd)
    session_id = None
    if resume_id:
        console.print(f"  [dim]Resuming session {resume_id[:8]}...[/dim]")
    elif cli_name == "claude":
        session_id = str(uuid.uuid4())

    builder = PromptBuilder(project.root)
    language = project.config.defaults.language
    system_prompt = "" if resume_id else builder.build_system(profile_config, language)
    memory_summary: str | None = None
    memory_binding = resolve_memory_binding(project.root, profile_name, project.config)
    runtime_status = validate_memory_runtime(memory_binding)
    if not runtime_status.ok:
        console.print(f"[red]Error:[/red] {runtime_status.message}")
        return 1
    memory_prompt = "" if resume_id else build_memory_system_prompt(memory_binding)
    if memory_prompt:
        system_prompt += "\n\n" + memory_prompt
    preload_status: str | None = None
    preload_ok = False

    if resume_id:
        greeting = ""
    elif compress:
        greeting = builder.build_compress_greeting(profile_config, language)
    else:
        greeting = builder.build_greeting(profile_config, language)

    # ── Resolve tools ──────────────────────────────────────────────────
    tool_summary: list[tuple[str, str]] | None = None
    results = resolve_tools(profile_config, project.config) if cli_name == "claude" else []
    if results:
        tool_summary = []
        available_tools: list[tuple[str, str]] = []  # (name, description)
        for r in results:
            tool_def = project.config.tools[r.name]
            if r.ok:
                tool_summary.append((r.name, "ok"))
                available_tools.append((r.name, tool_def.description))
            elif r.status == ToolStatus.MISSING_COMMAND:
                tool_summary.append((r.name, "missing command"))
            else:
                tool_summary.append((r.name, f"missing {', '.join(r.missing_env)}"))

        # Inject tool descriptions into system prompt
        if available_tools and not resume_id:
            lines = ["[Available MCP Tools]",
                     "The following MCP tools are connected and ready to use:"]
            for tname, tdesc in available_tools:
                desc_part = f" — {tdesc}" if tdesc else ""
                lines.append(f"- {tname}{desc_part}")
            system_prompt += "\n\n" + "\n".join(lines)

    if not resume_id:
        preload = load_memory_preload(memory_binding)
        preload_status = preload.status
        preload_ok = preload.ok
        memory_status_map = {
            "disabled": None,
            "loaded": f"{memory_binding.namespace} loaded" if memory_binding else None,
            "unavailable": "configured, mempalace CLI not found",
            "unsupported": "configured, unsupported provider",
            "error": "configured, preload failed",
            "empty": f"{memory_binding.namespace} empty" if memory_binding else "empty",
        }
        memory_summary = memory_status_map.get(preload.status)
        if preload.ok:
            system_prompt += "\n\n" + preload.content

    # ── Sync slash commands for this profile (claude only) ──────────────
    write_commands(project.root, profile_name, cli_name, profile_config)
    if cli_name == "claude":
        sync_claude_memory_hooks(project.root, memory_binding)

    if not resume_id:
        _print_injection_summary(
            profile_name, cli_name, profile_config, system_prompt, language,
            tool_summary=tool_summary,
            memory_summary=memory_summary,
        )

    # Set terminal title to show the active profile
    setproctitle(profile_name)
    if sys.stdout.isatty():
        sys.stdout.write(f"\033]0;{profile_name}\007")
        sys.stdout.flush()

    def save_session(sid: str) -> None:
        if resume_id and isinstance(runner, CodexRunner):
            # LA can resume a session in a different working directory.
            threads = list_codex_threads(cwd=None, ids={sid})
            if threads is None:
                threads = runner.list_sessions(cwd=None)
            record_session(profile_dir, sid, cwd, threads)
        else:
            record_session(profile_dir, sid, cwd, runner.list_sessions(cwd=cwd))

    # Codex chooses its own ID. Record it as soon as the runner discovers it.
    new_codex = cli_name == "codex" and not resume_id
    if session_id:
        write_text_atomic(profile_dir / SESSION_FILE, session_id)

    mcp_config_path = None
    if cli_name == "claude":
        mcp_config_path = build_mcp_config(
            profile_config, project.config, results=results,
            extra_servers=build_mempalace_mcp_server(memory_binding),
        )
    try:
        if debug_memory:
            _print_memory_debug(
                cli_name=cli_name,
                resume_id=resume_id,
                memory_binding=memory_binding,
                runtime_ok=runtime_status.ok,
                runtime_message=runtime_status.message,
                memory_prompt=memory_prompt,
                preload_status=preload_status,
                preload_ok=preload_ok,
                mcp_config_path=mcp_config_path,
                profile_root=project.root,
            )
        result = runner.run(
            system_prompt, greeting,
            auto_approve=profile_config.cli.auto_approve,
            mcp_config=mcp_config_path,
            session_id=session_id,
            resume_id=resume_id,
            on_session_started=save_session if new_codex else None,
        )
    finally:
        if mcp_config_path is not None:
            mcp_config_path.unlink(missing_ok=True)

    # Refresh previews after the CLI has flushed its session log.
    finished_id = resume_id or session_id or result.session_id
    if finished_id and result.ok:
        save_session(finished_id)
    return 0 if result.ok else result.exit_code


def run_command(
    profile: str | None = typer.Argument(
        None, help="Profile name. Prompts when several profiles exist."
    ),
    debug_memory: bool = typer.Option(
        False,
        "--debug-memory",
        help="Print MemPalace wiring and preload diagnostics before launch.",
    ),
) -> None:
    """Start an interactive AI CLI session with profile context."""
    project = get_project()
    pm = ProfileManager(project.profiles_dir)
    (resolved,) = resolve_profiles(pm, profile, allow_number=True)
    try:
        exit_code = _launch(project, resolved, compress=False, debug_memory=debug_memory)
    except CForgeError as exc:
        console.print(f"[red]Error:[/red] {exc}")
        raise typer.Exit(1) from exc
    if exit_code:
        raise typer.Exit(exit_code)
