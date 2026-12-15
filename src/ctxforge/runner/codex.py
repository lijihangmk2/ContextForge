"""Codex CLI runner — launch interactive ``codex`` session."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ctxforge.exceptions import RunnerError
from ctxforge.runner.base import RunResult
from ctxforge.runner.preview import content_text, read_preview


@dataclass(frozen=True)
class CodexSessionInfo:
    """One resumable thread. Modern Codex can store its history without a local path."""

    session_id: str
    cwd: str
    created_at: datetime
    modified_at: datetime
    path: Path | None
    preview: str = ""


class CodexRunner:
    """Launch an interactive Codex CLI session with optional context injection.

    Codex does not support a ``--system-prompt`` flag, so the context is
    combined into the initial ``[PROMPT]`` positional argument.

    On Windows, npm's ``codex.cmd`` shim expands ``%*`` without preserving
    multi-line arguments. Launching the underlying Node entrypoint directly
    keeps the combined prompt intact.
    """

    name: str = "codex"

    def run(
        self, system_prompt: str, initial_prompt: str = "",
        *, auto_approve: bool = False,
        mcp_config: Path | None = None,
        session_id: str | None = None,
        resume_id: str | None = None,
        on_session_started: Callable[[str], None] | None = None,
    ) -> RunResult:
        """Start an interactive ``codex`` session.

        *system_prompt* and *initial_prompt* are merged into a single
        positional argument since Codex only accepts ``[PROMPT]``.
        """
        cmd: list[str] = self._base_command()
        if auto_approve:
            cmd.append("--dangerously-bypass-approvals-and-sandbox")
        started_at = datetime.now(timezone.utc)
        cwd = Path.cwd()

        if resume_id:
            cmd.extend(["resume", resume_id])
        else:
            combined = "\n\n".join(p for p in [system_prompt, initial_prompt] if p)
            if combined:
                cmd.append(combined)

        try:
            proc = subprocess.Popen(cmd)
        except FileNotFoundError as e:
            raise RunnerError("codex CLI not found on PATH") from e
        except Exception as e:
            raise RunnerError(f"Failed to run codex: {e}") from e

        discovered_session_id = None
        initial_session_mtime: float | None = None
        if not resume_id:
            discovered_session_id = self._wait_for_session_id(
                proc,
                cwd=cwd,
                since=started_at,
            )
            if discovered_session_id and on_session_started is not None:
                on_session_started(discovered_session_id)
            if discovered_session_id:
                initial_session_mtime = self._get_session_mtime(
                    discovered_session_id,
                    cwd=cwd,
                    since=started_at,
                )

        return_code = proc.wait()

        if not resume_id and discovered_session_id is None:
            discovered_session_id = self.find_latest_session_id(cwd, since=started_at)
            if discovered_session_id and on_session_started is not None:
                on_session_started(discovered_session_id)
        elif (
            not resume_id
            and discovered_session_id is not None
            and initial_session_mtime is not None
        ):
            self._wait_for_session_file_update(
                discovered_session_id,
                cwd=cwd,
                since=started_at,
                previous_mtime=initial_session_mtime,
            )

        return RunResult(
            exit_code=return_code,
            stdout="",
            stderr="",
            session_id=discovered_session_id,
        )

    def run_oneshot(
        self, prompt: str, *, auto_approve: bool = False,
        mcp_config: Path | None = None,
    ) -> RunResult:
        """Run a single non-interactive ``codex`` command."""
        cmd: list[str] = self._base_command()
        if auto_approve:
            cmd.append("--dangerously-bypass-approvals-and-sandbox")
        cmd.append(prompt)

        try:
            proc = subprocess.run(cmd)
        except FileNotFoundError as e:
            raise RunnerError("codex CLI not found on PATH") from e
        except Exception as e:
            raise RunnerError(f"Failed to run codex: {e}") from e

        return RunResult(exit_code=proc.returncode, stdout="", stderr="")

    @staticmethod
    def _base_command() -> list[str]:
        """Return a Codex command that preserves argv on the current platform."""
        if sys.platform != "win32":
            return ["codex"]

        codex_cmd = shutil.which("codex.cmd") or shutil.which("codex")
        if not codex_cmd:
            return ["codex"]

        basedir = Path(codex_cmd).parent
        script = basedir / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        if not script.exists():
            return ["codex"]

        local_node = basedir / "node.exe"
        if local_node.exists():
            node = str(local_node)
        else:
            node = shutil.which("node.exe") or shutil.which("node") or "node"
        return [node, str(script)]

    def find_latest_session_id(
        self, cwd: Path, *, since: datetime | None = None,
    ) -> str | None:
        """Find the newest Codex session ID for *cwd*, optionally filtered by time."""
        sessions = self.list_sessions(cwd=cwd, since=since, include_preview=False)
        return sessions[0].session_id if sessions else None

    def _get_session_mtime(
        self,
        session_id: str,
        *,
        cwd: Path,
        since: datetime | None = None,
    ) -> float | None:
        """Return the session file mtime for one discovered Codex session."""
        session = self._find_session(session_id, cwd=cwd, since=since)
        if session is None or session.path is None:
            return None
        try:
            return session.path.stat().st_mtime
        except OSError:
            return None

    def _wait_for_session_file_update(
        self,
        session_id: str,
        *,
        cwd: Path,
        since: datetime | None = None,
        previous_mtime: float,
        poll_interval: float = 0.2,
        max_wait: float = 5.0,
    ) -> None:
        """Wait until the session file mtime advances after Codex exits."""
        deadline = time.monotonic() + max_wait
        while time.monotonic() < deadline:
            current_mtime = self._get_session_mtime(session_id, cwd=cwd, since=since)
            if current_mtime is None:
                return
            if current_mtime > previous_mtime:
                return
            time.sleep(poll_interval)

    def _wait_for_session_id(
        self,
        proc: subprocess.Popen[bytes],
        *,
        cwd: Path,
        since: datetime,
        poll_interval: float = 0.2,
        max_wait: float = 15.0,
    ) -> str | None:
        """Poll for a newly created session while the interactive CLI is starting."""
        deadline = time.monotonic() + max_wait
        while proc.poll() is None and time.monotonic() < deadline:
            session_id = self.find_latest_session_id(cwd, since=since)
            if session_id:
                return session_id
            time.sleep(poll_interval)
        return None

    def _find_session(
        self,
        session_id: str,
        *,
        cwd: Path,
        since: datetime | None = None,
    ) -> CodexSessionInfo | None:
        """Find one Codex session entry by ID."""
        for session in self.list_sessions(cwd=cwd, since=since, include_preview=False):
            if session.session_id == session_id:
                return session
        return None

    def list_sessions(
        self, *, cwd: Path | None = None, since: datetime | None = None,
        include_preview: bool = True,
    ) -> list[CodexSessionInfo]:
        """List discovered Codex sessions sorted by most recently modified first."""
        configured = os.environ.get("CODEX_HOME")
        home = Path(configured).expanduser() if configured else Path.home() / ".codex"
        sessions_root = home / "sessions"
        if not sessions_root.exists():
            return []

        cwd_str = str(cwd.resolve()) if cwd is not None else None
        matches: list[CodexSessionInfo] = []
        for path in sessions_root.rglob("*.jsonl"):
            session = self._read_session_meta(path)
            if session is None:
                continue
            session_id, session_cwd, created_at = session
            if cwd_str is not None and session_cwd != cwd_str:
                continue
            if since is not None and created_at < since:
                continue
            try:
                modified_at = datetime.fromtimestamp(
                    path.stat().st_mtime, tz=timezone.utc
                )
            except OSError:
                continue
            matches.append(
                CodexSessionInfo(
                    session_id=session_id,
                    cwd=session_cwd,
                    created_at=created_at,
                    modified_at=modified_at,
                    path=path,
                    preview=self.read_session_preview(path) if include_preview else "",
                )
            )

        matches.sort(key=lambda session: session.modified_at, reverse=True)
        return matches

    @staticmethod
    def _read_session_meta(path: Path) -> tuple[str, str, datetime] | None:
        """Read session ID, cwd, and timestamp from the first JSONL line."""
        try:
            with path.open("rb") as file:
                payload = json.loads(file.readline())
            if not isinstance(payload, dict) or payload.get("type") != "session_meta":
                return None
            meta = payload.get("payload")
            if not isinstance(meta, dict):
                return None
            # The Codex TUI can use the same server origin as the editor.
            if meta.get("source") not in (None, "cli", "vscode"):
                return None
            session_id = meta.get("id")
            cwd = meta.get("cwd")
            timestamp = meta.get("timestamp")
            if not (
                isinstance(session_id, str)
                and isinstance(cwd, str)
                and isinstance(timestamp, str)
            ):
                return None
            created_at = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            return session_id, cwd, created_at.astimezone(timezone.utc)
        except (OSError, ValueError):
            return None

    @staticmethod
    def read_session_preview(path: Path) -> str:
        """Use a recent message when the session has no descriptive title."""
        return read_preview(path, CodexRunner._extract_preview_text)

    @staticmethod
    def _extract_preview_text(payload: dict[str, object]) -> str:
        """Extract the most useful preview text from one session event."""
        event_type = payload.get("type")
        data = payload.get("payload")
        if not isinstance(data, dict):
            return ""

        if event_type == "event_msg":
            if data.get("type") == "task_complete":
                message = data.get("last_agent_message")
                if isinstance(message, str):
                    return message
            message = data.get("message")
            if isinstance(message, str):
                return message

        if event_type == "response_item" and data.get("type") == "message":
            return content_text(data.get("content"))
        return ""
