"""Project directory scanner — static analysis entry point."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from ctxforge.analysis.lang_detector import detect_languages

# Default patterns to exclude from scanning
DEFAULT_EXCLUDES = frozenset(
    {
        "node_modules",
        ".venv",
        "venv",
        "__pycache__",
        ".git",
        ".hg",
        ".svn",
        "dist",
        "build",
        ".eggs",
        ".tox",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".ctxforge",
    }
)


@dataclass
class ScanReport:
    """Result of static project analysis."""

    project_name: str = ""
    dir_tree: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)


def scan_project(root: Path, excludes: frozenset[str] | None = None) -> ScanReport:
    """Collect source paths and the first three directory levels in one pass."""
    if excludes is None:
        excludes = DEFAULT_EXCLUDES

    files: list[Path] = []
    directories: list[Path] = []
    for current, subdirs, filenames in os.walk(root):
        # Prune before descent so even large dependency trees cost one lookup.
        subdirs[:] = [name for name in subdirs if name not in excludes]
        directory = Path(current)
        relative = directory.relative_to(root)
        if len(relative.parts) < 3:
            directories.extend(relative / name for name in subdirs)
        files.extend(directory / name for name in filenames if name not in excludes)

    return ScanReport(
        project_name=root.name,
        dir_tree=[str(path) for path in sorted(directories)],
        languages=detect_languages(files),
        config_files=_find_config_files(root),
    )


def _find_config_files(root: Path) -> list[str]:
    """Find known configuration files in the project root."""
    known_configs = [
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "package.json",
        "tsconfig.json",
        "go.mod",
        "Cargo.toml",
        "Makefile",
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        ".env.example",
        "alembic.ini",
        "tox.ini",
    ]
    return [name for name in known_configs if (root / name).exists()]


