"""The recent-chat view is content-validated, scoped to one window and bounded."""
from __future__ import annotations

import json
import os
from pathlib import Path
from unittest.mock import Mock

from gigaforge.desktop import chat_history as history


def _user(text: str) -> str:
    return json.dumps({"kind": "command", "text": text, "data": {"role": "user"}}, ensure_ascii=False)


def _write(directory: Path, name: str, data: str = "", *, updated: int = 1700000000) -> Path:
    path = directory / f"{name}.jsonl"
    path.write_text(data, encoding="utf-8")
    os.utime(path, (updated, updated))
    return path


def test_rank_before_reading_and_backfill_unreadable_entries(tmp_path, monkeypatch):
    paths = [_write(tmp_path, f"s{i}", _user(str(i)), updated=1700000000 + i) for i in range(120)]
    paths[118].write_bytes(b"\xff")
    os.utime(paths[118], (1700000118,) * 2)
    _write(tmp_path, "invalid id", _user("ignore"), updated=1700000900)
    (tmp_path / "folder.jsonl").mkdir()
    if os.name == "posix":
        (tmp_path / "alias.jsonl").symlink_to(paths[119])
    original = history._read_transcript
    read = Mock(wraps=original)
    parse = Mock(wraps=history._summarize)
    monkeypatch.setattr(history, "_read_transcript", read)
    monkeypatch.setattr(history, "_summarize", parse)

    index = history.RecentChatHistory()
    rows = index.rows(tmp_path, "s119")
    assert [row["id"] for row in rows] == ["s119", *(f"s{i}" for i in range(117, 18, -1))]
    assert rows[0]["active"] and not any(row["active"] for row in rows[1:])
    assert [call.args[0] for call in read.call_args_list] == paths[119:18:-1]
    assert len(index._summaries) == 100
    parse.reset_mock()

    # Revoking access to a previously cached file must not display its cached
    # metadata. Fall through to the next eligible older session instead.
    def revoked(path, listed):
        if path == paths[119]:
            raise PermissionError("test")
        return original(path, listed)

    monkeypatch.setattr(history, "_read_transcript", revoked)
    rows = index.rows(tmp_path, "s119")
    assert [row["id"] for row in rows] == [f"s{i}" for i in range(117, 17, -1)]
    assert not any(row["active"] for row in rows)
    assert parse.call_count == 2  # invalid UTF-8 retried, plus the single backfill
    assert paths[119] not in index._summaries


def test_stable_ties_and_exact_title_and_count_semantics(tmp_path, monkeypatch):
    title = "  Счёт\t00001 \n" + "ъ" * 100
    transcript = "\r\n".join([
        "", "{", "null", "[]", "123", "{}", '{"kind":"command","data":[1]}',
        _user("  "), _user(title), _user("not the first"),
    ])
    ordered = [_write(tmp_path, "z", transcript), _write(tmp_path, "a"), _write(tmp_path, "middle")]
    monkeypatch.setattr(Path, "glob", lambda self, pattern: iter(ordered))
    rows = history.RecentChatHistory().rows(tmp_path, "a")
    assert [row["id"] for row in rows] == ["z", "a", "middle"]
    assert rows[0]["count"] == 5
    assert rows[0]["title"] == " ".join(title.split())[:96] + "…"
    assert rows[1]["title"] == "Новый чат" and rows[1]["count"] == 0
    assert rows[1]["active"]


def test_metadata_cache_does_not_hide_sidecars_date_changes_or_same_stat_edits(tmp_path, monkeypatch):
    path = _write(tmp_path, "one", _user("Alpha") + '\n{"kind":"say","text":"not retained"}')
    title = path.with_suffix(".title")
    parse = Mock(wraps=history._summarize)
    monkeypatch.setattr(history, "_summarize", parse)
    index = history.RecentChatHistory()
    before = path.stat()
    initial, = index.rows(tmp_path, "")
    assert initial["title"] == "Alpha" and initial["count"] == 2
    assert "not retained" not in repr(index._summaries)
    title.write_text("   Renamed\tchat  ", encoding="utf-8")
    monkeypatch.setattr(history, "_chat_history_date_group", lambda updated: "yesterday")
    renamed, = index.rows(tmp_path, "one")
    assert renamed == {**initial, "active": True, "title": "Renamed chat", "dateGroup": "yesterday"}
    title.unlink()
    assert index.rows(tmp_path, "")[0]["title"] == "Alpha"
    assert parse.call_count == 1

    path.write_bytes(path.read_bytes().replace(b"Alpha", b"Bravo"))
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    assert path.stat().st_size == before.st_size
    assert index.rows(tmp_path, "")[0]["title"] == "Bravo"
    with path.open("ab") as stream:
        stream.write(b"\n{}")
    assert index.rows(tmp_path, "")[0]["count"] == 3
    path.write_bytes(b"")
    assert index.rows(tmp_path, "")[0]["count"] == 0
    assert parse.call_count == 4
    path.unlink()
    assert index.rows(tmp_path, "") == [] and not index._summaries


def test_no_cross_project_or_cross_window_metadata(tmp_path, monkeypatch):
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    _write(first, "one", _user("Alpha"))
    _write(second, "one", _user("Alpha"))
    (first / "one.title").write_text("First only", encoding="utf-8")
    parse = Mock(wraps=history._summarize)
    monkeypatch.setattr(history, "_summarize", parse)
    index = history.RecentChatHistory()
    assert index.rows(first, "")[0]["title"] == "First only"
    assert index.rows(second, "")[0]["title"] == "Alpha"
    assert index.rows(first, "")[0]["title"] == "First only"
    assert history.RecentChatHistory().rows(first, "")[0]["title"] == "First only"
    assert parse.call_count == 4


def test_snapshot_rejects_replaced_files_before_reading(tmp_path, monkeypatch):
    target = _write(tmp_path, "chat", _user("before"))
    replacement = tmp_path / "replacement.txt"
    replacement.write_text(_user("after"), encoding="utf-8")
    read = history._read_transcript

    def replace_before_open(path, listed):
        os.replace(replacement, target)
        return read(path, listed)

    monkeypatch.setattr(history, "_read_transcript", replace_before_open)
    assert history.RecentChatHistory().rows(tmp_path, "") == []
    monkeypatch.setattr(history, "_read_transcript", read)
    assert history.RecentChatHistory().rows(tmp_path, "")[0]["title"] == "after"
