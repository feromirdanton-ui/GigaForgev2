"""Atomic, predeclared redistribution in the existing resource ledger."""
import sqlite3
import subprocess
import sys
from dataclasses import replace

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.economy import scoped
from gigaforge.energetics import EnergyBudget, PATH_ENV, ID_ENV
from gigaforge.core.contracts import SubAgentSpec
from gigaforge.conductor import compile_plan
from gigaforge.agents.subagent_contract import normalise_spawn, _spec_from


def ledger(tmp_path, monkeypatch, cap=100):
    b = EnergyBudget.initialize(tmp_path / 'ledger.sqlite3', cap)
    monkeypatch.setenv(PATH_ENV, str(b.path))
    monkeypatch.setenv(ID_ENV, b.identity)
    return b


def use(b, grant, amount, actual=1):
    with scoped(grant):
        key = b.reserve(amount)
        b.settle(key, actual)


def test_transfer_is_not_a_second_global_charge(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, c, d = b.delegate([50, 25, 25], maxima=[50, 45, 50])
    use(b, a, 15)
    row, moved = b.seal_and_redistribute(a, [c, d])
    assert row['status'] == 'closed' and row['charged'] == 15
    assert moved == [(c.key, 20), (d.key, 15)]
    assert b.summary()['remaining'] == 0
    assert b.summary()['delegated_held'] == 85
    for grant, quota in [(c, 45), (d, 40)]:
        with scoped(grant):
            assert b.summary()['scope']['capacity'] == quota
            with pytest.raises(BudgetExceeded):
                b.reserve(quota + 1)
        use(b, grant, quota)
    assert b.summary()['charged'] == 100
    assert b.seal_and_redistribute(a, [c, d])[1] == []
    with scoped(a), pytest.raises(BudgetExceeded):
        b.reserve(1)
    b.seal([c, d])
    with sqlite3.connect(b.path) as db:
        assert db.execute('SELECT units,prior_cap,new_cap FROM energy_transfers_v1 ORDER BY units').fetchall() == [(15,25,40),(20,25,45)]


def test_ceiling_and_no_external_free_units(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch, 200)
    a, c = b.delegate([40, 30], maxima=[40, 45])
    use(b, a, 10)
    assert b.seal_and_redistribute(a, [c])[1] == [(c.key,15)]
    assert b.summary()['remaining'] == 145
    with scoped(c):
        assert b.summary()['scope']['capacity'] == 45
        with pytest.raises(BudgetExceeded):
            b.reserve(46)
    # The free global units do not enlarge the declared ceiling.
    b.seal([c])


@pytest.mark.parametrize('bad', [[10], [10, 0], [10, True], [10, 9], [10, 2**63], [10, 10.5]])
def test_invalid_maxima_atomic(tmp_path, monkeypatch, bad):
    b = ledger(tmp_path, monkeypatch)
    with pytest.raises(BudgetExceeded):
        b.delegate([10, 10], maxima=bad)
    assert b.summary()['remaining'] == 100
    assert 'delegations' not in b.summary()


@pytest.mark.parametrize('kind', ['pending', 'unknown', 'overdrawn'])
def test_uncertain_or_excessive_donor_cannot_transfer(tmp_path, monkeypatch, kind):
    b = ledger(tmp_path, monkeypatch)
    a, c = b.delegate([50, 50], maxima=[50, 100])
    with scoped(a):
        key = b.reserve(10)
        if kind != 'pending':
            b.settle(key, None if kind == 'unknown' else 51)
    row, moved = b.seal_and_redistribute(a, [c])
    assert moved == []
    assert row['status'] == ('frozen' if kind == 'pending' else 'closed')
    with scoped(c):
        assert b.summary()['scope']['capacity'] == 50
    if kind == 'pending':
        b.settle(key, 1)
        assert b.seal_and_redistribute(a, [c])[1] == []
        assert b.summary()['delegated_held'] == 90


def test_global_insolvency_prevents_transfer(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, c, d = b.delegate([30, 30, 40], maxima=[30, 60, 40])
    use(b, d, 40, 45)
    assert b.summary()['overdrawn'] == 5
    assert b.seal_and_redistribute(a, [c])[1] == []
    with scoped(c):
        assert b.summary()['scope']['capacity'] == 30


@pytest.mark.parametrize('kind', ['different_batch', 'used', 'closed', 'duplicate', 'self', 'scope'])
def test_invalid_transfer_is_atomic(tmp_path, monkeypatch, kind):
    b = ledger(tmp_path, monkeypatch)
    a, c, d = b.delegate([20,20,20], maxima=[20,40,40])
    target = d
    if kind == 'different_batch':
        _, target = b.delegate([10,10], maxima=[10,20])
    elif kind == 'used':
        use(b, target, 1)
    elif kind == 'closed':
        b.seal([target])
    elif kind == 'duplicate':
        target = c
    elif kind == 'self':
        target = a
    before = b.summary()
    with scoped(a if kind == 'scope' else None), pytest.raises(BudgetExceeded):
        b.seal_and_redistribute(a, [c, target])
    assert b.summary() == before
    with scoped(a):
        assert b.summary()['scope']['status'] == 'open'
    with scoped(c):
        assert b.summary()['scope']['capacity'] == 20


def test_partial_redistribution_schema_is_refused(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a,c = b.delegate([50,50],maxima=[50,100])
    with sqlite3.connect(b.path) as db:
        db.execute('DROP TABLE energy_transfers_v1')
    with pytest.raises(BudgetExceeded, match='schema'):
        b.seal_and_redistribute(a,[c])
    assert b.summary()['remaining'] == 0


def test_concurrent_transfer_replay(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a,c = b.delegate([50,50],maxima=[50,100])
    use(b,a,10)
    code = '''import sys
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import Scope
b=EnergyBudget.from_env()
_,m=b.seal_and_redistribute(Scope(b,sys.argv[1]),[Scope(b,sys.argv[2])])
raise SystemExit(0 if m else 2)
'''
    procs=[subprocess.Popen([sys.executable,'-c',code,a.key,c.key]) for _ in range(5)]
    assert sorted(p.wait(timeout=15) for p in procs)==[0,2,2,2,2]
    assert b.summary()['remaining']==0
    with scoped(c): assert b.summary()['scope']['capacity']==90
    with sqlite3.connect(b.path) as db:
        assert db.execute('SELECT count(*),sum(units) FROM energy_transfers_v1').fetchone()==(1,40)


def test_process_crash_after_transfer_preserves_obligations(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a,c=b.delegate([50,50],maxima=[50,100]); use(b,a,10)
    code='''import os,sys
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import Scope
b=EnergyBudget.from_env()
b.seal_and_redistribute(Scope(b,sys.argv[1]),[Scope(b,sys.argv[2])])
os._exit(73)
'''
    assert subprocess.run([sys.executable,'-c',code,a.key,c.key],timeout=15).returncode==73
    assert b.summary()['charged']==10 and b.summary()['delegated_held']==90
    assert b.seal_and_redistribute(a,[c])[1]==[]
    with pytest.raises(BudgetExceeded): b.reserve(1)
    with scoped(c): assert b.summary()['scope']['capacity']==90


def test_elastic_contract_codec_and_legacy():
    a=SubAgentSpec('a','inspect',budget_tokens=100,energy_units=50)
    c=SubAgentSpec('c','continue',budget_tokens=100,energy_units=50,energy_max_units=90,depends_on=('a',))
    assert compile_plan([a,c]).edges==1
    assert _spec_from(normalise_spawn(c))==c
    assert 'energy_max_units' not in normalise_spawn(a)
    for bad in (replace(c,energy_units=0),replace(c,energy_max_units=49),
                replace(c,energy_max_units=True),replace(c,depends_on=())):
        with pytest.raises(ValueError): compile_plan([a,bad])


def test_redistribution_and_external_admission_race(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a,c=b.delegate([50,50],maxima=[50,100]); use(b,a,10)
    code='''import sys
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import Scope
from gigaforge.client.errors import BudgetExceeded
b=EnergyBudget.from_env()
if sys.argv[1]=='transfer':
    _,m=b.seal_and_redistribute(Scope(b,sys.argv[2]),[Scope(b,sys.argv[3])])
    raise SystemExit(0 if m else 2)
try: b.reserve(1)
except BudgetExceeded: raise SystemExit(2)
'''
    procs=[subprocess.Popen([sys.executable,'-c',code,m,a.key,c.key])
           for m in ['ordinary','transfer','ordinary','transfer','ordinary']]
    assert sorted(p.wait(timeout=15) for p in procs)==[0,2,2,2,2]
    assert b.summary()['charged']==10 and b.summary()['delegated_held']==90


def test_audit_failure_rolls_back_both_grants(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a,c=b.delegate([50,50],maxima=[50,100]); use(b,a,10)
    with sqlite3.connect(b.path) as db:
        db.execute("CREATE TRIGGER stop_transfer BEFORE INSERT ON energy_transfers_v1 BEGIN SELECT RAISE(ABORT,'audit error'); END")
    before=b.summary()
    with pytest.raises(BudgetExceeded): b.seal_and_redistribute(a,[c])
    assert b.summary()==before
    with scoped(a): assert b.summary()['scope']['status']=='open'
    with scoped(c): assert b.summary()['scope']['capacity']==50
    with sqlite3.connect(b.path) as db:
        db.execute('DROP TRIGGER stop_transfer')
    assert b.seal_and_redistribute(a,[c])[1]==[(c.key,40)]


def test_chain_transfer_preserves_single_commitment(tmp_path, monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c,d=b.delegate([40,30,30],maxima=[40,60,90])
    use(b,a,10)
    assert b.seal_and_redistribute(a,[c])[1]==[(c.key,30)]
    use(b,c,15)
    assert b.seal_and_redistribute(c,[d])[1]==[(d.key,45)]
    assert b.summary()['charged']==25 and b.summary()['delegated_held']==75
    use(b,d,75); b.seal([d])
    assert b.summary()['charged']==100 and b.summary()['delegated_held']==0


def test_random_transfer_against_independent_accounting(tmp_path, monkeypatch):
    import random
    rng=random.Random(3000)
    for i in range(24):
        initial=[rng.randrange(5,30) for _ in range(4)]
        maxima=[initial[0]]+[n+rng.randrange(1,40) for n in initial[1:]]
        total=sum(initial)+rng.randrange(0,20)
        b=EnergyBudget.initialize(tmp_path/f'random-{i}.sqlite3',total)
        a,*targets=b.delegate(initial,maxima=maxima)
        spent=rng.randrange(1,initial[0]+1)
        use(b,a,spent)
        order=list(range(3)); rng.shuffle(order)
        remainder=initial[0]-spent
        caps=initial[1:].copy(); expected=[]
        for j in order:
            delta=min(remainder,maxima[j+1]-caps[j]); caps[j]+=delta; remainder-=delta
            if delta: expected.append((targets[j].key,delta))
        _,moved=b.seal_and_redistribute(a,[targets[j] for j in order])
        assert moved==expected
        summary=b.summary()
        assert (summary['charged'],summary['delegated_held'],summary['remaining'])==(spent,sum(caps),total-spent-sum(caps))
        for target,quota in zip(targets,caps):
            with scoped(target): assert b.summary()['scope']['capacity']==quota
        b.seal(targets)
