"""Shared filesystem operations."""

from pathlib import Path
from tempfile import NamedTemporaryFile


def write_text_atomic(path: Path, content: str) -> None:
    """Publish a complete file in the target directory, including on Windows."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=path.parent, delete=False)
    temp_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(content.encode("utf-8"))
        if path.exists():
            temp_path.chmod(path.stat().st_mode)
        temp_path.replace(path)
    finally:
        temp_path.unlink(missing_ok=True)
