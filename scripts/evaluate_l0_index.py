"""Matched local benchmark for the Python index behind "gigaforge index --full".

Run from a checkout with the project's Python Tree-sitter dependencies:

    python -m scripts.evaluate_l0_index --iterations 5

For comparison run the same file from the baseline checkout:

    python - --iterations 5 < ../candidate/scripts/evaluate_l0_index.py

Times are warm, full reindexes, excluding fixture generation and the separate
SQLite trace pass. No model calls, user repositories or credentials required.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import tempfile
import time
from pathlib import Path

from gigaforge.l0.index import L0Index


def fingerprint(index: L0Index) -> tuple[dict[str, int], str]:
    """Compare every public row except local timestamps, IDs and temp dir prefixes."""
    queries = {
        "files": "SELECT path,sha,lines FROM files ORDER BY path",
        "symbols": (
            "SELECT path,name,kind,qname,signature,start_line,end_line,body_hash "
            "FROM symbols ORDER BY path,id"
        ),
        "imports": "SELECT path,module,alias FROM imports ORDER BY path,id",
        "string_literals": "SELECT path,value,line FROM string_literals ORDER BY path,id",
        "calls": "SELECT caller_path,caller_symbol,callee FROM calls ORDER BY caller_path,id",
    }
    digest = hashlib.sha256()
    counts = {}
    for table, query in queries.items():
        counts[table] = 0
        for row in index.conn.execute(query):
            fields = (table, Path(row[0]).name, *row[1:])
            digest.update(json.dumps(fields, ensure_ascii=False).encode() + b"\n")
            counts[table] += 1
    return counts, digest.hexdigest()


def measure(base: Path, files: int, per_file: int, iterations: int) -> dict:
    src = base / "src"
    src.mkdir(parents=True)
    for i in range(files):
        code = "import decimal\n\n" + "".join(
            f"def invoice_{j:05d}(amount: str) -> str:\n"
            f'    return "Фактура № {j:05d}: {{}} €".format(amount)\n\n'
            for j in range(i * per_file, (i + 1) * per_file)
        )
        (src / f"part_{i:04d}.py").write_bytes(code.encode())

    index = L0Index(db_path=base / "local.sqlite3")

    def refresh():
        if index.index_repo(src) != files:
            raise RuntimeError("Not all synthetic files were indexed; check Tree-sitter packages")

    commits = 0

    def trace(statement):
        nonlocal commits
        if statement == "COMMIT":
            commits += 1

    try:
        refresh()  # import and initialise the grammar, populate existing rows
        times = []
        for _ in range(iterations):
            start = time.perf_counter_ns()
            refresh()
            times.append(time.perf_counter_ns() - start)
        index.conn.set_trace_callback(trace)
        refresh()
        index.conn.set_trace_callback(None)
        counts, digest = fingerprint(index)
        symbols = files * per_file
        expected = {
            "files": files,
            "symbols": symbols,
            "imports": files,
            "string_literals": symbols,
            "calls": symbols,
        }
        if counts != expected:
            raise RuntimeError(f"Unexpected result: {counts}")
        return {
            "rows": counts,
            "source_bytes": sum(p.stat().st_size for p in src.iterdir()),
            "median_ms": statistics.median(times) / 1e6,
            "commits": commits,
            "index_sha256": digest,
        }
    finally:
        index.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--iterations", type=int, default=5)
    args = parser.parse_args()
    if not 1 <= args.iterations <= 20:
        parser.error("--iterations must be between 1 and 20")
    with tempfile.TemporaryDirectory(prefix="gf-l0-") as directory:
        root = Path(directory)
        report = {
            "iterations": args.iterations,
            "single_module": measure(root / "wide", 1, 2048, args.iterations),
            "many_files": measure(root / "many", 384, 8, args.iterations),
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
