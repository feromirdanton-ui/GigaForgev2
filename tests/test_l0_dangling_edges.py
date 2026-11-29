from __future__ import annotations

from pathlib import Path

from gigaforge.l0.config import L0Config
from gigaforge.l0.parser import Edge, ParsedFile, Symbol
from gigaforge.l0.store import L0Store


def _symbol(symbol_id: str, name: str, path: str) -> Symbol:
    return Symbol(
        symbol_id=symbol_id,
        name=name,
        qualified_name=name,
        kind="function",
        language="python",
        path=path,
        start_line=1,
        end_line=1,
        start_byte=0,
        end_byte=1,
    )


def _file(
    path: str,
    *,
    symbols: list[Symbol],
    edges: list[Edge] | None = None,
) -> ParsedFile:
    return ParsedFile(
        path=path,
        language="python",
        source_hash="test-hash",
        bytes=1,
        lines=1,
        symbols=symbols,
        edges=edges or [],
    )


def test_resolves_dangling_edges_in_bounded_batches(tmp_path: Path) -> None:
    store = L0Store(
        config=L0Config(db_path=str(tmp_path / "l0.db"), repo_root=str(tmp_path))
    )
    try:
        store.upsert_file(
            _file(
                "caller.py",
                symbols=[_symbol("caller", "caller", "caller.py")],
                edges=[
                    Edge("caller", "helper", "calls", line=4, weight=0.75),
                    Edge("caller", "not_defined", "calls", line=5, weight=0.5),
                ],
            )
        )
        store.upsert_file(
            _file(
                "caller_two.py",
                symbols=[_symbol("caller-two", "caller_two", "caller_two.py")],
                edges=[Edge("caller-two", "helper", "calls", line=8, weight=1.25)],
            )
        )
        store.upsert_file(_file("one.py", symbols=[_symbol("helper-one", "helper", "one.py")]))
        store.upsert_file(_file("two.py", symbols=[_symbol("helper-two", "helper", "two.py")]))

        assert store.resolve_dangling_edges(batch_size=1) == 2

        resolved = store.conn.execute(
            "SELECT src, dst, line, weight FROM l0_edges WHERE kind = 'calls' "
            "AND src IN ('caller', 'caller-two') "
            "AND dst IN ('helper-one', 'helper-two') ORDER BY src, line, dst"
        ).fetchall()
        assert [(row["src"], row["dst"]) for row in resolved] == [
            ("caller", "helper-one"),
            ("caller", "helper-two"),
            ("caller-two", "helper-one"),
            ("caller-two", "helper-two"),
        ]
        assert [(row["line"], row["weight"]) for row in resolved] == [
            (4, 0.75),
            (4, 0.75),
            (8, 1.25),
            (8, 1.25),
        ]
        unresolved = store.conn.execute(
            "SELECT dst FROM l0_edges WHERE src = 'caller' AND kind = 'calls' "
            "AND dst = 'not_defined'"
        ).fetchall()
        assert [row["dst"] for row in unresolved] == ["not_defined"]

        # A second pass leaves the graph unchanged and does not duplicate edges.
        assert store.resolve_dangling_edges(batch_size=1) == 0
        assert store.conn.execute(
            "SELECT COUNT(*) FROM l0_edges WHERE kind = 'calls'"
        ).fetchone()[0] == 5
    finally:
        store.close()


def test_dangling_edge_batch_size_must_be_positive(tmp_path: Path) -> None:
    store = L0Store(
        config=L0Config(db_path=str(tmp_path / "l0.db"), repo_root=str(tmp_path))
    )
    try:
        try:
            store.resolve_dangling_edges(batch_size=0)
        except ValueError as exc:
            assert "positive" in str(exc)
        else:
            raise AssertionError("expected invalid batch size to fail")
    finally:
        store.close()
