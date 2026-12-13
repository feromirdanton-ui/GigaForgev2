"""Measure opening an existing 24,000-event chat in the real Qt bridge.

Run with the Qt gate interpreter: python -I scripts/benchmark_transcript_open.py
For comparison copy the same script into the earlier checkout's scripts folder.
This is a provider-free warmed selection, not app launch, FPS or inference.
"""
from __future__ import annotations

import gc
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc

def measure() -> dict:
    from gigaforge.desktop.context import AppContext
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    qt = _qt_bindings()
    app = qt[5][0]([])
    with tempfile.TemporaryDirectory() as temp:
        repo = Path(temp)
        chat = repo / ".gigaforge" / "chat" / "long.jsonl"
        chat.parent.mkdir(parents=True)
        with chat.open("w", encoding="utf-8") as file:
            for i in range(24_000):
                file.write(json.dumps({"kind":"say","text":f"Счёт № {i:05} • 40,00 EUR. " + "Архив " * 24,
                                      "data":{"line":i},"ts":"2026-01-01T00:00:00Z"},ensure_ascii=False)+"\n")
        ctx = AppContext.create(repo_root=str(repo), probe_models=False)
        b = _make_bridge_types(qt)(ctx, offline=True)
        times = []
        hashes = set()
        for _ in range(5):
            gc.collect()
            start = time.perf_counter_ns()
            b.openChatSession("long")
            times.append((time.perf_counter_ns() - start) / 1e6)
            assert len(b.events) == 250 # Must preserve the entire displayed suffix.
            hashes.add(hashlib.sha256(json.dumps(b.events, ensure_ascii=False, sort_keys=True).encode()).hexdigest())
        gc.collect()
        tracemalloc.start()
        b.openChatSession("long")
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result = {"ms": statistics.median(times), "peak_mib": peak / (1 << 20), "digests": sorted(hashes)}
        b.shutdown()
        ctx.close()
    return result


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from check_offline import copy_sources, environment

    with tempfile.TemporaryDirectory(prefix="gigaforge-transcript-") as directory:
        base = Path(directory)
        copy_sources(root, base / "src")
        env = environment(base)
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   GIGAFORGE_RUNTIME_PROFILE="native", GIGAFORGE_SKIP_MODEL_PROBE="1")
        command = (
            "import json; from scripts.benchmark_transcript_open import measure; "
            "print(json.dumps(measure()))"
        )
        result = subprocess.run(
            [sys.executable, "-c", command], cwd=base / "src", env=env,
            stdout=subprocess.PIPE, check=True, timeout=90,
        )
        if (base / "guard/network-attempt").exists():
            raise RuntimeError("The benchmark attempted network access")
        print(result.stdout.decode().strip())


if __name__ == "__main__":
    main()
