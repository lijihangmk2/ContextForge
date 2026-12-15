"""Read the latest usable message from a CLI session log."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path


def _reverse_lines(path: Path) -> Iterator[bytes]:
    """Read from the end so a short preview need not load the entire conversation."""
    with path.open("rb") as stream:
        position = stream.seek(0, os.SEEK_END)
        remainder = b""
        while position:
            size = min(position, 65536)
            position -= size
            stream.seek(position)
            lines = (stream.read(size) + remainder).split(b"\n")
            remainder = lines[0]
            yield from reversed(lines[1:])
        if remainder:
            yield remainder


def read_preview(path: Path, extract: Callable[[dict[str, object]], str]) -> str:
    try:
        for line in _reverse_lines(path):
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                preview = " ".join(extract(event).split())
                if preview:
                    return preview[-60:]
    except OSError:
        return ""
    return ""


def content_text(content: object) -> str:
    """Combine the text blocks in a message."""
    if not isinstance(content, list):
        return ""
    return " ".join(
        item["text"] for item in content
        if isinstance(item, dict) and isinstance(item.get("text"), str)
    )
