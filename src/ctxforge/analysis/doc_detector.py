"""Find candidate documentation files."""

from __future__ import annotations

from pathlib import Path

# Case-insensitive prefixes for documentation files at project root.
_DOC_FILE_PREFIXES = (
    "README",
    "CHANGELOG",
    "CONTRIBUTING",
    "LICENSE",
    "ARCHITECTURE",
    "SECURITY",
    "CODE_OF_CONDUCT",
)

# Directory names whose *.md contents are scanned individually.
_DOC_DIRS: list[str] = [
    "docs",
    "doc",
    "design",
    "wiki",
    "adr",
]

# Maximum number of candidates returned.
_MAX_RESULTS: int = 30


def detect_doc_candidates(root: Path) -> list[str]:
    """Prefer known root documents, other Markdown files, then documentation folders."""
    known: list[str] = []
    other: list[str] = []
    nested: list[str] = []
    for entry in sorted(root.iterdir()):
        if entry.is_file():
            if entry.name.upper().startswith(_DOC_FILE_PREFIXES):
                known.append(entry.name)
            elif entry.suffix.lower() == ".md":
                other.append(entry.name)
        elif entry.name.lower() in _DOC_DIRS and entry.is_dir():
            nested.extend(
                str(path.relative_to(root))
                for path in sorted(entry.rglob("*"))
                if path.suffix.lower() == ".md" and path.is_file()
            )

    candidates = sorted(known, key=len) + sorted(other, key=len) + sorted(nested, key=len)
    return candidates[:_MAX_RESULTS]
