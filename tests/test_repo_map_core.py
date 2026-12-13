"""Regression coverage for the repository map used to seed task context."""

from dataclasses import replace
import random

import pytest

from gigaforge.l0.config import L0Config
from gigaforge.l0.parser import Edge, ParsedFile, Symbol
from gigaforge.l0.repo_map import RepoMapBuilder, pagerank
from gigaforge.l0.store import L0Store


def previous_pagerank(nodes, edges, damping, iters, tol):
    """Reference arithmetic and summation order from the original kernel."""
    n = len(nodes)
    if n < 2:
        return dict.fromkeys(nodes, 1.0)
    index = {node: i for i, node in enumerate(nodes)}
    weights = [0.0] * n
    incoming = [[] for _ in nodes]
    for src, dst, weight in edges:
        i, j = index.get(src), index.get(dst)
        if i is None or j is None or i == j:
            continue
        w = max(float(weight), 0.0)
        if w == 0.0:
            continue
        weights[i] += w
        incoming[j].append((i, w))
    rank = [1.0 / n] * n
    for _ in range(iters):
        dangling = sum(rank[i] for i in range(n) if weights[i] == 0.0)
        new = [(1.0 - damping) / n + damping * dangling / n] * n
        for j in range(n):
            acc = 0.0
            for i, w in incoming[j]:
                if weights[i] > 0.0:
                    acc += rank[i] * (w / weights[i])
            new[j] += damping * acc
        delta = sum(abs(new[i] - rank[i]) for i in range(n))
        rank = new
        if delta < tol:
            break
    total = sum(rank) or 1.0
    return {nodes[i]: rank[i] / total for i in range(n)}


@pytest.mark.parametrize("size", [0, 1, 2, 19, 113])
def test_pagerank_keeps_weighted_dangling_and_duplicate_edge_semantics(size):
    rng = random.Random(719)
    nodes = [str(i) for i in range(size)]
    edges = [(str(rng.randrange(max(1, size // 2))), str(rng.randrange(size + 2)),
              rng.choice([-1.0, 0.0, 0.125, 1.0, 3.75]))
             for _ in range(size * 6)]
    for damping, iters, tol in [(0.85, 30, 1e-9), (0.25, 100, 1e-4), (0.99, 1, 0.0), (0.5, 0, 0.0)]:
        expected = previous_pagerank(nodes, edges, damping, iters, tol)
        assert pagerank(nodes, edges, damping=damping, iters=iters, tol=tol) == expected
        if nodes:
            assert sum(expected.values()) == pytest.approx(1.0)


def parsed(path, name, edges=()):
    symbol = Symbol(symbol_id=name, name=name, qualified_name=name, kind="function",
                    language="python", path=path, start_line=1, end_line=3,
                    start_byte=0, end_byte=4, docstring="x" * 250)
    return ParsedFile(path=path, language="python", source_hash=name, bytes=4,
                      lines=3, symbols=[symbol], edges=list(edges))


@pytest.fixture
def config(tmp_path):
    return L0Config(db_path=str(tmp_path / "l0.db"), repo_root=str(tmp_path))


def test_cached_outline_refreshes_after_cross_connection_add_rename_and_delete(config):
    with L0Store(config=config) as reader, L0Store(config=config) as writer:
        build = RepoMapBuilder(reader).build
        assert build().ranked == []
        writer.upsert_file(parsed("app.py", "original"))
        assert [s.name for s in build().ranked] == ["original"]
        writer.upsert_file(parsed("app.py", "renamed"))
        outline = build(rev="same-git-head")
        assert "renamed" in outline.text and "original" not in outline.text
        assert build(rev="same-git-head") == outline
        assert outline.ranked[0].docstring == "x" * 250
        writer.remove_file("app.py")
        assert build(rev="same-git-head").ranked == []


def test_cache_separates_focus_boundaries_and_active_ranking_config(config):
    with L0Store(config=config) as store:
        store.upsert_file(parsed("a.py", "a"))
        store.upsert_file(parsed("b.py", "b", [Edge("b", "a", "calls", 1, 1.0)]))
        builder = RepoMapBuilder(store)
        joined = builder.build(focus=["b,a"])
        split = builder.build(focus=["b", "a"])
        assert joined != split
        other = RepoMapBuilder(store, config=replace(config, chars_per_token=1.0, pagerank_iters=0))
        assert other.build(focus=["b", "a"]) == other.build(focus=["b", "a"], use_cache=False)
        assert other.build(focus=["b", "a"]).tokens != split.tokens


def test_graph_rewire_refreshes_cached_scores(config):
    with L0Store(config=config) as store:
        store.upsert_file(parsed("a.py", "caller", [Edge("caller", "helper", "calls", 1, 1.0)]))
        row = parsed("b.py", "symbol-id")
        row.symbols[0].name = "helper"
        store.upsert_file(row)
        builder = RepoMapBuilder(store)
        before = builder.build()
        assert store.resolve_dangling_edges(batch_size=1) == 1
        after = builder.build()
        assert before.ranked != after.ranked
        assert after == builder.build(use_cache=False)


def test_damaged_cache_rebuilds_instead_of_losing_context(config):
    with L0Store(config=config) as store:
        store.upsert_file(parsed("a.py", "a"))
        builder = RepoMapBuilder(store)
        expected = builder.build()
        store.conn.execute("UPDATE l0_repo_map_cache SET payload = '{'")
        assert builder.build() == expected


def test_stale_builder_cannot_repopulate_cache_after_concurrent_index_change(config, monkeypatch):
    with L0Store(config=config) as reader, L0Store(config=config) as writer:
        writer.upsert_file(parsed("app.py", "old_name"))
        builder = RepoMapBuilder(reader)
        original = builder.rank

        def rank_then_change(**kwargs):
            rows = original(**kwargs)
            writer.upsert_file(parsed("app.py", "new_name"))
            return rows

        monkeypatch.setattr(builder, "rank", rank_then_change)
        assert [s.name for s in builder.build().ranked] == ["old_name"]
        assert reader.conn.execute("SELECT COUNT(*) FROM l0_repo_map_cache").fetchone()[0] == 0
        assert [s.name for s in RepoMapBuilder(reader).build().ranked] == ["new_name"]


def test_index_paths_refreshes_outline_after_editing_html_without_a_new_commit(config):
    from gigaforge.l0.indexer import Indexer

    source = config.root / "index.html"
    source.write_text('<main id="first"><h1>Първа версия</h1></main>', encoding="utf-8")
    with L0Store(config=config) as store:
        indexer = Indexer(store)
        builder = RepoMapBuilder(store)
        assert indexer.index_paths([source.name]).files_indexed == 1
        assert {s.name for s in builder.build().ranked} == {"first", "Първа версия"}
        source.write_text('<main id="second"><h1>Втора версия</h1></main>', encoding="utf-8")
        assert indexer.index_paths([source.name]).files_indexed == 1
        assert {s.name for s in builder.build().ranked} == {"second", "Втора версия"}
        source.unlink()
        assert indexer.index_paths([source.name]).files_removed == 1
        assert builder.build().ranked == []
