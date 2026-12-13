"""Pure-stdlib admission invariants (including real multi-process crashes)."""
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.energetics import (EnergyBudget, ID_ENV, PATH_ENV, Attempt,
                                  allocation_units, model_attempt, resource_frame)


def configure(monkeypatch, tmp_path, cap=1000):
    budget = EnergyBudget.initialize(tmp_path / "energy.sqlite3", cap)
    monkeypatch.setenv(PATH_ENV, str(budget.path))
    monkeypatch.setenv(ID_ENV, budget.identity)
    return budget


def test_init_is_explicit_and_never_resets(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    budget.reserve(200)
    with pytest.raises(FileExistsError):
        EnergyBudget.initialize(budget.path, 9999)
    assert EnergyBudget.from_env().summary()["remaining"] == 800
    if os.name == "posix":
        assert budget.path.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("path,identity", [("", "a"*32), ("/x", ""), ("relative", "a"*32), ("/x", "invalid")])
def test_partial_or_invalid_config_fails_closed(monkeypatch, path, identity):
    monkeypatch.setenv(PATH_ENV, path)
    monkeypatch.setenv(ID_ENV, identity)
    with pytest.raises(BudgetExceeded):
        EnergyBudget.from_env()


def test_missing_or_replaced_ledger_is_not_created(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    budget.reserve(100)
    budget.path.unlink()
    with pytest.raises(BudgetExceeded):
        budget.reserve(1)
    assert not budget.path.exists()
    replacement = EnergyBudget.initialize(budget.path, 1000)
    assert replacement.identity != budget.identity
    with pytest.raises(BudgetExceeded, match="identity"):
        budget.reserve(1)
    assert replacement.summary()["charged"] == 0


def test_wrong_schema_and_permissions_refused(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    if os.name == "posix":
        budget.path.chmod(0o644)
        with pytest.raises(BudgetExceeded, match="private"):
            budget.reserve(1)
        budget.path.chmod(0o600)
    with sqlite3.connect(budget.path) as db:
        db.execute("DROP TABLE claims_v1")
    with pytest.raises(BudgetExceeded):
        budget.reserve(1)
    assert resource_frame()["status"] == "unavailable"


def test_allocation_includes_schema_unicode_and_output_ceiling():
    base = {"messages": [{"role": "user", "content": "a"}], "max_tokens": 30}
    assert allocation_units({**base, "max_tokens": 40}) - allocation_units(base) == 10
    assert allocation_units({**base, "messages": [{"role": "user", "content": "я"}]}) > allocation_units(base)
    assert allocation_units({**base, "functions": [{"name": "f", "parameters": {"type": "object"}}]}) > allocation_units(base)


@pytest.mark.parametrize("value", [None, 0, -1, True, 1.1, "10", 2**63])
def test_invalid_output_ceiling_refused(value):
    with pytest.raises(BudgetExceeded):
        allocation_units({"max_tokens": value})


def test_reports_can_only_increase_charge(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    payload = {"messages": [], "max_tokens": 30}
    units = allocation_units(payload)
    with model_attempt(budget, payload) as receipt:
        receipt.observe({"total_tokens": 1})
    assert budget.summary()["charged"] == units
    with model_attempt(budget, payload) as receipt:
        receipt.observe({"total_tokens": 10, "prompt_tokens": 400, "completion_tokens": 500})
        receipt.observe({"total_tokens": 20})
    assert budget.summary()["charged"] == units + 900
    assert budget.summary()["remaining"] == 0 and budget.summary()["overdrawn"] == units + 900 - 1000
    with pytest.raises(BudgetExceeded):
        with model_attempt(budget, payload):
            pytest.fail("overdrawn ledger admitted another attempt")


def test_unknown_cancelled_and_estimated_reports(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path)
    payload = {"max_tokens": 20}
    units = allocation_units(payload)
    with pytest.raises(KeyboardInterrupt):
        with model_attempt(budget, payload):
            raise KeyboardInterrupt
    with model_attempt(budget, payload) as receipt:
        receipt.observe({"total_tokens": 9999}, estimated=True)
        receipt.observe({"total_tokens": True})
    assert budget.summary()["charged"] == 2*units
    assert budget.summary()["unknown_attempts"] == 2


def test_process_crash_keeps_reservation(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, 200)
    code = "from gigaforge.energetics import EnergyBudget; import os; EnergyBudget.from_env().reserve(200); os._exit(73)"
    child = subprocess.run([sys.executable, "-c", code], timeout=15)
    assert child.returncode == 73
    assert budget.summary()["pending_attempts"] == 1
    assert budget.summary()["remaining"] == 0
    with pytest.raises(BudgetExceeded):
        budget.reserve(1)


def test_five_processes_compete_for_two_reservations(monkeypatch, tmp_path):
    budget = configure(monkeypatch, tmp_path, 100)
    code = """from gigaforge.energetics import EnergyBudget
from gigaforge.client.errors import BudgetExceeded
try:
    EnergyBudget.from_env().reserve(50)
except BudgetExceeded:
    raise SystemExit(4)
"""
    procs = [subprocess.Popen([sys.executable, "-c", code]) for _ in range(5)]
    try:
        assert sorted(p.wait(timeout=20) for p in procs) == [0, 0, 4, 4, 4]
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
    assert budget.summary()["charged"] == 100


def test_frame_only_exposes_bounded_aggregate(monkeypatch, tmp_path):
    from gigaforge.cognitive_body import workflow_frame
    budget = configure(monkeypatch, tmp_path)
    budget.reserve(200)
    frame = workflow_frame(phase="code", node="act", actor_role="agent", task_remaining=50,
                           phase_remaining={"tokens": 40, "calls": 2}, attempt=0, contract_unmet=0)
    energy = json.loads(frame.text.splitlines()[1])["shared_energy"]
    assert energy == {"units": "local_allocation_not_billing", **budget.summary()}
    assert str(budget.path) not in frame.text and budget.identity not in frame.text
    assert json.loads(frame.text.splitlines()[1])["tokens_remaining_before_request"]["task"] == 50
