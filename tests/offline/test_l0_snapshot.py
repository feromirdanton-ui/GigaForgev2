"""SQLite publication guarantees, using grammar doubles for the minimal offline gate."""

import hashlib
import os
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from gigaforge.l0 import index as l0


@pytest.fixture
def index(tmp_path):
    idx = l0.L0Index(db_path=tmp_path / "symbols.db")
    try:
        yield idx
    finally:
        idx.close()


@pytest.fixture
def previous(index, tmp_path):
    path = tmp_path / "invoice.py"
    path.write_bytes("текст = 'сметка'\r\n".encode())
    with index.conn as db:
        db.execute("INSERT INTO files VALUES (?, 'old', 0, 1)", (str(path),))
        db.execute("INSERT INTO calls VALUES (1, ?, 'old', 'total')", (str(path),))
        db.execute("INSERT INTO string_literals VALUES (1, ?, 'EUR', 1)", (str(path),))
        db.execute("INSERT INTO imports VALUES (1, ?, 'decimal', 'decimal')", (str(path),))
        db.execute(
            "INSERT INTO symbols VALUES (1, ?, 'old', 'function', 'old', 'def old()', 1, 1, 'x')",
            (str(path),),
        )
    return path


def _rows(db):
    return {
        name: [tuple(r) for r in db.execute(f"SELECT * FROM {name}")]
        for name in ("files", "symbols", "imports", "string_literals", "calls")
    }


def _empty(_):
    return SimpleNamespace(has_error=False, children=())


def test_prior_snapshot_remains_visible_until_commit(index, previous, monkeypatch):
    before = _rows(index.conn)
    seen = []

    def interrupted(_):
        reader = sqlite3.connect(index.db_path)
        try:
            seen.append(_rows(reader))
        finally:
            reader.close()
        raise RuntimeError("interrupted parser")

    monkeypatch.setattr(l0, "_parse", interrupted)
    with pytest.raises(RuntimeError, match="interrupted parser"):
        index.index_file(previous)
    assert seen == [before]
    assert _rows(index.conn) == before
    assert not index.conn.in_transaction


def test_failed_insert_rolls_back_all_tables(index, previous, monkeypatch):
    before = _rows(index.conn)
    monkeypatch.setattr(l0, "_parse", _empty)
    index.conn.execute(
        "CREATE TRIGGER stop BEFORE INSERT ON files BEGIN SELECT RAISE(ABORT, 'stop'); END"
    )
    with pytest.raises(sqlite3.IntegrityError, match="stop"):
        index.index_file(previous)
    assert not index.conn.in_transaction
    assert _rows(index.conn) == before


def test_normal_syntax_error_publishes_only_seen_file(index, previous, monkeypatch):
    monkeypatch.setattr(l0, "_parse", lambda _: SimpleNamespace(has_error=True))
    index.index_file(previous)
    rows = _rows(index.conn)
    sha = hashlib.sha256("текст = 'сметка'\n".encode()).hexdigest()
    assert rows.pop("files") == [(str(previous), sha, previous.stat().st_mtime, 2)]
    assert not any(rows.values())


def test_one_snapshot_per_changed_file_even_if_mtime_and_size_match(index, tmp_path, monkeypatch):
    monkeypatch.setattr(l0, "_parse", _empty)
    monkeypatch.setattr(l0, "_git_head", lambda *a, **kw: None)
    src = tmp_path / "amount.py"
    src.write_bytes(b"total = 10\n")
    assert index.incremental_update(tmp_path) == 1
    stat = src.stat()
    src.write_bytes(b"total = 40\n")
    os.utime(src, ns=(stat.st_atime_ns, stat.st_mtime_ns))

    reads = []
    original = Path.read_text

    def track(path, *args, **kwargs):
        if path == src:
            reads.append(path)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", track)
    assert index.incremental_update(tmp_path) == 1
    assert reads == [src]
    assert _rows(index.conn)["files"][0][1] == hashlib.sha256(src.read_bytes()).hexdigest()
    assert index.incremental_update(tmp_path) == 0
    src.unlink()
    assert index.incremental_update(tmp_path) == 0
    assert not any(_rows(index.conn).values())
    assert not index.conn.in_transaction


def test_mid_parse_edit_preserves_old_snapshot(index, previous, monkeypatch):
    before = _rows(index.conn)

    def edited(source):
        previous.write_bytes(b"total = 42\n")
        return _empty(source)

    monkeypatch.setattr(l0, "_parse", edited)
    with pytest.raises(OSError, match="changed"):
        index.index_file(previous)
    assert _rows(index.conn) == before


@pytest.mark.parametrize("table,column", [("calls", "caller_path"), ("string_literals", "path")])
def test_refresh_uses_path_indexes_instead_of_scanning_unrelated_rows(index, table, column):
    plan = index.conn.execute(
        f"EXPLAIN QUERY PLAN DELETE FROM {table} WHERE {column} = ?", ("target.py",)
    ).fetchall()
    assert any("SEARCH" in row["detail"] and "INDEX" in row["detail"] for row in plan)


def test_failed_git_diff_does_not_advance_last_commit(index, previous, monkeypatch):
    index._set_meta("last_index_commit", "before")
    monkeypatch.setattr(l0, "_git_head", lambda *a, **kw: "after")
    monkeypatch.setattr(l0, "_git_diff_names", lambda *a, **kw: [previous.name])

    def interrupted(_):
        raise RuntimeError("interrupted parser")

    monkeypatch.setattr(l0, "_parse", interrupted)
    with pytest.raises(RuntimeError, match="interrupted parser"):
        index.incremental_update(previous.parent)
    assert index._get_meta("last_index_commit") == "before"

    monkeypatch.setattr(l0, "_parse", _empty)
    assert index.incremental_update(previous.parent) == 1
    assert index._get_meta("last_index_commit") == "after"
