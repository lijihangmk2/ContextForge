"""Context injection strategies."""

from __future__ import annotations

from pathlib import Path

from ctxforge.spec.schema import ProfileConfig


class SimpleInjection:
    """Build prompts with the role and paths of existing context files."""

    def __init__(self, project_root: Path) -> None:
        self._root = project_root

    def build(self, profile: ProfileConfig, user_prompt: str) -> str:
        """Append the user message after the ordered context sections."""
        return self._assemble(profile, user_prompt.strip())

    def build_system(
        self, profile: ProfileConfig, language: str | None = None
    ) -> str:
        """Append the output language after the ordered context sections."""
        return self._assemble(profile, self._language_section(language))

    def _assemble(self, profile: ProfileConfig, tail: str) -> str:
        parts = [
            self._role_section(profile),
            self._work_record_section(profile),
            self._files_section(profile),
        ]
        if profile.injection.order == "files_first":
            parts.reverse()
        parts.append(tail)
        return "\n\n".join(part for part in parts if part)

    def _role_section(self, profile: ProfileConfig) -> str:
        prompt = profile.role.prompt.strip()
        if not prompt:
            return ""
        return f"[Role: {profile.profile.name}]\n{prompt}"

    def _work_record_section(self, profile: ProfileConfig) -> str:
        if not profile.work_record.files:
            return ""
        profile_dir = (
            Path(".ctxforge") / "profiles" / profile.profile.name
        )
        entries: list[str] = []
        memo_entries: list[str] = []
        for filename, desc in profile.work_record.files.items():
            rel = profile_dir / filename
            full = self._root / rel
            if full.is_file():
                if "memo" in filename:
                    memo_entries.append(f"- {rel}  ({desc})")
                else:
                    entries.append(f"- {rel}  ({desc})")
        if not entries and not memo_entries:
            return ""
        parts: list[str] = [
            "[Work Record]\n"
            "IMPORTANT: Read these files first. They contain the AI's working "
            "memory for this profile and take priority over key files:",
        ]
        parts.extend(entries)
        if memo_entries:
            parts.append(
                "\nThe following are user memos — persistent notes and "
                "instructions from the user. Read and follow them, but do NOT "
                "modify unless the user explicitly asks:"
            )
            parts.extend(memo_entries)
        return "\n".join(parts)

    def _files_section(self, profile: ProfileConfig) -> str:
        if not profile.key_files.paths:
            return ""
        lines: list[str] = []
        for rel_path in profile.key_files.paths:
            full = self._root / rel_path
            if full.is_file():
                lines.append(f"- {rel_path}")
        if not lines:
            return ""
        header = (
            "[Key Files]\n"
            "Read the following files to understand the project context:"
        )
        return header + "\n" + "\n".join(lines)

    @staticmethod
    def _language_section(language: str | None) -> str:
        if not language:
            return ""
        return f"[Language]\nPlease respond in {language}."

    @staticmethod
    def build_greeting(profile: ProfileConfig, language: str | None = None) -> str:
        """Build an initial user prompt that asks the AI to confirm loaded context.

        Returns empty string when greeting is disabled.
        """
        if not profile.injection.greeting:
            return ""
        role_name = profile.profile.name
        lang_hint = f" Respond in {language}." if language else ""
        parts = [
            f"You are now operating as profile \"{role_name}\".",
        ]
        if profile.key_files.paths:
            file_list = ", ".join(profile.key_files.paths)
            parts.append(f"Configured key files: {file_list}.")
        parts.append(
            "Briefly confirm (2-3 lines) that you have received this context "
            f"and are ready.{lang_hint}"
        )
        return " ".join(parts)

    @staticmethod
    def work_record_paths(profile: ProfileConfig) -> list[str]:
        """Return relative paths for the profile's work record files."""
        profile_dir = Path(".ctxforge") / "profiles" / profile.profile.name
        return [str(profile_dir / f) for f in profile.work_record.files]

    @staticmethod
    def build_compress_greeting(
        profile: ProfileConfig, language: str | None = None
    ) -> str:
        """Build a greeting that asks the AI to compress large key files."""
        role_name = profile.profile.name
        lang_hint = f" Respond in {language}." if language else ""
        file_list = ", ".join(profile.key_files.paths)
        return (
            f'You are now operating as profile "{role_name}". '
            f"Configured key files: {file_list}.\n\n"
            "Before we begin, please analyze the key files and compress any that are too large. "
            "For each file, decide whether to compress, merge with related files, or keep as-is. "
            "Compression guidelines:\n"
            "- Remove redundant explanations, verbose examples, and filler text\n"
            "- Preserve all technical details, API signatures, and architectural decisions\n"
            "- Keep headings and structure for readability\n"
            "- Show before/after size comparison\n"
            "- Ask for confirmation before writing changes\n\n"
            f"After compression, briefly confirm you are ready.{lang_hint}"
        )

