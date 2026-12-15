"""Tests for CodexRunner."""

import json
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from ctxforge.exceptions import RunnerError
from ctxforge.runner.codex import CodexRunner


class TestCodexRunner:
    @pytest.fixture(autouse=True)
    def isolated_sessions(self, tmp_path: Path, monkeypatch):
        monkeypatch.setattr(Path, "home", lambda: tmp_path)
        monkeypatch.delenv("CODEX_HOME", raising=False)

    def test_run_success(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc) as mock_run:
            result = runner.run("system context")
            mock_run.assert_called_once_with(
                [*base_cmd, "system context"],
            )
        assert result.ok
        assert result.stdout == ""
        assert result.stderr == ""

    def test_run_with_initial_prompt(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc) as mock_run:
            result = runner.run("system context", "hello")
            mock_run.assert_called_once_with(
                [*base_cmd, "system context\n\nhello"],
            )
        assert result.ok

    def test_run_auto_approve(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc) as mock_run:
            result = runner.run("system context", auto_approve=True)
            mock_run.assert_called_once_with(
                [*base_cmd, "--dangerously-bypass-approvals-and-sandbox", "system context"],
            )
        assert result.ok

    def test_run_empty_system_prompt(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc) as mock_run:
            result = runner.run("")
            mock_run.assert_called_once_with(base_cmd)
        assert result.ok

    def test_run_resume_session(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_proc = MagicMock()
        mock_proc.wait.return_value = 0

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc) as mock_run:
            result = runner.run("system context", "hello", resume_id="abc-123")
            mock_run.assert_called_once_with(
                [*base_cmd, "resume", "abc-123"],
            )
        assert result.ok

    def test_run_discovers_session_id(self):
        runner = CodexRunner()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with (
            patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc),
            patch.object(runner, "find_latest_session_id", return_value="sid-123") as mock_find,
        ):
            result = runner.run("system context")
        mock_find.assert_called_once()
        assert result.session_id == "sid-123"

    def test_run_resume_does_not_discover_session_id(self):
        runner = CodexRunner()
        mock_proc = MagicMock()
        mock_proc.wait.return_value = 0

        with (
            patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc),
            patch.object(runner, "find_latest_session_id") as mock_find,
        ):
            result = runner.run("system context", resume_id="abc-123")
        mock_find.assert_not_called()
        assert result.session_id is None

    def test_run_calls_on_session_started_when_session_is_discovered(self):
        runner = CodexRunner()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0
        callback = MagicMock()

        with (
            patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc),
            patch.object(runner, "find_latest_session_id", return_value="sid-123"),
        ):
            result = runner.run("system context", on_session_started=callback)

        callback.assert_called_once_with("sid-123")
        assert result.session_id == "sid-123"

    def test_run_waits_for_session_file_mtime_after_process_exit(self):
        runner = CodexRunner()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 0]
        mock_proc.wait.return_value = 0

        with (
            patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc),
            patch.object(runner, "find_latest_session_id", return_value="sid-123"),
            patch.object(
                runner,
                "_get_session_mtime",
                side_effect=[100.0, 100.0, 101.0],
            ) as mock_get_mtime,
            patch("ctxforge.runner.codex.time.sleep"),
        ):
            result = runner.run("system context")

        assert result.session_id == "sid-123"
        assert mock_get_mtime.call_count == 3

    def test_discovery_ignores_background_threads_and_uses_real_id(self, tmp_path: Path):
        root = tmp_path / ".codex" / "sessions"
        root.mkdir(parents=True)
        for index, source in enumerate(["vscode", "exec", {"subAgent": {}}]):
            meta = {
                "id": f"thread-{index}",
                "session_id": "tree-id",
                "source": source,
                "cwd": str(tmp_path),
                "timestamp": "2026-01-02T00:00:00Z",
            }
            (root / f"{index}.jsonl").write_text(json.dumps({
                "type": "session_meta", "payload": meta,
            }))
        assert CodexRunner().find_latest_session_id(tmp_path) == "thread-0"

    def test_list_sessions_sorted_by_modified_time(self, tmp_path: Path):
        runner = CodexRunner()
        repo_cwd = tmp_path / "repo"
        repo_cwd.mkdir()
        sessions_root = tmp_path / ".codex" / "sessions" / "2026" / "04" / "01"
        sessions_root.mkdir(parents=True)

        older = sessions_root / "older.jsonl"
        older.write_text(
            json.dumps(
                {
                    "type": "session_meta",
                    "payload": {
                        "id": "older-session",
                        "cwd": str(repo_cwd.resolve()),
                        "timestamp": "2026-04-01T00:00:00Z",
                    },
                }
            ),
            encoding="utf-8",
        )
        newer = sessions_root / "newer.jsonl"
        newer.write_text(
            json.dumps(
                {
                    "type": "session_meta",
                    "payload": {
                        "id": "newer-session",
                        "cwd": str(repo_cwd.resolve()),
                        "timestamp": "2026-03-20T00:00:00Z",
                    },
                }
            ),
            encoding="utf-8",
        )

        older_time = datetime(2026, 4, 1, 1, 0, tzinfo=timezone.utc).timestamp()
        newer_time = datetime(2026, 4, 1, 2, 0, tzinfo=timezone.utc).timestamp()
        older.touch()
        newer.touch()
        older.chmod(0o644)
        newer.chmod(0o644)
        import os
        os.utime(older, (older_time, older_time))
        os.utime(newer, (newer_time, newer_time))

        with patch("ctxforge.runner.codex.Path.home", return_value=tmp_path):
            sessions = runner.list_sessions(cwd=repo_cwd)

        assert [session.session_id for session in sessions] == [
            "newer-session",
            "older-session",
        ]

    def test_list_sessions_extracts_preview_from_last_message(self, tmp_path: Path):
        runner = CodexRunner()
        repo_cwd = tmp_path / "repo"
        repo_cwd.mkdir()
        sessions_root = tmp_path / ".codex" / "sessions" / "2026" / "04" / "01"
        sessions_root.mkdir(parents=True)

        session_file = sessions_root / "preview.jsonl"
        session_file.write_text(
            "\n".join(
                [
                    json.dumps(
                        {
                            "type": "session_meta",
                            "payload": {
                                "id": "preview-session",
                                "cwd": str(repo_cwd.resolve()),
                                "timestamp": "2026-04-01T00:00:00Z",
                            },
                        }
                    ),
                    json.dumps(
                        {
                            "type": "event_msg",
                            "payload": {
                                "type": "task_complete",
                                "last_agent_message": (
                                    "这是最后一条消息，用于展示给用户确认恢复哪个 session。"
                                ),
                            },
                        }
                    ),
                ]
            ),
            encoding="utf-8",
        )

        with patch("ctxforge.runner.codex.Path.home", return_value=tmp_path):
            sessions = runner.list_sessions(cwd=repo_cwd)

        assert len(sessions) == 1
        assert "恢复哪个 session" in sessions[0].preview

    def test_session_preview_skips_bad_events_and_spans_blocks(self, tmp_path: Path):
        sessions = tmp_path / ".codex" / "sessions"
        sessions.mkdir(parents=True)
        meta = {
            "type": "session_meta",
            "payload": {"id": "real", "cwd": "/repo", "timestamp": "2026-04-01T00:00:00Z"},
        }
        event = {"type": "event_msg", "payload": {"message": "x" * 70000 + " done"}}
        (sessions / "good.jsonl").write_text(
            json.dumps(meta) + "\n" + json.dumps(event) + "\n[]\n{"
        )
        (sessions / "broken.jsonl").write_text("[]")
        found = CodexRunner().list_sessions()
        assert len(found) == 1
        assert found[0].preview == "x" * 55 + " done"

    def test_run_failure(self):
        runner = CodexRunner()
        mock_proc = MagicMock()
        mock_proc.poll.side_effect = [None, 1]
        mock_proc.wait.return_value = 1

        with patch("ctxforge.runner.codex.subprocess.Popen", return_value=mock_proc):
            result = runner.run("system context")
        assert not result.ok
        assert result.exit_code == 1

    def test_run_not_found(self):
        runner = CodexRunner()
        with patch("ctxforge.runner.codex.subprocess.Popen", side_effect=FileNotFoundError):
            with pytest.raises(RunnerError, match="not found"):
                runner.run("test")

    def test_run_oneshot_success(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_result = MagicMock()
        mock_result.returncode = 0

        with patch("ctxforge.runner.codex.subprocess.run", return_value=mock_result) as mock_run:
            result = runner.run_oneshot("compress key files")
            mock_run.assert_called_once_with(
                [*base_cmd, "compress key files"],
            )
        assert result.ok

    def test_run_oneshot_auto_approve(self):
        runner = CodexRunner()
        base_cmd = runner._base_command()
        mock_result = MagicMock()
        mock_result.returncode = 0

        with patch("ctxforge.runner.codex.subprocess.run", return_value=mock_result) as mock_run:
            result = runner.run_oneshot("compress key files", auto_approve=True)
            mock_run.assert_called_once_with(
                [*base_cmd, "--dangerously-bypass-approvals-and-sandbox", "compress key files"],
            )
        assert result.ok

    def test_run_oneshot_not_found(self):
        runner = CodexRunner()
        with patch("ctxforge.runner.codex.subprocess.run", side_effect=FileNotFoundError):
            with pytest.raises(RunnerError, match="not found"):
                runner.run_oneshot("test")

    def test_name(self):
        assert CodexRunner.name == "codex"

    def test_windows_base_command_bypasses_npm_cmd_shim(self, tmp_path: Path):
        npm_dir = tmp_path / "npm"
        script = npm_dir / "node_modules" / "@openai" / "codex" / "bin" / "codex.js"
        script.parent.mkdir(parents=True)
        script.write_text("#!/usr/bin/env node\n", encoding="utf-8")
        node = npm_dir / "node.exe"
        node.write_text("", encoding="utf-8")
        codex_cmd = npm_dir / "codex.cmd"
        codex_cmd.write_text("@echo off\n", encoding="utf-8")

        with (
            patch("ctxforge.runner.codex.sys.platform", "win32"),
            patch("ctxforge.runner.codex.shutil.which", return_value=str(codex_cmd)),
        ):
            assert CodexRunner._base_command() == [str(node), str(script)]
