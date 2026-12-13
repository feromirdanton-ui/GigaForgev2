"""Dependency-free tests of the real cache module (no mocked runtime)."""
import asyncio
import importlib.util
import sys
from pathlib import Path

import pytest

# The package __init__ imports optional-in-this-environment parser dependencies.
# Load the actual standalone module for offline execution, not a fake package.
_path = Path(__file__).resolve().parents[2] / 'gigaforge/agents/observation_cache.py'
_spec = importlib.util.spec_from_file_location('gf_offline_cache', _path)
_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _module
_spec.loader.exec_module(_module)
Cache = _module.ObservationCache


def test_scope_ignores_unrelated_mutations(tmp_path):
    p = tmp_path / 'a.py'
    p.write_text('old')
    cache = Cache(root=tmp_path, max_files=1)
    cache.put('read_file', 'a.py', 'old')
    (tmp_path / 'unrelated').write_text('new')
    assert cache.get('read_file', 'a.py') == 'old'
    p.write_text('new')
    assert cache.get('read_file', 'a.py') is None


def test_capped_tree_fails_closed(tmp_path):
    (tmp_path / 'a').write_text('a')
    (tmp_path / 'z').write_text('z')
    cache = Cache(root=tmp_path, max_files=1)
    cache.put('grep', 'z', 'z')
    assert cache.get('grep', 'z') is None
    assert cache.bypasses == 1


def test_byte_budget_fails_closed(tmp_path):
    (tmp_path / 'a').write_text('1234')
    cache = Cache(root=tmp_path, max_scan_bytes=3)
    cache.put('read_file', 'a', '1234')
    assert cache.get('read_file', 'a') is None


def test_error_never_cached(tmp_path):
    cache = Cache(root=tmp_path)
    cache.put('grep', 'x', 'ERROR: transient')
    assert cache.get('grep', 'x') is None


def test_lru_and_zero_capacity(tmp_path):
    cache = Cache(root=tmp_path, max_entries=2)
    cache.put('grep', 'a', 'a')
    cache.put('grep', 'b', 'b')
    assert cache.get('grep', 'a') == 'a'
    cache.put('grep', 'c', 'c')
    assert cache.get('grep', 'b') is None
    assert cache.get('grep', 'a') == 'a'
    disabled = Cache(root=tmp_path, max_entries=0)
    disabled.put('grep', 'x', 'x')
    assert disabled.get('grep', 'x') is None


def test_concurrent_change_not_cached(tmp_path):
    path = tmp_path / 'a'
    path.write_text('old')
    cache = Cache(root=tmp_path)
    async def execute():
        path.write_text('new')
        return 'old'
    assert asyncio.run(cache.observe('read_file', 'a', execute)) == ('old', False)
    assert cache.get('read_file', 'a') is None


def test_async_hit_and_write_bypass(tmp_path):
    (tmp_path / 'a').write_text('a')
    cache = Cache(root=tmp_path)
    calls = []
    async def execute():
        calls.append(1)
        return 'a'
    async def run():
        assert await cache.observe('read_file', 'a', execute) == ('a', False)
        assert await cache.observe('read_file', 'a', execute) == ('a', True)
        for _ in range(2):
            assert await cache.observe('write_file', 'a', execute) == ('a', False)
    asyncio.run(run())
    assert len(calls) == 3


def test_missing_root_fails_closed(tmp_path):
    cache = Cache(root=tmp_path / 'missing')
    cache.put('grep', 'x', 'x')
    assert cache.get('grep', 'x') is None


def test_symlink_cannot_stamp_external_bytes(tmp_path):
    root = tmp_path / 'root'
    root.mkdir()
    outside = tmp_path / 'secret'
    outside.write_text('private')
    try:
        (root / 'link').symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip('no symlink support')
    cache = Cache(root=root)
    assert cache._workspace_stamp('read_file', 'link') is None
    assert cache._workspace_stamp('grep', 'x') is None


def test_file_hash_is_chunked_and_detects_same_size_changes(tmp_path, monkeypatch):
    import os

    target = tmp_path / "report.txt"
    target.write_bytes(b"a" * (1024 * 1024 + 1))
    cache = Cache(root=tmp_path, max_scan_bytes=target.stat().st_size)
    reads = []
    real_read = os.read

    def counted_read(fd, size):
        reads.append(size)
        return real_read(fd, size)

    monkeypatch.setattr(os, "read", counted_read)
    old = cache._workspace_stamp("read_file", target.name)
    assert old is not None
    assert reads and max(reads) <= 64 * 1024
    before = target.stat()
    with target.open("r+b") as output:
        output.seek(-1, os.SEEK_END)
        output.write(b"b")
    os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns))
    new = cache._workspace_stamp("read_file", target.name)
    assert new is not None and new != old


def test_file_mutated_mid_hash_is_not_a_valid_snapshot(tmp_path, monkeypatch):
    import os

    target = tmp_path / "report.txt"
    target.write_bytes(b"a" * (128 * 1024))
    before = target.stat()
    real_read = os.read

    def changing_read(fd, size):
        chunk = real_read(fd, size)
        if chunk:
            os.utime(target, ns=(before.st_atime_ns, before.st_mtime_ns + 2_000_000_000))
        return chunk

    monkeypatch.setattr(os, "read", changing_read)
    assert Cache(root=tmp_path)._workspace_stamp("read_file", target.name) is None


