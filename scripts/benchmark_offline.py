"""Measure two trusted local Git commits on identical provider-free tasks (Linux)."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import os
import platform
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
import time
from importlib.metadata import version
from pathlib import Path

if __package__:
    from .check_offline import ROOT, environment
    from .offline_workload import PHASES, WIDTHS
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from check_offline import ROOT, environment
    from offline_workload import PHASES, WIDTHS

ARMS = ("baseline", "candidate")
CPU_GATES = {"startup_cpu_ns", "retrieval_cpu_ns"}
STAGES = ["startup", "retrieval"] + [f"read_{n}_{phase}" for n in WIDTHS for phase in PHASES]
METRICS = [f"{s}_{k}_ns" for s in STAGES for k in ("wall", "cpu")] + ["worker_peak_rss_kib"]
LOCK = "ci/offline.lock"


def snapshot(ref: str, dest: Path, env: dict, lock: bytes) -> str:
    """No checkout, fetch, project installer, Git hooks or copied dotenv files."""
    if not re.fullmatch("HEAD|[0-9a-f]{40}", ref):
        raise ValueError("Use HEAD or a full local commit SHA")

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", *args], cwd=ROOT, env=env, timeout=30)

    sha = git("rev-parse", "--verify", f"{ref}^{{commit}}").decode().strip()
    if git("show", f"{sha}:{LOCK}") != lock:
        raise ValueError(f"{sha}: offline dependency lock differs")
    archive = git("archive", "--format=tar", sha, "gigaforge")
    with tarfile.open(fileobj=io.BytesIO(archive)) as files:
        for entry in files:
            name = Path(entry.name)
            if name.suffix != ".py":
                continue
            if not entry.isfile() or name.parts[0] != "gigaforge" or ".." in name.parts:
                raise ValueError("Unsafe source entry")
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with files.extractfile(entry) as stream:
                path.write_bytes(stream.read())
    if not (dest / "gigaforge/__init__.py").is_file():
        raise ValueError("Missing GigaForge package")
    return sha


def dependencies(lock: bytes) -> dict:
    versions = {}
    for line in lock.decode().splitlines():
        if line and not line.startswith((" ", "#")):
            name, expected = line.split()[0].split("==")
            if version(name) != expected:
                raise ValueError(f"Expected {name}=={expected}; install {LOCK} in a fresh venv")
            versions[name] = expected
    if not {"httpx", "pydantic", "pytest", "typer"} <= versions.keys():
        raise ValueError("Incomplete offline lock")
    return versions


def cpu_model() -> str | None:
    try:
        with Path("/proc/cpuinfo").open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if line.startswith("model name"):
                    return line.partition(":")[2].strip()
    except OSError:
        pass
    return None


def child_cpu_ns() -> int:
    import resource

    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round((usage.ru_utime + usage.ru_stime) * 1e9)


def sample(src: Path, env: dict, workload: bytes) -> dict:
    def invoke(*args: str, code: bytes | None = None) -> dict:
        output = subprocess.check_output(
            [sys.executable, *args], input=code, cwd=src, env=env, timeout=60
        )
        if (src.parent / "guard/network-attempt").exists():
            raise ValueError("Network attempt during offline benchmark")
        return json.loads(output)

    cpu = child_cpu_ns()
    wall = time.perf_counter_ns()
    catalog = invoke("-m", "gigaforge.cli", "agents", "--json")
    elapsed = time.perf_counter_ns() - wall
    consumed = child_cpu_ns() - cpu
    names = [row["name"] for row in catalog["agents"]]
    if (
        any(not isinstance(n, str) or not n.strip() for n in names)
        or len(set(names)) != len(names)
        or not {"planner", "coder", "reviewer"} <= set(names)
    ):
        raise ValueError("Missing or duplicated CLI roles")
    result = invoke("-", code=workload)
    result["metrics"].update(startup_wall_ns=elapsed, startup_cpu_ns=consumed)
    result["agents"] = sorted(names)
    return result


def quantiles(values: list[int]) -> dict:
    return {
        "p50": statistics.median(values),
        "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1],
    }


def policy(count: int, limit: float | None) -> None:
    if not 2 <= count <= 50 or count % 2:
        raise ValueError("Need 2–50 matched pairs (even)")
    if limit is not None and (count < 10 or not math.isfinite(limit) or limit < 0):
        raise ValueError("CPU guard requires >=10 pairs and a nonnegative finite percentage")


def summarize(pairs: list[dict], limit: float | None = None) -> dict:
    """Only coarse CPU metrics may gate a controlled run. Never gate wall time on CI."""
    policy(len(pairs), limit)
    for index, pair in enumerate(pairs):
        if pair.keys() != {"first", *ARMS} or pair["first"] != ARMS[index % 2]:
            raise ValueError("Missing or misordered arm")
        for arm in ARMS:
            metrics = pair[arm]
            if metrics.keys() != set(METRICS) or any(
                type(value) is not int or value <= 0 for value in metrics.values()
            ):
                raise ValueError(f"Invalid or missing {arm} metric")
    summary = {}
    violations = []
    for metric in METRICS:
        left = [pair["baseline"][metric] for pair in pairs]
        right = [pair["candidate"][metric] for pair in pairs]
        delta = statistics.median(100 * (b - a) / a for a, b in zip(left, right, strict=True))
        summary[metric] = {
            "baseline": quantiles(left),
            "candidate": quantiles(right),
            "median_paired_change_pct": delta,
        }
        if limit is not None and metric in CPU_GATES and delta > limit:
            violations.append(metric)
    return {
        "summary": summary,
        "max_cpu_regression_pct": limit,
        "cpu_gate": "disabled" if limit is None else ("fail" if violations else "pass"),
        "violations": violations,
    }


def benchmark(base: Path, args: argparse.Namespace) -> dict:
    lock = (ROOT / LOCK).read_bytes()
    versions = dependencies(lock)
    workload = (ROOT / "scripts/offline_workload.py").read_bytes()
    commits, envs = {}, {}
    for arm in ARMS:
        temp = base / arm
        temp.mkdir()
        envs[arm] = environment(temp)
        envs[arm].update(
            PYTHONHASHSEED="0",
            GIGAFORGE_RUNTIME_PROFILE="native",
            GIT_NO_LAZY_FETCH="1",
            GIT_NO_REPLACE_OBJECTS="1",
        )
        commits[arm] = snapshot(getattr(args, arm), temp / "src", envs[arm], lock)

    if commits["baseline"] == commits["candidate"] and args.max_cpu_regression_pct is not None:
        raise ValueError("Cannot gate an identical commit against itself")
    # Warm source bytecode and the OS page cache once on both sides.
    warm = {arm: sample(base / arm / "src", envs[arm], workload) for arm in ARMS}
    if not set(warm["baseline"]["agents"]) <= set(warm["candidate"]["agents"]):
        raise ValueError("Candidate dropped an agent")
    fixture = warm["baseline"]["fixture"]
    if warm["candidate"]["fixture"] != fixture:
        raise ValueError("Mismatched fixture")
    pairs = []
    for index in range(args.pairs):
        pair = {"first": ARMS[index % 2]}
        for arm in ARMS if index % 2 == 0 else reversed(ARMS):
            row = sample(base / arm / "src", envs[arm], workload)
            if row["fixture"] != fixture or row["agents"] != warm[arm]["agents"]:
                raise ValueError("Mismatched fixture or inconsistent CLI catalog")
            if row["callbacks"] != {str(width): [1, 0, 1] for width in WIDTHS}:
                raise ValueError("Read callback count regressed")
            pair[arm] = row["metrics"]
        pairs.append(pair)
    return {
        "schema": "gigaforge.offline-pairs.v1",
        "commits": commits,
        "workload_sha256": hashlib.sha256(workload).hexdigest(),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "lock_sha256": hashlib.sha256(lock).hexdigest(),
        "guard_sha256": hashlib.sha256((ROOT / "ci/network_guard.py").read_bytes()).hexdigest(),
        "environment": {
            "platform": platform.system(),
            "kernel": platform.release(),
            "arch": platform.machine(),
            "cpu_model": cpu_model(),
            "allowed_cpus": len(os.sched_getaffinity(0)),
            "python": platform.python_version(),
            "packages": versions,
            "hash_seed": 0,
            "provider": None,
        },
        "fixture": fixture,
        "warmups_per_arm": 1,
        "verified_read_responses_per_arm_per_pair": len(PHASES) * sum(WIDTHS),
        "catalogs": {arm: warm[arm]["agents"] for arm in ARMS},
        "callbacks_per_batch": warm["baseline"]["callbacks"],
        "pairs": pairs,
        **summarize(pairs, args.max_cpu_regression_pct),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, help="Full SHA of a trusted local commit")
    parser.add_argument("--candidate", default="HEAD", help="Full SHA or HEAD (default)")
    parser.add_argument("--pairs", type=int, default=10, help="Even count, 2–50 (default 10)")
    parser.add_argument("--max-cpu-regression-pct", type=float, help="Opt-in limit, >=10 pairs")
    args = parser.parse_args()
    if sys.platform != "linux":
        parser.error("This benchmark requires Linux for child CPU and peak RSS")
    try:
        policy(args.pairs, args.max_cpu_regression_pct)
        with tempfile.TemporaryDirectory(prefix="gf-pairs-") as directory:
            result = benchmark(Path(directory), args)
    except (
        OSError,
        ValueError,
        LookupError,
        TypeError,
        ImportError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(bool(result["violations"]))


if __name__ == "__main__":
    raise SystemExit(main())
