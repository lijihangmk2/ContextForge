"""Exercise the app-server protocol offline, without touching real Codex history."""

import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from ctxforge.runner.codex_history import list_codex_threads


def server(*responses):
    process = MagicMock()
    process.stdin.drain = AsyncMock()
    replies = [{"id": 0, "result": {}}, *responses]
    lines = [json.dumps(reply).encode() + b"\n" for reply in replies]
    process.stdout.readline = AsyncMock(side_effect=[*lines, b""])
    process.wait = AsyncMock(return_value=0)
    return process


def thread(thread_id, **overrides):
    return {
        "id": thread_id,
        "sessionId": "shared-tree",
        "source": "vscode",
        "cwd": "/project",
        "createdAt": 1700000000,
        "updatedAt": 1700000050,
        "preview": "first message",
        **overrides,
    }


def test_history_uses_thread_id_and_reads_all_pages(tmp_path: Path):
    log = tmp_path / "session.jsonl"
    log.write_text(json.dumps({"type": "event_msg", "payload": {"message": "last reply"}}))
    first = thread("first", name="Renamed thread")
    second = thread("second", preview="[Work Record]\nRead these files", path=str(log))
    process = server(
        {"method": "notification"},
        {"id": 1, "result": {"data": [first, thread("foreign")], "nextCursor": "page2"}},
        {"id": 2, "result": {"data": [first, second], "nextCursor": None}},
    )
    with (
        patch("ctxforge.runner.codex.CodexRunner._base_command", return_value=["node", "codex.js"]),
        patch("asyncio.create_subprocess_exec", return_value=process) as spawn,
    ):
        items = list_codex_threads(cwd=None, ids={"second", "first"})
    assert spawn.call_args.args == ("node", "codex.js", "app-server")
    assert [(s.session_id, s.preview) for s in items] == [
        ("first", "Renamed thread"), ("second", "last reply"),
    ]
    assert items[0].path is None
    requests = [json.loads(c.args[0]) for c in process.stdin.write.call_args_list]
    assert [r["method"] for r in requests] == [
        "initialize", "initialized", "thread/list", "thread/list"
    ]
    params = requests[2]["params"]
    assert "cwd" not in params
    assert params["includedThreadIds"] == ["first", "second"]
    assert params["sourceKinds"] == ["cli", "vscode"]
    assert params["archived"] is False
    assert requests[3]["params"] == {**params, "cursor": "page2"}
    process.stdin.close.assert_called_once()
    process.wait.assert_awaited_once()


def test_project_history_ignores_non_interactive_and_broken_entries(tmp_path: Path):
    entries = [
        thread("temporary", ephemeral=True),
        thread("background", source="exec"),
        thread("agent", source={"subAgent": {}}),
        {"id": "corrupt"},
        thread("interactive", source="cli", cwd=str(tmp_path)),
    ]
    process = server({"id": 1, "result": {"data": entries}})
    with patch("asyncio.create_subprocess_exec", return_value=process):
        items = list_codex_threads(cwd=tmp_path)
    assert [s.session_id for s in items] == ["interactive"]
    params = json.loads(process.stdin.write.call_args.args[0])["params"]
    assert params["cwd"] == str(tmp_path.resolve())
    assert "includedThreadIds" not in params


@pytest.mark.parametrize(("responses", "expected"), [
    ([{"id": 1, "result": {"data": []}}], []),
    ([{"id": 1, "error": {"message": "unknown method"}}], None),
    ([], None),
    ([{"id": i, "result": {"data": [], "nextCursor": "same"}} for i in (1, 2)], None),
])
def test_only_an_unavailable_history_triggers_fallback(responses, expected):
    with patch("asyncio.create_subprocess_exec", return_value=server(*responses)):
        assert list_codex_threads(cwd=None) == expected
