"""Fixed synthetic workload for benchmark_offline.py. Runs once per isolated process."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

WIDTHS = (1, 8, 32)
PHASES = ("cold", "warm", "edit")
DOCUMENT = "Счёт № 00001, ред 03301: 40,00 EUR\n"


def clock() -> tuple[int, int]:
    return time.perf_counter_ns(), time.process_time_ns()


def record(metrics: dict, name: str, start: tuple[int, int]) -> None:
    wall, cpu = clock()
    metrics[f"{name}_wall_ns"] = wall - start[0]
    metrics[f"{name}_cpu_ns"] = cpu - start[1]


def fixture(root: Path) -> dict:
    header = "def calculateInvoiceTotals():\n"
    text = header + f"    return {DOCUMENT.strip()!r}\n"
    target = root / "invoice.py"
    target.write_bytes(text.encode("utf-8"))
    digest = hashlib.sha256(target.read_bytes())
    for i in range(64):
        noise = "".join(
            f"Item {i}/{j}: ordinary notes for the quarterly review.\n" for j in range(48)
        )
        (root / f"notes-{i:02}.md").write_bytes(noise.encode())
        digest.update(noise.encode())
    return {
        "corpus_sha256": digest.hexdigest(),
        "files": 65,
        "bytes": sum(p.stat().st_size for p in root.iterdir()),
    }


def retrieval(root: Path, corpus: dict, metrics: dict) -> None:
    from gigaforge.agents.context_compiler import compile_context

    start = clock()
    result = compile_context(root, "calculateInvoiceTotals")
    record(metrics, "retrieval", start)
    if (
        result.incomplete
        or result.scanned_files != corpus["files"]
        or result.scanned_bytes != corpus["bytes"]
        or not result.hits
    ):
        raise ValueError("Incomplete context retrieval")
    first = result.hits[0]
    target = (root / "invoice.py").read_bytes()
    if (
        first.path != "invoice.py"
        or first.digest != hashlib.sha256(target).hexdigest()
        or first.text != target.decode().rstrip("\n")
        or DOCUMENT.strip() not in result.text
        or len(result.text) > 4800
    ):
        raise ValueError("Wrong or ungrounded first result")


async def reads(root: Path, width: int, metrics: dict) -> list[int]:
    from gigaforge.agents.observation_cache import ObservationCache
    from gigaforge.agents.react_tools import ReActContext, ReadFileTool

    cache = ObservationCache(root=root)
    ctx = ReActContext(
        repo_root=root, worktree=root, sandbox=None, index=None, allow_file_writes=False
    )
    tool = ReadFileTool()
    path = root / "сметка.txt"
    original = DOCUMENT * 256
    updated = original.replace("40,00", "42,00")
    path.write_text(original, encoding="utf-8")
    calls = []

    async def read() -> str:
        calls[-1] += 1
        return await tool.run(path.name, ctx=ctx)

    for phase in PHASES:
        if phase == "edit":
            before = path.stat()
            path.write_text(updated, encoding="utf-8")
            os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
        calls.append(0)
        start = clock()
        results = await asyncio.gather(
            *(cache.observe("read_file", path.name, read) for _ in range(width))
        )
        record(metrics, f"read_{width}_{phase}", start)
        expected = updated if phase == "edit" else original
        if any(text != expected for text, _ in results):
            raise ValueError(f"{width} readers: stale or corrupted {phase} observation")
        hits = sum(hit for _, hit in results)
        if hits != width - calls[-1] or calls[-1] != int(phase != "warm"):
            raise ValueError(f"{width} readers: unexpected {phase} hits/callbacks")
    return calls


async def run(root: Path) -> dict:
    import resource

    corpus = fixture(root)
    metrics = {}
    retrieval(root, corpus, metrics)
    calls = {str(n): await reads(root, n, metrics) for n in WIDTHS}
    metrics["worker_peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return {"fixture": corpus, "metrics": metrics, "callbacks": calls}


if __name__ == "__main__":
    import gigaforge

    if Path(gigaforge.__file__).resolve().parent != Path.cwd() / "gigaforge":
        raise RuntimeError("The benchmark loaded a different checkout")
    with tempfile.TemporaryDirectory() as directory:
        print(json.dumps(asyncio.run(run(Path(directory)))))
