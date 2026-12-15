"""Read interactive threads through the Codex app-server stdio protocol."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ctxforge import __version__
from ctxforge.runner.codex import CodexRunner, CodexSessionInfo


def _parse_thread(thread: dict[str, Any]) -> CodexSessionInfo:
    # sessionId can be shared by a whole tree. Only id identifies the selected thread.
    thread_id = thread["id"]
    cwd = thread["cwd"]
    if not isinstance(thread_id, str) or not thread_id or not isinstance(cwd, str):
        raise ValueError("Invalid Codex thread identity")
    path = Path(thread["path"]) if thread.get("path") else None
    preview = str(thread.get("name") or thread.get("preview") or "").strip()
    # ctxforge's initial prompt is often identical across many conversations.
    if path and not thread.get("name") and preview.startswith(
        ("[Work Record]", "[Role:", "[Key Files]", "[Language]")
    ):
        preview = CodexRunner.read_session_preview(path) or preview
    return CodexSessionInfo(
        session_id=thread_id,
        cwd=cwd,
        created_at=datetime.fromtimestamp(thread["createdAt"], timezone.utc),
        modified_at=datetime.fromtimestamp(thread["updatedAt"], timezone.utc),
        path=path,
        preview=" ".join(preview.split())[:100],
    )


async def _request(
    process: asyncio.subprocess.Process, request_id: int, method: str, params: dict[str, Any],
) -> dict[str, Any]:
    assert process.stdin is not None and process.stdout is not None
    request = {"id": request_id, "method": method, "params": params}
    process.stdin.write(json.dumps(request).encode() + b"\n")
    await process.stdin.drain()
    while line := await process.stdout.readline():
        message = json.loads(line)
        if not isinstance(message, dict) or message.get("id") != request_id:
            continue
        result = message.get("result")
        if not isinstance(result, dict):
            raise ValueError(f"Codex rejected {method}")
        return result
    raise EOFError("Codex app-server closed its output")


async def _list_threads(
    process: asyncio.subprocess.Process, cwd: Path | None, ids: set[str] | None,
) -> list[CodexSessionInfo]:
    await _request(process, 0, "initialize", {
        "clientInfo": {"name": "ctxforge", "version": __version__},
    })
    assert process.stdin is not None
    process.stdin.write(b'{"method":"initialized","params":{}}\n')
    params: dict[str, Any] = {
        "limit": 100,
        "sortKey": "updated_at",
        "sourceKinds": ["cli", "vscode"],
        "modelProviders": [],
        "archived": False,
    }
    if cwd is not None:
        params["cwd"] = str(cwd.resolve())
    if ids and len(ids) <= 100:
        params["includedThreadIds"] = sorted(ids)

    threads: dict[str, CodexSessionInfo] = {}
    seen_cursors: set[str] = set()
    while True:
        result = await _request(process, len(seen_cursors) + 1, "thread/list", params)
        if not isinstance(result.get("data"), list):
            raise ValueError("Invalid Codex thread list")
        for item in result["data"]:
            if not isinstance(item, dict) or item.get("ephemeral"):
                continue
            if item.get("source") not in (None, "cli", "vscode"):
                continue
            # Older servers may ignore includedThreadIds. Enforce ownership locally.
            if ids is not None and item.get("id") not in ids:
                continue
            try:
                thread = _parse_thread(item)
            except (KeyError, TypeError, ValueError, OSError, OverflowError):
                continue
            threads.setdefault(thread.session_id, thread)
        cursor = result.get("nextCursor")
        if not cursor or (ids and threads.keys() >= ids):
            return list(threads.values())
        if not isinstance(cursor, str) or cursor in seen_cursors:
            raise ValueError("Invalid Codex pagination cursor")
        seen_cursors.add(cursor)
        params["cursor"] = cursor


async def _read_history(cwd: Path | None, ids: set[str] | None) -> list[CodexSessionInfo]:
    process = await asyncio.create_subprocess_exec(
        *CodexRunner._base_command(), "app-server",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        limit=16 * 1024 * 1024,
    )
    try:
        return await asyncio.wait_for(_list_threads(process, cwd, ids), timeout=8)
    finally:
        if process.stdin:
            process.stdin.close()
        try:
            await asyncio.wait_for(process.wait(), timeout=1)
        except asyncio.TimeoutError:
            if process.returncode is None:
                process.kill()
            await process.wait()


def list_codex_threads(
    *, cwd: Path | None, ids: set[str] | None = None,
) -> list[CodexSessionInfo] | None:
    """Return None for unavailable/older servers. An empty response is authoritative."""
    if ids is not None and not ids:
        return []
    try:
        return asyncio.run(_read_history(cwd, ids))
    except (OSError, ValueError, EOFError, asyncio.TimeoutError):
        return None
