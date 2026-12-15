"""Generate profile-specific context commands for Claude Code."""

from __future__ import annotations

from pathlib import Path

from ctxforge.core.maintenance import maintenance_prompt
from ctxforge.spec.schema import DEFAULT_WORK_RECORD, ProfileConfig

COMMAND_FILES = {
    "profile": "ctx-profile.md",
    "files": "ctx-files.md",
    "update": "ctx-update.md",
    "compress": "ctx-compress.md",
}


def write_commands(
    project_root: Path, profile_name: str, cli_name: str,
    profile_config: ProfileConfig | None = None,
) -> None:
    if cli_name != "claude":
        return

    directory = project_root / ".claude" / "commands"
    directory.mkdir(parents=True, exist_ok=True)
    profile_path = f".ctxforge/profiles/{profile_name}/profile.toml"
    records = profile_config.work_record.files if profile_config else DEFAULT_WORK_RECORD
    commands = {
        "profile": CTX_PROFILE.format(profile_path=profile_path),
        "files": CTX_FILES.format(profile_path=profile_path),
        "update": maintenance_prompt("update", profile_name, records) + "\n$ARGUMENTS\n",
        "compress": maintenance_prompt("compress", profile_name, records) + "\n$ARGUMENTS\n",
    }
    for name, content in commands.items():
        (directory / COMMAND_FILES[name]).write_text(content, encoding="utf-8")


CTX_PROFILE = """\
Read the ctxforge profile at `{profile_path}` and display:
- Profile name and description
- Role prompt (if set)
- Work record files
- Key files list
- Injection settings (strategy, order, greeting)
"""

CTX_FILES = """\
List all key files configured in `{profile_path}` under `[key_files]`.
For each file, show whether it exists and its approximate size (lines and characters).
"""
