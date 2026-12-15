"""Manage ctxforge-owned Claude Code settings snippets."""

from __future__ import annotations

import json
import shlex
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from ctxforge.core.memory import MemoryBinding
from ctxforge.storage import write_text_atomic


@dataclass(frozen=True)
class ClaudeHookStatus:
    settings_path: Path
    managed: bool


def inspect_claude_hooks(project_root: Path) -> ClaudeHookStatus:
    path = project_root / ".claude" / "settings.local.json"
    data = _load_settings(path)
    hooks = data.get("hooks") if data else None
    managed = isinstance(hooks, dict) and _without_managed_hooks(hooks) != hooks
    return ClaudeHookStatus(path, managed)


def sync_claude_memory_hooks(project_root: Path, binding: MemoryBinding | None) -> None:
    """Edit only managed hooks and avoid rewriting unrelated user settings."""
    path = project_root / ".claude" / "settings.local.json"
    data = _load_settings(path)
    if data is None:
        return
    original = data.get("hooks", {})
    if not isinstance(original, dict):
        return

    hooks = _without_managed_hooks(original)
    if binding is not None:
        events = {"Stop": "stop"}
        if binding.save_on_precompact:
            events["PreCompact"] = "precompact"
        for key, event in events.items():
            entries = hooks.setdefault(key, [])
            if not isinstance(entries, list):
                return
            entries.append(_build_hook(event, binding))

    if hooks == original:
        return
    if hooks:
        data["hooks"] = hooks
    else:
        data.pop("hooks", None)
    write_text_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def _build_hook(event: str, binding: MemoryBinding) -> dict[str, object]:
    command = {"type": "command", "command": _hook_command(event, binding), "timeout": 30}
    entry: dict[str, object] = {"hooks": [command]}
    if event == "stop":
        entry["matcher"] = "*"
    return entry


def _hook_command(event: str, binding: MemoryBinding) -> str:
    runner = _ctxforge_hook_runner()
    parts = [
        *runner,
        "hook",
        "memory",
        "--event",
        event,
        "--harness",
        "claude-code",
        "--interval",
        str(binding.checkpoint_interval),
        "--palace-path",
        str(binding.palace_path),
        "--namespace",
        binding.namespace,
        "--wing",
        binding.wing,
    ]
    return " ".join(shlex.quote(part) for part in parts)


def _ctxforge_hook_runner() -> list[str]:
    ctxforge_cmd = shutil.which("ctxforge")
    if ctxforge_cmd:
        return [ctxforge_cmd]
    return [sys.executable, "-m", "ctxforge"]


def _load_settings(settings_path: Path) -> dict[str, object] | None:
    if not settings_path.exists():
        return {}
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return raw if isinstance(raw, dict) else None


def _without_managed_hooks(hooks: dict[str, object]) -> dict[str, object]:
    """Filter generated commands, preserving unrelated entries verbatim."""
    result = hooks.copy()
    for key in ("Stop", "PreCompact"):
        entries = hooks.get(key)
        if not isinstance(entries, list):
            continue
        kept: list[object] = []
        for entry in entries:
            if not isinstance(entry, dict) or not isinstance(entry.get("hooks"), list):
                kept.append(entry)
                continue
            commands = entry["hooks"]
            filtered = [command for command in commands if not _is_managed_hook(command)]
            if len(filtered) == len(commands):
                kept.append(entry)
                continue
            if filtered:
                kept.append({**entry, "hooks": filtered})
        if kept or not entries:
            result[key] = kept
        else:
            result.pop(key)
    return result


def _is_managed_hook(hook: object) -> bool:
    if not isinstance(hook, dict):
        return False
    command = hook.get("command")
    if not isinstance(command, str):
        return False
    try:
        parts = shlex.split(command)
    except ValueError:
        return False
    if len(parts) < 3:
        return False
    if parts[1:3] == ["-m", "ctxforge"]:
        return parts[3:5] == ["hook", "memory"]
    return Path(parts[0]).stem == "ctxforge" and parts[1:3] == ["hook", "memory"]
