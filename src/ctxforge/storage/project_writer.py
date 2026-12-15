"""Write project.toml to disk."""

from pathlib import Path

from ctxforge.spec.schema import ProjectConfig
from ctxforge.storage.toml_writer import write_config


def write_project(path: Path, config: ProjectConfig) -> None:
    write_config(path, config)
