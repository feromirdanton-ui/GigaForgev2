"""Portable tests for the real bridge's lifecycle model and local profile I/O."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from gigaforge.desktop.jubilee_activity import JubileeActivity
from gigaforge.desktop.jubilee_profiles import read_profile, write_profile


def event(name, kind="subagent.start", index=1, **extra):
    return {"kind": "step", "ts": "2026-01-01T00:00:00Z",
            "data": {"event": kind, "name": name, "spawn_index": index, **extra}}


def test_live_lifecycle_acknowledgements_are_independent_and_expire():
    now = [1000]
    model = JubileeActivity(lambda: now[0])
    assert model.accept(event("researcher"))
    now[0] += 500
    assert model.accept(event("reviewer", index=2))
    assert not model.accept(event("researcher"))
    assert {mark["name"] for mark in model.snapshot()} == {"reviewer", "researcher"}
    now[0] += 1000
    assert [mark["name"] for mark in model.snapshot()] == ["reviewer"]
    assert model.accept(event("reviewer", "subagent.finish", index=2, ok=False))
    assert model.snapshot()[0]["direction"] == "in"
    assert model.snapshot()[0]["failed"] is True
    now[0] += 1500
    assert model.snapshot() == []


def test_lifecycle_rejects_non_events_and_reset_clears_deduplication():
    model = JubileeActivity(lambda: 1000)
    assert not model.accept({"kind": "tool", "data": {"name": "reviewer"}})
    assert not model.accept(event("", "subagent.start"))
    assert not model.accept(event("reviewer", "transfer"))
    assert not model.accept({"kind": "step", "data": []})
    assert model.accept(event("reviewer"))
    model.clear()
    assert model.snapshot() == []
    assert model.accept(event("reviewer"))
    marks = model.snapshot()
    marks[0]["direction"] = "tampered"
    assert model.snapshot()[0]["direction"] == "out"


def test_lifecycle_memory_is_bounded():
    model = JubileeActivity(lambda: 1000)
    for i in range(80):
        assert model.accept(event(f"agent-{i}", index=i))
    assert len(model.snapshot()) == model.MAX_AGENTS


def payload(**overrides):
    value = {"schema": "gigaforge.visual-preset", "version": 1,
             "name": "Аврора · 光", "values": {"palette": "aurora", "intensity": 108}}
    return json.dumps({**value, **overrides}, ensure_ascii=False)


def test_profile_reference_schema_roundtrip_and_atomic_replace(tmp_path: Path):
    path = tmp_path / "profile.json"
    write_profile(path, payload())
    assert json.loads(read_profile(path)) == json.loads(payload())
    write_profile(path, payload(name="Prism", values={"palette": "prism"}))
    assert json.loads(read_profile(path))["name"] == "Prism"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("bad", [payload(version=2), payload(version=True), payload(values=[]),
                                 payload(name=" "), "not json", '{"x": NaN}'])
def test_profile_rejects_bad_schema_without_overwriting(tmp_path: Path, bad):
    path = tmp_path / "profile.json"
    write_profile(path, payload())
    before = path.read_bytes()
    with pytest.raises(ValueError):
        write_profile(path, bad)
    assert path.read_bytes() == before


def test_profile_rejects_oversized_and_non_json(tmp_path: Path):
    path = tmp_path / "huge.json"
    path.write_bytes(b"x" * 65537)
    with pytest.raises(ValueError):
        read_profile(path)
    with pytest.raises(ValueError):
        write_profile(tmp_path / "wrong.txt", payload())
