"""Durable delegation invariants; no provider credentials or optional packages."""
import os
import sqlite3
import subprocess
import sys
from dataclasses import replace

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.economy import current_scope, scoped
from gigaforge.energetics import EnergyBudget, model_attempt, resource_frame, PATH_ENV, ID_ENV
from gigaforge.conductor import compile_plan
from gigaforge.core.contracts import SubAgentSpec
from gigaforge.agents.subagent_contract import normalise_spawn, _spec_from


def ledger(tmp_path, monkeypatch, cap=100):
    b = EnergyBudget.initialize(tmp_path / 'ledger.sqlite3', cap)
    monkeypatch.setenv(PATH_ENV, str(b.path))
    monkeypatch.setenv(ID_ENV, b.identity)
    return b


def test_escrow_no_double_charge_and_release(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, c = b.delegate([40, 50])
    assert b.summary()['remaining'] == 10
    with scoped(a):
        k = b.reserve(30)
        b.settle(k, 1)
        s = b.summary()
        assert (s['charged'], s['delegated_held'], s['remaining']) == (30, 60, 10)
        assert s['scope']['remaining'] == 10
        with pytest.raises(BudgetExceeded, match='quota'):
            b.reserve(11)
    assert current_scope.get() is None
    with pytest.raises(BudgetExceeded, match='exhausted'):
        b.reserve(11)
    assert b.seal([a])[0]['status'] == 'closed'
    assert b.summary()['remaining'] == 20
    with scoped(c):
        k = b.reserve(50)
        b.settle(k, 1)
    b.seal([c])
    assert b.summary()['charged'] == 80 and b.summary()['remaining'] == 20
    with scoped(a):
        with pytest.raises(BudgetExceeded, match='closed'):
            b.reserve(1)


def test_all_or_nothing_legacy_migration(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    k = b.reserve(20); b.settle(k, 1)
    with pytest.raises(BudgetExceeded):
        b.delegate([40, 41])
    assert 'delegations' not in b.summary()
    scopes = b.delegate([40, 40])
    assert b.summary()['remaining'] == 0
    b.seal(scopes)
    assert b.summary()['remaining'] == 80


@pytest.mark.parametrize('bad', [[], [0], [True], [-1], [1.5], [2**63], [1]*33])
def test_invalid_batch(tmp_path, monkeypatch, bad):
    b = ledger(tmp_path, monkeypatch)
    with pytest.raises(BudgetExceeded):
        b.delegate(bad)
    assert b.summary()['remaining'] == 100


def test_reported_overrun_blocks_reserved_sibling(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, c = b.delegate([40, 60])
    with scoped(a):
        k = b.reserve(30); b.settle(k, 50)
        assert b.summary()['overdrawn'] == 10
        assert b.summary()['scope']['overdrawn'] == 10
    with scoped(c):
        assert resource_frame()['scope']['remaining'] == 0
        with pytest.raises(BudgetExceeded, match='global'):
            b.reserve(1)
    b.seal([a, c])
    assert b.summary()['charged'] == 50
    assert b.summary()['remaining'] == 50


def test_pending_seal_freezes_and_late_report_does_not_reopen(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, = b.delegate([80])
    with scoped(a):
        k = b.reserve(30)
    assert b.seal([a])[0]['status'] == 'frozen'
    assert b.summary()['delegated_held'] == 50
    with scoped(a):
        with pytest.raises(BudgetExceeded):
            b.reserve(1)
        b.settle(k, 5)
    assert b.seal([a])[0]['status'] == 'frozen'
    assert b.summary()['remaining'] == 20


def test_unknown_charge_retained_when_unused_hold_released(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, = b.delegate([90])
    with scoped(a):
        k = b.reserve(35); b.settle(k, None)
    r = b.seal([a])[0]
    assert r['unknown_attempts'] == 1 and r['charged'] == 35
    assert b.summary()['remaining'] == 65


def test_identity_and_nesting(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch, 1000)
    a, = b.delegate([500])
    other = EnergyBudget.initialize(tmp_path/'other.sqlite3', 1000)
    with scoped(a):
        with pytest.raises(BudgetExceeded, match='nested'):
            b.delegate([1])
        with pytest.raises(BudgetExceeded, match='identity'):
            other.reserve(1)
        monkeypatch.delenv(PATH_ENV); monkeypatch.delenv(ID_ENV)
        with pytest.raises(BudgetExceeded, match='identity'):
            with model_attempt(None, {'max_tokens': 10}):
                pytest.fail('must not send')
    assert current_scope.get() is None


def test_partial_schema_refused(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    b.delegate([50])
    with sqlite3.connect(b.path) as db:
        db.execute('DROP TABLE energy_grant_claims_v1')
    with pytest.raises(BudgetExceeded, match='schema'):
        b.reserve(1)


def test_hard_crash_retains_grant_and_claim(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    code = '''import os
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import scoped
b=EnergyBudget.from_env()
a,=b.delegate([80])
with scoped(a):
    b.reserve(30)
    os._exit(73)
'''
    assert subprocess.run([sys.executable, '-c', code], timeout=15).returncode == 73
    s = b.summary()
    assert s['charged'] == 30 and s['delegated_held'] == 50 and s['remaining'] == 20
    assert s['pending_attempts'] == 1 and s['delegations']['open'] == 1
    with pytest.raises(BudgetExceeded): b.reserve(21)


def test_competing_processes_allocate_atomically(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    code = '''from gigaforge.energetics import EnergyBudget
from gigaforge.client.errors import BudgetExceeded
try: EnergyBudget.from_env().delegate([50])
except BudgetExceeded: raise SystemExit(2)
'''
    procs = [subprocess.Popen([sys.executable, '-c', code]) for _ in range(5)]
    assert sorted(p.wait(timeout=15) for p in procs) == [0,0,2,2,2]
    assert b.summary()['delegated_held'] == 100


def test_concurrent_processes_same_scope(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, = b.delegate([40])
    code = '''import sys
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import Scope, scoped
from gigaforge.client.errors import BudgetExceeded
b=EnergyBudget.from_env()
with scoped(Scope(b,sys.argv[1])):
    try: b.settle(b.reserve(20), 1)
    except BudgetExceeded: raise SystemExit(2)
'''
    procs = [subprocess.Popen([sys.executable, '-c', code, a.key]) for _ in range(5)]
    assert sorted(p.wait(timeout=15) for p in procs) == [0,0,2,2,2]
    assert b.seal([a])[0]['charged'] == 40


def test_contract_and_codec():
    a = SubAgentSpec('a', 'inspect', budget_tokens=20, energy_units=30)
    c = replace(a, name='c', energy_units=40)
    assert compile_plan([a,c]).edges == 0
    assert _spec_from(normalise_spawn(a)) == a
    with pytest.raises(ValueError, match='positive quota'):
        compile_plan([a,replace(c, energy_units=0)])
    with pytest.raises(ValueError):
        compile_plan([a,replace(c, energy_units=True)])


def test_global_requests_race_delegation_in_same_transaction_domain(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    code = '''import sys
from gigaforge.energetics import EnergyBudget
from gigaforge.client.errors import BudgetExceeded
b=EnergyBudget.from_env()
try:
    if sys.argv[1]=='grant': b.delegate([50])
    else: b.settle(b.reserve(50), 1)
except BudgetExceeded: raise SystemExit(2)
'''
    procs = [subprocess.Popen([sys.executable, '-c', code, mode]) for mode in ('grant','request')*3]
    assert sorted(p.wait(timeout=15) for p in procs) == [0,0,2,2,2,2]
    s = b.summary()
    assert s['charged'] + s.get('delegated_held',0) == 100
    assert s['remaining'] == 0


def test_random_accounting_against_independent_model(tmp_path, monkeypatch):
    import random
    rng = random.Random(2900)
    for i in range(12):
        b = EnergyBudget.initialize(tmp_path/f'random-{i}.sqlite3',100)
        grants = b.delegate([25, 30, 35])
        caps = [25,30,35]; states = ['open']*3; claims = {}
        def totals():
            spent = [sum(v[1] for v in claims.values() if v[0] == j) for j in range(3)]
            charged = sum(v[1] for v in claims.values())
            held = sum(max(0,caps[j]-spent[j]) for j in range(3) if states[j]!='closed')
            return spent, charged, held
        for _ in range(40):
            kind = rng.choice(['reserve','reserve','settle','seal'])
            j = rng.randrange(3)
            if kind=='reserve':
                slot = rng.choice([None,0,1,2]); amount = rng.randrange(1,21)
                spent, charged, held = totals()
                allowed = (charged+held+amount<=100 if slot is None else
                           states[slot]=='open' and spent[slot]+amount<=caps[slot] and charged+held<=100)
                with scoped(grants[slot] if slot is not None else None):
                    if allowed: claims[b.reserve(amount)] = [slot,amount,'pending']
                    else:
                        with pytest.raises(BudgetExceeded): b.reserve(amount)
            elif kind=='settle':
                pending=[k for k,v in claims.items() if v[2]=='pending']
                if pending:
                    k=rng.choice(pending); actual=rng.choice([None,0,5,50]); b.settle(k,actual)
                    claims[k][1]=max(claims[k][1],actual or 0)
                    claims[k][2]='unknown' if actual is None else 'reported'
            else:
                if states[j]=='open':
                    states[j]='frozen' if any(v[0]==j and v[2]=='pending' for v in claims.values()) else 'closed'
                assert b.seal([grants[j]])[0]['status']==states[j]
            spent,charged,held=totals(); s=b.summary()
            assert (s['charged'],s['delegated_held'],s['remaining'],s['overdrawn'])==(charged,held,max(0,100-charged-held),max(0,charged+held-100))
            assert s['pending_attempts']==sum(v[2]=='pending' for v in claims.values())
            assert s['unknown_attempts']==sum(v[2]=='unknown' for v in claims.values())
