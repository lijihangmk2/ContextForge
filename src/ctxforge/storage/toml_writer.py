"""Shared TOML serialization for project and profile configuration."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import tomli_w

from ctxforge.spec.schema import ProfileConfig, ProjectConfig
from ctxforge.storage import write_text_atomic


def write_config(path: Path, config: ProfileConfig | ProjectConfig) -> None:
    data = _clean_empty(config.model_dump(exclude_none=True))
    if isinstance(config, ProfileConfig):
        # Keep the editable paths field and explicitly disabled work records.
        data["key_files"] = {"paths": config.key_files.paths}
        if not config.work_record.files:
            data["work_record"] = {"files": {}}

        if config.tools.enabled == []:
            data.setdefault("tools", {})["enabled"] = []
    write_text_atomic(path, tomli_w.dumps(data))


def _clean_empty(value: Any) -> Any:
    """Omit empty sections and lists while retaining false and zero values."""
    if not isinstance(value, dict):
        return value
    cleaned = {}
    for key, item in value.items():
        item = _clean_empty(item)
        if item != {} and item != []:
            cleaned[key] = item
    return cleaned
