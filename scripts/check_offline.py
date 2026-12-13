"""Run GigaForge's provider-free regression gates. See docs/OFFLINE_CHECKS.md."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ("cli_live_commands", "provider_protocol", "provider_tls_settings", "anthropic_provider")
BENCH_CORE = ("pipeline_test_gate", "swebench_budget")
NATIVE = (
    *BENCH_CORE,
    "vitality_integration",
    "equilibrium_integration",
    "economy_integration",
    "conductor_integration",
    "continuity_integration",
    "symbiosis_integration",
    "energetics_integration",
    "parallel_tools",
    "repo_map_core",
    "l0_dangling_edges",
    "observation_cache",
    "observation_cache_wiring",
    *PROTOCOL,
    "document_figures",
    "document_quality",
    "synapse_context",
    "qml_tokens",
)
SOURCE_SUFFIXES = {".py", ".qml", ".js", ".html", ".frag", ".qsb", ".ico", ".png"}


def copy_sources(root: Path, target: Path) -> None:
    """Importing gigaforge loads .env near the package as well as in HOME and cwd."""
    for name in ("gigaforge", "scripts", "tests", "ci"):
        directory = root / name
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f"Expected a source directory: {name}")
        for src in directory.rglob("*"):
            rel = src.relative_to(root)
            if src.suffix not in SOURCE_SUFFIXES or any(p.startswith(".") for p in rel.parts):
                continue
            if src.is_symlink() or not src.is_file():
                raise ValueError(f"Expected a regular source file: {rel}")
            dst = target / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    project = root / "pyproject.toml"
    if project.is_symlink() or not project.is_file():
        raise ValueError("Expected a regular pyproject.toml")
    shutil.copyfile(project, target / project.name)


def verify_guard(guard: Path, env: dict[str, str]) -> None:
    """Python may ignore sitecustomize errors. Prove the hook runs before any tests."""
    probe = """
import sys
try:
    sys.audit("socket.connect", None, ("example.invalid", 0))
except RuntimeError:
    pass
else:
    sys.exit(1)
"""
    proc = subprocess.run([sys.executable, "-c", probe], cwd=guard.parent, env=env, timeout=10)
    marker = guard / "network-attempt"
    if proc.returncode or not marker.is_file() or marker.read_text() != "socket.connect":
        raise RuntimeError("Python offline network guard failed its startup check")
    marker.unlink()  # Only the synthetic audit event above; no socket was created.


def environment(base: Path) -> dict[str, str]:
    home = base / "home"
    home.mkdir()
    guard = base / "guard"
    guard.mkdir()
    shutil.copyfile(ROOT / "ci/network_guard.py", guard / "sitecustomize.py")
    # Do not forward provider credentials, pytest addopts, user plugins or Git overrides.
    env = {
        # A venv interpreter can be invoked directly, without activating its scripts.
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.environ["PATH"])),
        "HOME": str(home),
        "TMPDIR": str(base),
        "PYTHONPATH": str(guard),
        "PYTHONUTF8": "1",
        "PYTHONNOUSERSITE": "1",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "GIGAFORGE_SKIP_BROWSER_TESTS": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_TERMINAL_PROMPT": "0",
        "PIP_NO_INDEX": "1",
        "UV_OFFLINE": "1",
    }
    verify_guard(guard, env)
    return env


def check_catalog(raw: bytes) -> int:
    catalog = json.loads(raw)
    rows = catalog.get("agents") if isinstance(catalog, dict) else None
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("Invalid agent list in CLI JSON")
    names = [row.get("name") for row in rows]
    if any(not isinstance(n, str) or not n.strip() for n in names):
        raise ValueError("Invalid agent name in CLI JSON")
    if not {"planner", "coder", "reviewer"} <= set(names) or len(set(names)) != len(rows):
        raise ValueError("Missing or duplicate agents in CLI JSON")
    return len(names)


def check_report(report: Path, required: tuple[str, ...] = ()) -> int:
    """Check pytest's JUnit report independently of the subprocess exit code."""
    results = ET.parse(report).getroot()
    suites = [results] if results.tag == "testsuite" else results.findall("testsuite")
    cases = [case for suite in suites for case in suite.findall("testcase")]
    if not cases or any(
        int(suite.get("tests", "-1")) != len(suite.findall("testcase"))
        or any(int(suite.get(k, "0")) for k in ("skipped", "failures", "errors"))
        for suite in suites
    ):
        raise ValueError(f"Empty, incomplete or unsuccessful test suite in {report.name}")
    if any(results.find(f".//{tag}") is not None for tag in ("skipped", "failure", "error")):
        raise ValueError(f"Skipped or unsuccessful tests in {report.name}")
    covered = {part for case in cases for part in case.get("classname", "").split(".")}
    missing = {Path(arg).stem for arg in required if arg.endswith(".py")} - covered
    if missing:
        raise ValueError(f"No test cases for: {', '.join(sorted(missing))}")
    return len(cases)


