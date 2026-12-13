"""Regression tests for the provider-free gate; no real sockets or credentials."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import check_offline as gate


def test_private_workspace(tmp_path, monkeypatch):
    root, target = tmp_path / "repo", tmp_path / "src"
    for folder in ("ci", "gigaforge", "scripts", "tests"):
        (root / folder).mkdir(parents=True)
    (root / "pyproject.toml").write_text("")
    (root / ".env").write_text("EXAMPLE=unwanted")
    (root / "gigaforge/.gigaforge.env").write_text("EXAMPLE=unwanted")
    (root / "gigaforge/module.py").write_text("ok = True")
    gate.copy_sources(root, target)
    assert (target / "gigaforge/module.py").read_text() == "ok = True"
    assert not (target / ".env").exists()
    assert not (target / "gigaforge/.gigaforge.env").exists()

    monkeypatch.setenv("GIGAFORGE_AUTH_KEY", "synthetic")
    monkeypatch.setenv("PYTEST_ADDOPTS", "--collect-only")
    child = gate.environment(tmp_path)
    assert Path(child["HOME"]) == tmp_path / "home"
    assert Path(child["PATH"].split(os.pathsep)[0]) == Path(sys.executable).parent
    assert "GIGAFORGE_AUTH_KEY" not in child and "PYTEST_ADDOPTS" not in child
    before = gate.source_digest(target)
    (root / ".env").write_text("EXAMPLE=changed")
    gate.copy_sources(root, tmp_path / "same")
    assert gate.source_digest(tmp_path / "same") == before
    (target / "gigaforge/module.py").write_text("ok = False")
    assert gate.source_digest(target) != before


def test_missing_audit_hook_aborts_before_checks(tmp_path, monkeypatch):
    (tmp_path / "ci").mkdir()
    (tmp_path / "ci/network_guard.py").write_text("# accidentally disabled")
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="network guard"):
        gate.environment(tmp_path)


def test_guard_records_swallowed_attempt_without_network(tmp_path):
    child = gate.environment(tmp_path)
    assert not (tmp_path / "guard/network-attempt").exists()
    script = """
import sys
try:
    sys.audit("socket.connect", None, ("example.invalid", 0))
except RuntimeError:
    pass
"""
    subprocess.run([sys.executable, "-c", script], env=child, cwd=tmp_path, check=True, timeout=10)
    assert (tmp_path / "guard/network-attempt").read_text() == "socket.connect"


@pytest.mark.parametrize(
    "names",
    [[], ["planner", "coder"]]
    + [["planner", "coder", "reviewer", invalid] for invalid in ("coder", None, [], "  ")],
)
def test_bad_cli_catalog_is_rejected(names):
    raw = json.dumps({"agents": [{"name": name} for name in names]}).encode()
    with pytest.raises(ValueError):
        gate.check_catalog(raw)


@pytest.mark.parametrize(
    "fragment",
    [
        '<testsuite tests="0"/>',
        '<testsuite tests="2"><testcase/></testsuite>',
        '<testsuite tests="1" failures="1"><testcase/></testsuite>',
        '<testsuite tests="2"><testcase/><testcase><skipped/></testcase></testsuite>',
        '<testsuite tests="1"><testcase><error/></testcase></testsuite>',
        '<testsuite tests="1"><testcase><failure/></testcase></testsuite>',
    ],
)
def test_incomplete_or_unsuccessful_gate_fails(tmp_path, fragment):
    report = tmp_path / "report.xml"
    report.write_text(fragment)
    with pytest.raises(ValueError):
        gate.check_report(report)


def test_each_explicitly_requested_module_must_contribute_cases(tmp_path):
    report = tmp_path / "report.xml"
    report.write_text(
        '<testsuites><testsuite tests="1"><testcase classname="tests.test_a.Suite" name="test_x"/>'
        "</testsuite></testsuites>"
    )
    assert gate.check_report(report, ("--noconftest", "tests/test_a.py")) == 1
    with pytest.raises(ValueError, match="test_b"):
        gate.check_report(report, ("tests/test_a.py", "tests/test_b.py"))
