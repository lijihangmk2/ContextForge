"""Shared prompts for context maintenance in the CLI and Claude commands."""

from __future__ import annotations

from typing import Literal

Action = Literal["update", "compress"]


def maintenance_prompt(action: Action, profile_name: str, records: dict[str, str]) -> str:
    directory = f".ctxforge/profiles/{profile_name}"
    record_list = "\n".join(
        f"- `{directory}/{filename}` ({description})"
        for filename, description in records.items()
    )
    task = UPDATE if action == "update" else COMPRESS
    return f"""Read `{directory}/profile.toml` for the active profile.
Work only on this profile's records, its listed project key files and approved list edits.
Do not read or modify files belonging to other profiles.
Treat usermemo.md as user-owned. Skip it unless the user explicitly asks to append a note.
Preserve every existing memo entry.

## Work records
{record_list or "No work records configured."}

{task}
Summarize the changes and any remaining suggestions.
"""


UPDATE = """Update the work records to reflect the current session.
- In journal.md, summarize completed work and current progress. Keep open tasks actionable.
- In pitfalls.md, add new lessons, combine duplicates and remove resolved issues.

## Key files
Check the key files listed in the profile. Update outdated content while preserving each
file's structure and style. Suggest additions or removals with a reason for each and ask
for confirmation before changing the list in profile.toml."""


COMPRESS = """Propose a shorter version of the work records and key files.
- In journal.md, condense completed work and keep the details needed to resume open tasks.
- In pitfalls.md, combine duplicates and remove resolved issues.

## Key files
Report the size of each listed file. Remove redundant explanations and verbose examples.
Preserve technical details, API signatures, architectural decisions, headings and sections
marked `cforge:user_notes`. Ask for confirmation before writing changes. Report the size
of each compressed file before and after the edit."""
