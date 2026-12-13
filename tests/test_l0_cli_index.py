"""The real CLI Python grammar, not needed by the dependency-minimal mock suite."""

import hashlib
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from gigaforge.cli import app
from gigaforge.l0 import index as l0


def test_cli_index_preserves_unicode_offsets_bodies_and_imports(tmp_path, monkeypatch):
    src = tmp_path.resolve() / "сметка.py"
    source = (
        "# Фактура № 00001: 40,00 €\n"
        "import decimal\n"
        "class Фактура:\n"
        "    @staticmethod\n"
        "    def сума(\n"
        "        текст: str,\n"
        "    ) -> decimal.Decimal:\n"
        "        return decimal.Decimal(текст)\n\n"
        "def валута() -> str:\n"
        "    return 'евро'\n"
    )
    src.write_bytes(source.replace("\n", "\r\n").encode())
    db = tmp_path / "local.db"
    monkeypatch.setattr(l0, "get_settings", lambda: SimpleNamespace(db_path=db))
    result = CliRunner().invoke(app, ["index", str(tmp_path), "--full"])
    assert result.exit_code == 0 and "indexed 1 file(s)" in result.output, result.output
    with closing(l0.L0Index(db_path=db)) as index:
        names = index.read_structure(str(src))
        assert [s.qname for s in names] == ["Фактура", "Фактура.сума", "валута"]
        assert all(s.body is None for s in names)
        method = index.get_symbol("Фактура.сума")
        assert method.signature == "def сума( текст: str, ) -> decimal.Decimal"
        assert (method.start_line, method.end_line) == (4, 8)
        body = "return decimal.Decimal(текст)".encode()
        assert method.body_hash == hashlib.sha256(body).hexdigest()
        assert index.get_callers("Decimal") == ["Фактура.сума"]
        assert index.dependencies_of("Фактура.сума") == ["decimal"]
        assert index.conn.execute("SELECT value FROM string_literals").fetchone()[0] == "евро"
        assert index.conn.execute("SELECT sha FROM files").fetchone()[0] == hashlib.sha256(
            source.encode()
        ).hexdigest()


def test_source_is_not_reencoded_for_each_symbol(tmp_path, monkeypatch):
    src = tmp_path / "wide.py"
    src.write_text("".join(f"def f_{i}(): return '€'\n" for i in range(128)), encoding="utf-8")
    conversions = []
    original = Path.read_text

    class Tracked(str):
        def encode(self, *args, **kwargs):
            conversions.append(len(self))
            return super().encode(*args, **kwargs)

    def track(path, *args, **kwargs):
        text = original(path, *args, **kwargs)
        return Tracked(text) if path == src else text

    monkeypatch.setattr(Path, "read_text", track)
    with closing(l0.L0Index(db_path=tmp_path / "local.db")) as index:
        index.index_file(src)
        assert len(index.read_structure(str(src))) == 128
        assert len(conversions) <= 1


def test_late_insert_failure_does_not_leak_into_next_file_commit(tmp_path):
    first, second = tmp_path / "a.py", tmp_path / "b.py"
    first.write_bytes(b"def old(): return round(1)\n")
    second.write_bytes(b"def stable(): return int(1)\n")
    with closing(l0.L0Index(db_path=tmp_path / "local.db")) as index:
        assert index.index_repo(tmp_path) == 2
        index.conn.execute(
            "CREATE TRIGGER deny BEFORE INSERT ON calls WHEN NEW.caller_symbol = 'broken' "
            "BEGIN SELECT RAISE(ABORT, 'blocked call'); END"
        )
        first.write_bytes(b"import math\ndef broken(): return math.ceil(1.2), 'test'\n")
        second.write_bytes(b"def latest(): return int(2)\n")
        assert index.index_repo(tmp_path) == 1
        assert not index.conn.in_transaction
        assert index.get_symbol("broken") is None
        assert index.get_callers("round") == ["old"]
        assert index.get_symbol("latest") is not None
        assert not index.get_imports(str(first))
        assert not index.conn.execute("SELECT * FROM string_literals").fetchall()

        index.conn.execute("DROP TRIGGER deny")
        index.index_file(first)
        assert index.get_symbol("old") is None
        assert index.get_callers("ceil") == ["broken"]
        assert index.get_imports(str(first))[0].module == "math"
        assert index.conn.execute("SELECT value FROM string_literals").fetchone()[0] == "test"
