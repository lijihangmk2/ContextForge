"""Load and validate ctxforge TOML configuration files."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, TypeVar

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover - Python 3.10 fallback
    import tomli as tomllib

from pydantic import BaseModel, ValidationError

from ctxforge.exceptions import (
    InvalidProfileError,
    InvalidProjectError,
    ProfileNotFoundError,
    ProjectNotFoundError,
)
from ctxforge.spec.schema import ProfileConfig, ProjectConfig


def load_project(path: Path) -> ProjectConfig:
    """Load and validate a project.toml file.

    Args:
        path: Path to project.toml or to the .ctxforge/ directory.

    Raises:
        ProjectNotFoundError: If the file doesn't exist.
        InvalidProjectError: If the file is malformed.
    """
    if path.is_dir():
        path = path / "project.toml"

    if not path.exists():
        raise ProjectNotFoundError(f"project.toml not found at {path}")

    data = _load_toml(path, InvalidProjectError)
    return _validate(data, ProjectConfig, InvalidProjectError, "project.toml")


def load_profile(path: Path) -> ProfileConfig:
    """Load and validate a profile.toml file.

    Args:
        path: Path to profile.toml or to a profile directory.

    Raises:
        ProfileNotFoundError: If the file doesn't exist.
        InvalidProfileError: If the file is malformed.
    """
    if path.is_dir():
        path = path / "profile.toml"

    if not path.exists():
        raise ProfileNotFoundError(f"profile.toml not found at {path}")

    data = _load_toml(path, InvalidProfileError)
    return _validate(data, ProfileConfig, InvalidProfileError, "profile.toml")


def _load_toml(path: Path, error_cls: type[Exception]) -> dict[str, Any]:
    """Read and parse a TOML file."""
    try:
        with path.open("rb") as f:
            data: dict[str, Any] = tomllib.load(f)
            return data
    except (OSError, ValueError) as e:
        raise error_cls(f"Failed to parse {path}: {e}") from e


_T = TypeVar("_T", bound=BaseModel)


def _validate(
    data: dict[str, Any],
    model: type[_T],
    error_cls: type[Exception],
    label: str,
) -> _T:
    """Validate a dict against a Pydantic model."""
    try:
        return model.model_validate(data)
    except ValidationError as e:
        raise error_cls(f"Invalid {label}: {e}") from e