def source_digest(src: Path) -> str:
    """Identify the copied test inputs, including local edits but no checkout metadata."""
    digest = hashlib.sha256()
    for path in sorted(src.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(src).as_posix().encode("utf-8") + b"\0")
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def run(suite: str, base: Path, *, as_json: bool = False) -> dict:
    if suite == "bench" and any(
        importlib.util.find_spec(m) is None for m in ("tree_sitter", "tree_sitter_python")
    ):
        raise ValueError("--suite bench requires tree-sitter and tree-sitter-python")
    src = base / "src"
    copy_sources(ROOT, src)
    env = environment(base)
    counts = {}
    summary = {"schema": "gigaforge.offline.v1", "suite": suite, "pytest": counts}
    if as_json:
        summary.update(python=platform.python_version(), source_sha256=source_digest(src))
    log = sys.stderr if as_json else sys.stdout

    def invoke(*args: str, capture: bool = False) -> bytes:
        print("+", *args, file=log, flush=True)
        result = subprocess.run(
            args,
            cwd=src,
            env=env,
            check=True,
            timeout=360,
            stdout=subprocess.PIPE if capture else log,
        )
        if (base / "guard/network-attempt").exists():
            raise RuntimeError("A Python test attempted a network operation")
        return result.stdout or b""

    def pytest(name: str, *args: str) -> None:
        report = base / f"{name}.xml"
        invoke(sys.executable, "-m", "pytest", "-q", "-ra", f"--junitxml={report}", *args)
        counts[name] = check_report(report, args)

    if suite in ("default", "python"):
        agents = check_catalog(
            invoke(sys.executable, "-m", "gigaforge.cli", "agents", "--json", capture=True)
        )
        print(f"CLI: {agents} distinct agents", file=log, flush=True)
        summary["agents"] = agents
        pytest("offline", "--confcutdir=tests/offline", "tests/offline")

    if suite in ("default", "python", "protocol", "bench"):
        names = {
            "protocol": PROTOCOL,
            "bench": (*BENCH_CORE, "bench_artifact"),
        }.get(suite, NATIVE)
        env["GIGAFORGE_RUNTIME_PROFILE"] = "native"
        pytest("native", "--noconftest", *(f"tests/test_{name}.py" for name in names))

    if suite in ("default", "js"):
        scripts = sorted((src / "scripts").glob("test_*.js"))
        if not scripts:
            raise ValueError("No JavaScript checks found")
        for script in scripts:
            invoke("node", "--permission", f"--allow-fs-read={src}", str(script.relative_to(src)))
        print(f"JavaScript: {len(scripts)} scripts passed", file=log, flush=True)
        summary["javascript"] = len(scripts)
        if as_json:
            summary["node"] = invoke("node", "--version", capture=True).decode().strip()

    if suite == "qt":
        env.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
        components = sorted((src / "tests").glob("test_*_qml.py"))
        if not components:
            raise ValueError("No QML components found")
        pytest(
            "qt",
            "--noconftest",
            "tests/test_qml_jubilee_r10.py",
            *(str(test.relative_to(src)) for test in components),
        )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print success JSON; logs go to stderr.")
    parser.add_argument(
        "--suite",
        choices=["default", "python", "protocol", "bench", "js", "qt"],
        default="default",
        help="Default: Python + JavaScript. Qt needs ci/qt.lock. Bench needs Python grammars.",
    )
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="gigaforge-offline-") as directory:
            summary = run(args.suite, Path(directory), as_json=args.json)
        if args.json:
            print(json.dumps(summary, sort_keys=True))
    except (OSError, ValueError, RuntimeError, ET.ParseError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Offline check failed: {error}\n")


if __name__ == "__main__":
    main()
