"""Upgrade versioned project and profile configuration."""

from __future__ import annotations

import sys
from pathlib import Path

from rich.console import Console

from ctxforge.interaction import confirm, select_cli
from ctxforge.spec.schema import (
    CURRENT_PROFILE_VERSION,
    CURRENT_PROJECT_VERSION,
    DEFAULT_WORK_RECORD,
    ProfileConfig,
    ProjectConfig,
    ToolsSection,
)
from ctxforge.storage.profile_writer import write_profile
from ctxforge.storage.project_writer import write_project

console = Console()


def needs_migration(config: ProfileConfig) -> bool:
    return config.schema_version < CURRENT_PROFILE_VERSION


def migrate_profile(
    config: ProfileConfig,
    project_config: ProjectConfig,
    profile_path: Path,
) -> ProfileConfig:
    """Apply changes that need more than the model defaults and save once."""
    if not needs_migration(config):
        return config

    interactive = sys.stdin.isatty()
    if config.schema_version < 2:
        config.cli.name = config.cli.name or project_config.cli.active
        if interactive:
            config.cli.name = select_cli(project_config.cli.detected, config.cli.name)
            config.cli.auto_approve = confirm(
                "Auto-approve CLI operations (skip permission prompts)?",
                default=config.cli.auto_approve,
            )

    # v3 work records, v4 tools and v7 memory are populated by the loader.
    if config.schema_version < 5 and config.tools.enabled is not None:
        enabled = set(config.tools.enabled)
        disabled = [name for name in project_config.tools if name not in enabled]
        config.tools = ToolsSection(disabled=disabled)

    if config.schema_version < 6:
        config.work_record.files.setdefault("usermemo.md", DEFAULT_WORK_RECORD["usermemo.md"])

    config.schema_version = CURRENT_PROFILE_VERSION
    write_profile(profile_path, config)
    if interactive:
        console.print(f"[green]Saved {config.profile.name} (v{config.schema_version})[/green]")
    return config


def needs_project_migration(config: ProjectConfig) -> bool:
    return config.schema_version < CURRENT_PROJECT_VERSION


def migrate_project(config: ProjectConfig, project_path: Path) -> ProjectConfig:
    """Record the v2 schema without dropping tools already present in v1 files."""
    if needs_project_migration(config):
        config.schema_version = CURRENT_PROJECT_VERSION
        write_project(project_path, config)
    return config
