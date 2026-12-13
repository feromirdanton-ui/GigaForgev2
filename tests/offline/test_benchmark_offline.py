"""The timed gate must reject bad evidence without relying on the speed of CI."""

import asyncio
import subprocess

import pytest

from scripts import benchmark_offline as bench
from scripts import offline_workload as work


def pairs():
    return [
        {
            "first": bench.ARMS[index % 2],
            **{arm: dict.fromkeys(bench.METRICS, 100) for arm in bench.ARMS},
        }
        for index in range(10)
    ]


def test_paired_cpu_gate_is_opt_in_and_ignores_wall_time():
    rows = pairs()
    for i, row in enumerate(rows):
        row["candidate"]["startup_cpu_ns"] = 1000 if i == 0 else 109
        row["candidate"]["retrieval_cpu_ns"] = 111
        row["candidate"]["read_1_cold_wall_ns"] = 900
    assert bench.summarize(rows)["cpu_gate"] == "disabled"
    assert bench.summarize(rows, 11)["cpu_gate"] == "pass"
    result = bench.summarize(rows, 10)
    assert result["cpu_gate"] == "fail"
    assert result["violations"] == ["retrieval_cpu_ns"]
    data = result["summary"]["startup_cpu_ns"]
    assert data["median_paired_change_pct"] == 9
    assert data["candidate"] == {"p50": 109, "p95": 1000}


def test_median_of_paired_ratios_not_ratio_of_medians():
    rows = pairs()
    for row in rows[:5]:
        row["baseline"]["startup_cpu_ns"] = 10
    assert bench.summarize(rows)["summary"]["startup_cpu_ns"]["median_paired_change_pct"] == 450


@pytest.mark.parametrize("value", [False, 0, -1, None, float("nan"), float("inf")])
def test_bad_metric_fails_without_a_timing_gate(value):
    rows = pairs()
    rows[2]["candidate"]["worker_peak_rss_kib"] = value
    with pytest.raises(ValueError, match="metric"):
        bench.summarize(rows)


def test_missing_metric_or_unbalanced_order_fails():
    rows = pairs()
    del rows[4]["baseline"]["retrieval_cpu_ns"]
    with pytest.raises(ValueError, match="metric"):
        bench.summarize(rows)
    rows[1]["first"] = "baseline"
    with pytest.raises(ValueError, match="arm"):
        bench.summarize(rows)


@pytest.mark.parametrize(
    "count,limit",
    [(0, None), (3, None), (52, None), (8, 10), (10, -1), (10, float("nan")), (10, float("inf"))],
)
def test_insufficient_or_invalid_comparison_is_not_a_pass(count, limit):
    with pytest.raises(ValueError):
        bench.policy(count, limit)


def test_snapshot_is_local_committed_source_only(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    (root / "gigaforge").mkdir(parents=True)
    (root / "ci").mkdir()
    (root / bench.LOCK).write_bytes(b"fixture")
    module = root / "gigaforge/__init__.py"
    module.write_text("version = 1")
    (root / "gigaforge/.env").write_text("EXAMPLE=not-for-export")
    env = bench.environment(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, env=env, timeout=10)

    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", "fixture")
    module.write_text("version = 2")
    monkeypatch.setattr(bench, "ROOT", root)
    target = tmp_path / "copy"
    assert (
        bench.snapshot("HEAD", target, env, b"fixture") == git("rev-parse", "HEAD").decode().strip()
    )
    assert (target / "gigaforge/__init__.py").read_text() == "version = 1"
    assert not (target / "gigaforge/.env").exists()
    with pytest.raises(ValueError, match="lock differs"):
        bench.snapshot("HEAD", target, env, b"mismatch")
    with pytest.raises(ValueError, match="commit SHA"):
        bench.snapshot("main", target, env, b"fixture")


def test_fixed_workload_recovers_correct_answers_across_edits(tmp_path):
    metrics = {}
    corpus = work.fixture(tmp_path)
    work.retrieval(tmp_path, corpus, metrics)
    assert corpus["files"] == 65
    for width in work.WIDTHS:
        assert asyncio.run(work.reads(tmp_path, width, metrics)) == [1, 0, 1]
    assert set(metrics) == set(bench.METRICS) - {
        "startup_wall_ns",
        "startup_cpu_ns",
        "worker_peak_rss_kib",
    }


def test_stale_data_is_not_counted_as_a_performance_win(tmp_path, monkeypatch):
    from gigaforge.agents.react_tools import ReadFileTool

    async def stale(*args, **kwargs):
        return work.DOCUMENT * 256

    monkeypatch.setattr(ReadFileTool, "run", stale)
    with pytest.raises(ValueError, match="stale"):
        asyncio.run(work.reads(tmp_path, 1, {}))


def test_command_exits_nonzero_on_cpu_violation(monkeypatch, capsys):
    import json
    import sys

    rows = pairs()
    for row in rows:
        row["candidate"]["startup_cpu_ns"] = 120
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(
        sys, "argv", ["benchmark", "--baseline", "a" * 40, "--max-cpu-regression-pct", "10"]
    )
    monkeypatch.setattr(
        bench, "benchmark", lambda base, args: bench.summarize(rows, args.max_cpu_regression_pct)
    )
    assert bench.main() == 1
    assert json.loads(capsys.readouterr().out)["violations"] == ["startup_cpu_ns"]
