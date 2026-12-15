"""Per-profile session index and legacy .session pointer."""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ValidationError, field_validator

from ctxforge.storage import write_text_atomic

SESSION_FILE = ".session"
SESSION_INDEX_FILE = "sessions.json"


class ProfileSessionEntry(BaseModel):
    session_id: str
    cwd: str
    modified_at: datetime
    preview: str = ""

    @field_validator("modified_at")
    @classmethod
    def ensure_timezone(cls, value: datetime) -> datetime:
        # Older indexes can mix local timestamps with timezone-aware values.
        return value.astimezone(timezone.utc)


def load_profile_sessions(profile_dir: Path) -> list[ProfileSessionEntry]:
    try:
        raw = json.loads((profile_dir / SESSION_INDEX_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(raw, list):
        return []

    sessions = []
    for item in raw:
        try:
            sessions.append(ProfileSessionEntry.model_validate(item))
        except ValidationError:
            continue
    return sorted(sessions, key=lambda entry: entry.modified_at, reverse=True)


def load_session_id(profile_dir: Path) -> str | None:
    """Prefer a valid pointer, falling back to the profile's own latest session."""
    sessions = load_profile_sessions(profile_dir)
    try:
        saved = (profile_dir / SESSION_FILE).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError):
        saved = ""
    if sessions and not any(entry.session_id == saved for entry in sessions):
        return sessions[0].session_id
    return saved or None


def record_session(
    profile_dir: Path,
    session_id: str,
    cwd: Path,
    candidates: Iterable[object],
) -> None:
    """Refresh one session without adopting unrelated sessions from the runner."""
    sessions = load_profile_sessions(profile_dir)
    entry = None
    for candidate in candidates:
        if getattr(candidate, "session_id", None) == session_id:
            entry = ProfileSessionEntry.model_validate(candidate, from_attributes=True)
            break
    if entry is None:
        # A temporarily unavailable CLI index must not erase a cross-project session's cwd.
        previous = next((item for item in sessions if item.session_id == session_id), None)
        entry = ProfileSessionEntry(
            session_id=session_id,
            cwd=previous.cwd if previous else str(cwd.resolve()),
            preview=previous.preview if previous else "",
            modified_at=datetime.now(timezone.utc),
        )
    entries = [entry] + [item for item in sessions if item.session_id != session_id]
    payload = [item.model_dump(mode="json") for item in entries]
    write_text_atomic(
        profile_dir / SESSION_INDEX_FILE, json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    )
    write_text_atomic(profile_dir / SESSION_FILE, session_id)