def test_no_stamps_through_internal_symlinks(tmp_path):
    folder = tmp_path / "notes"
    folder.mkdir()
    target = folder / "letter.txt"
    target.write_text("test")
    try:
        (tmp_path / "alias.txt").symlink_to(target)
        (tmp_path / "alias").symlink_to(folder, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink support unavailable")
    cache = Cache(root=tmp_path)
    assert cache._workspace_stamp("read_file", "alias.txt") is None
    assert cache._workspace_stamp("read_structure", "alias/letter.txt") is None


def test_empty_directories_affect_scope_and_consume_scan_budget(tmp_path):
    cache = Cache(root=tmp_path, max_scan_entries=1)
    # The grep tool infers scope from an existing trailing directory name.
    cache.put("grep", "summary in notes", "whole workspace")
    (tmp_path / "notes").mkdir()
    assert cache.get("grep", "summary in notes") is None
    assert cache._workspace_stamp("grep", "summary") is not None
    (tmp_path / "reports").mkdir()
    assert cache._workspace_stamp("grep", "summary") is None


def test_disabled_cache_never_scans(tmp_path, monkeypatch):
    cache = Cache(root=tmp_path, max_entries=0)
    monkeypatch.setattr(cache, "_workspace_stamp", lambda *_: pytest.fail("disabled cache scanned"))

    async def execute():
        return "ok"

    cache.put("grep", "sample", "ok")
    assert cache.get("grep", "sample") is None
    assert asyncio.run(cache.observe("grep", "sample", execute)) == ("ok", False)


def test_followers_revalidate_changed_file_instead_of_copying_leader(tmp_path):
    target = tmp_path / "notes.txt"
    target.write_text("old")
    cache = Cache(root=tmp_path)

    async def run():
        started = asyncio.Event()
        release = asyncio.Event()

        async def first():
            started.set()
            await release.wait()
            target.write_text("new")
            return "old"

        async def second():
            return target.read_text()

        leader = asyncio.create_task(cache.observe("read_file", target.name, first))
        await started.wait()
        follower = asyncio.create_task(cache.observe("read_file", target.name, second))
        await asyncio.sleep(0)
        release.set()
        assert await leader == ("old", False)
        assert await follower == ("new", False)
        assert await cache.observe("read_file", target.name, second) == ("new", True)

    asyncio.run(asyncio.wait_for(run(), timeout=5))


@pytest.mark.parametrize("outcome", ["cancel", "exception", "error", "oversize"])
def test_failed_leader_never_strands_or_poisons_followers(tmp_path, outcome):
    cache = Cache(root=tmp_path, max_observation_chars=24)

    async def run():
        started = asyncio.Event()
        release = asyncio.Event()

        async def first():
            started.set()
            await release.wait()
            if outcome == "exception":
                raise ValueError("fixture")
            return "ERROR: transient" if outcome == "error" else "x" * 25

        async def second():
            return "fresh"

        leader = asyncio.create_task(cache.observe("grep", "notes", first))
        await started.wait()
        follower = asyncio.create_task(cache.observe("grep", "notes", second))
        await asyncio.sleep(0)
        if outcome == "cancel":
            leader.cancel()
            with pytest.raises(asyncio.CancelledError):
                await leader
        elif outcome == "exception":
            release.set()
            with pytest.raises(ValueError, match="fixture"):
                await leader
        else:
            release.set()
            assert (await leader)[1] is False
        assert await follower == ("fresh", False)
        assert await cache.observe("grep", "notes", second) == ("fresh", True)

    asyncio.run(asyncio.wait_for(run(), timeout=5))


def test_cancelled_waiter_does_not_cancel_owner_and_clear_invalidates_inflight(tmp_path):
    cache = Cache(root=tmp_path)

    async def run():
        started = asyncio.Event()
        release = asyncio.Event()

        async def first():
            started.set()
            await release.wait()
            return "previous"

        async def second():
            return "fresh"

        leader = asyncio.create_task(cache.observe("grep", "notes", first))
        await started.wait()
        waiter = asyncio.create_task(cache.observe("grep", "notes", first))
        await asyncio.sleep(0)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        cache.clear()
        assert await cache.observe("grep", "notes", second) == ("fresh", False)
        release.set()
        assert await leader == ("previous", False)
        assert await cache.observe("grep", "notes", second) == ("fresh", True)

    asyncio.run(asyncio.wait_for(run(), timeout=5))


def test_nested_read_cannot_wait_on_its_own_flight(tmp_path):
    cache = Cache(root=tmp_path)

    async def inner():
        return "ok"

    async def outer():
        raw, _ = await cache.observe("grep", "notes", inner)
        return raw

    async def run():
        assert await cache.observe("grep", "notes", outer) == ("ok", False)
        assert await cache.observe("grep", "notes", inner) == ("ok", True)

    asyncio.run(asyncio.wait_for(run(), timeout=5))
