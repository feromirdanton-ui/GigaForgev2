"""Time real Qt bridge actions on fixed local histories; not a startup/FPS test.

Run with the Qt gate interpreter: python -I scripts/benchmark_chat_history.py
For a baseline, copy this file into the earlier checkout's scripts directory.
Compare alternating fresh processes and verify every output digest matches.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def _seed(directory: Path, sessions: int) -> None:
    from gigaforge.ui.chat import ChatEvent

    directory.mkdir(parents=True, exist_ok=True)
    for i in range(sessions):
        path = directory / f"chat{i:04}.jsonl"
        events = [ChatEvent(
            kind="command" if j % 3 == 0 else "say",
            text=f"Счёт {i:05} · строка {j}: сумма 40,00 EUR. Проверьте номер и валюту.",
            data={"role": "user"} if j % 3 == 0 else {"tokens": 42},
            ts="2023-11-14T22:13:20Z",
        ).to_dict() for j in range(120)]
        path.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), encoding="utf-8")
        os.utime(path, (1700000000 + i,) * 2)
        if i % 7 == 0:
            path.with_suffix(".title").write_text(f"Review {i}", encoding="utf-8")


def measure() -> dict:
    from gigaforge.desktop.context import AppContext
    from gigaforge.desktop.qt_app import _make_bridge_types, _qt_bindings

    qt = _qt_bindings()
    app = qt[5][0]([])
    bridge_type = _make_bridge_types(qt)
    results = {}
    for size in (24, 240):
        repo = Path(os.environ["HOME"]) / f"project-{size}"
        repo.mkdir()
        ctx = AppContext.create(repo_root=str(repo), probe_models=False)
        try:
            bridge = bridge_type(ctx, offline=True)
            directory = repo / ".gigaforge" / "chat"
            _seed(directory, size)
            selected = f"chat{size-1:04}"
            for step in ("first", "open", "new", "appended"):
                if step == "appended":
                    latest = directory / f"{selected}.jsonl"
                    with latest.open("a", encoding="utf-8") as handle:
                        handle.write('{"kind":"say","text":"Done"}\n')
                    os.utime(latest, (1700001000,) * 2)
                start = time.perf_counter_ns()
                if step == "open":
                    bridge.openChatSession(selected)
                else:
                    bridge.newChat()
                elapsed = time.perf_counter_ns() - start
                rows = bridge.chatSessions
                assert len(rows) == min(size, 100) and rows[0]["id"] == selected
                assert rows[0]["count"] == 120 + (step == "appended")
                assert rows[0]["active"] == (step == "open")
                digest = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
                results[f"{size}/{step}"] = {"ns": elapsed, "sha256": digest}
            bridge.deleteLater()
            app.processEvents()
        finally:
            ctx.close()
    return results


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from check_offline import copy_sources, environment

    with tempfile.TemporaryDirectory(prefix="gigaforge-history-") as directory:
        base = Path(directory)
        copy_sources(root, base / "src")
        env = environment(base)
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software",
                   GIGAFORGE_RUNTIME_PROFILE="native", GIGAFORGE_SKIP_MODEL_PROBE="1")
        command = "import json; from scripts.benchmark_chat_history import measure; print(json.dumps(measure()))"
        result = subprocess.run(
            [sys.executable, "-c", command], cwd=base / "src", env=env,
            stdout=subprocess.PIPE, check=True, timeout=90,
        )
        if (base / "guard/network-attempt").exists():
            raise RuntimeError("The benchmark attempted network access")
        print(result.stdout.decode().strip())


if __name__ == "__main__":
    main()
