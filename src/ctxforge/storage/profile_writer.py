"""Write profile.toml to disk."""

from pathlib import Path

from ctxforge.spec.schema import ProfileConfig
from ctxforge.storage.toml_writer import write_config


def write_profile(path: Path, config: ProfileConfig) -> None:
    write_config(path, config)
