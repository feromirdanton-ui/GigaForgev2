from __future__ import annotations

import difflib
from pathlib import Path

from gigaforge.firewall.config import FirewallConfig
from gigaforge.firewall.validator import DiffValidator


def _validate_change(tmp_path: Path, before: str, after: str):
    path = tmp_path / "module.py"
    path.write_text(before, encoding="utf-8")
    diff = "".join(
        difflib.unified_diff(
            before.splitlines(keepends=True),
            after.splitlines(keepends=True),
            fromfile="a/module.py",
            tofile="b/module.py",
        )
    )
    validator = DiffValidator(
        config=FirewallConfig(
            repo_root=str(tmp_path),
            check_ruff=False,
            check_syntax=False,
            check_signatures=False,
            check_callers=False,
            check_missing_symbols=False,
            reindex_after_apply=False,
        )
    )
    return path, validator.validate(diff)


def test_rejects_new_same_argument_recursion_and_rolls_back(tmp_path: Path) -> None:
    before = 'def safe_idna_encode(host):\n    return host.encode("idna")\n'
    after = (
        "def safe_idna_encode(host):\n"
        "    try:\n"
        "        return safe_idna_encode(host)\n"
        "    except UnicodeError:\n"
        "        raise ValueError(host)\n"
    )

    path, outcome = _validate_change(tmp_path, before, after)

    assert not outcome.accepted
    assert outcome.attempts[0].rolled_back
    assert any(d.code == "GF101" for d in outcome.attempts[0].diagnostics)
    assert "terminating branch" in outcome.attempts[0].repair.text
    assert path.read_text(encoding="utf-8") == before


def test_allows_recursion_with_a_base_case(tmp_path: Path) -> None:
    before = "def factorial(n):\n    return n\n"
    after = (
        "def factorial(n):\n"
        "    if n <= 1:\n"
        "        return 1\n"
        "    return n * factorial(n - 1)\n"
    )

    _, outcome = _validate_change(tmp_path, before, after)

    assert outcome.accepted


def test_does_not_reject_unchanged_legacy_recursion(tmp_path: Path) -> None:
    before = (
        "def legacy(value):\n"
        "    return legacy(value)\n\n"
        "def ready():\n"
        "    return 1\n"
    )
    after = before.replace("return 1", "return 2")

    _, outcome = _validate_change(tmp_path, before, after)

    assert outcome.accepted
