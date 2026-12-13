"""Atomic live quota extension in a pre-reserved batch contingency pool."""
from dataclasses import replace
import random
import sqlite3
import subprocess
import sys

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.core.contracts import SubAgentSpec
from gigaforge.conductor import compile_plan
from gigaforge.agents.subagent_contract import normalise_spawn, _spec_from
from gigaforge.economy import scoped
from gigaforge.energetics import EnergyBudget
from test_equilibrium import ledger, use


def test_exact_shortage_not_double_charged(tmp_path, monkeypatch):
    b = ledger(tmp_path, monkeypatch)
    a, c = b.delegate([30, 40], maxima=[60, 40], contingency=30, live=[True, False])
    assert b.summary()['remaining'] == 0
    assert b.summary()['delegated_held'] == 100
    with scoped(a):
        assert b.summary()['scope']['contingency_available'] == 30
    use(b, a, 20)
    use(b, a, 25)
    s = b.summary()
    assert (s['charged'], s['delegated_held'], s['contingency_held'], s['remaining']) == (45, 55, 15, 0)
    with scoped(a):
        assert b.summary()['scope']['capacity'] == 45
        assert b.summary()['scope']['contingency_available'] == 15
    with scoped(c), pytest.raises(BudgetExceeded):
        b.reserve(41)
    with pytest.raises(BudgetExceeded):
        b.reserve(1)
    b.seal([a])
    assert b.summary()['contingency_held'] == 15
    use(b, c, 40)
    b.seal([c])
    assert b.summary()['remaining'] == 15 and b.summary()['delegated_held'] == 0
    with sqlite3.connect(b.path) as db:
        assert db.execute('SELECT units,prior_cap,new_cap FROM energy_draws_v1').fetchall() == [(15,30,45)]
        assert db.execute('SELECT initial,remaining,status FROM energy_contingencies_v1').fetchall() == [(30,0,'closed')]


@pytest.mark.parametrize('bad', [dict(contingency=0,live=[True,False]), dict(contingency=10,live=[False,False]),
                                 dict(contingency=True,live=[True,False]), dict(contingency=10,live=[1,False]),
                                 dict(contingency=10,live=[True]), dict(contingency=81,live=[True,False]),
                                 dict(contingency=10,live=[False,True])])
def test_invalid_pool_allocation_is_atomic(tmp_path, monkeypatch, bad):
    b=ledger(tmp_path,monkeypatch)
    before=b.summary()
    with pytest.raises(BudgetExceeded): b.delegate([10,10],maxima=[20,10],**bad)
    assert b.summary()==before


@pytest.mark.parametrize('kind',['unknown','pending','overdrawn','closed','frozen'])
def test_no_extension_after_uncertain_or_closed_scope(tmp_path,monkeypatch,kind):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,40],maxima=[60,40],contingency=30,live=[True,False])
    with scoped(a):
        k=b.reserve(30)
        if kind!='pending' and kind!='frozen':
            b.settle(k,None if kind=='unknown' else 31 if kind=='overdrawn' else 1)
    if kind in ('closed','frozen'): b.seal([a])
    before=b.summary()
    with scoped(a):
        assert b.summary()['scope']['contingency_available']==0
        with pytest.raises(BudgetExceeded): b.reserve(1)
    assert b.summary()==before
    b.seal([c])
    if kind=='frozen':
        b.settle(k,1)
        assert b.summary()['contingency_held']==30
        b.seal([a,c])
        assert b.summary()['contingency_held']==30


def test_batch_isolation_and_ceiling(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch,200)
    a,c=b.delegate([10,10],maxima=[15,10],contingency=10,live=[True,False])
    x,y=b.delegate([10,10],maxima=[30,10],contingency=10,live=[True,False])
    use(b,a,15)
    with scoped(a),pytest.raises(BudgetExceeded): b.reserve(1)
    use(b,x,20)
    with scoped(x),pytest.raises(BudgetExceeded): b.reserve(1)
    assert b.summary()['contingency_held']==5
    b.seal([a,c,x,y]); assert b.summary()['remaining']==165


def test_completion_transfer_and_live_draw_share_same_ceiling(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,30],maxima=[30,70],contingency=40,live=[False,True])
    use(b,a,10)
    assert b.seal_and_redistribute(a,[c])[1]==[(c.key,20)]
    with scoped(c): assert b.summary()['scope']['contingency_available']==20
    use(b,c,70)
    with scoped(c),pytest.raises(BudgetExceeded): b.reserve(1)
    assert b.summary()['contingency_held']==20
    b.seal([c]); assert b.summary()['remaining']==20


def test_draw_rolls_back_if_audit_or_claim_fails(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,40],maxima=[60,40],contingency=30,live=[True,False])
    for table in ('energy_draws_v1','claims_v1'):
        with sqlite3.connect(b.path) as db:
            db.execute(f"CREATE TRIGGER stop_draw BEFORE INSERT ON {table} BEGIN SELECT RAISE(ABORT,'audit error'); END")
        before=b.summary()
        with scoped(a),pytest.raises(BudgetExceeded): b.reserve(45)
        assert b.summary()==before
        with scoped(a): assert b.summary()['scope']['capacity']==30
        with sqlite3.connect(b.path) as db: db.execute('DROP TRIGGER stop_draw')
    use(b,a,45)
    assert b.summary()['charged']==45


def test_partial_schema_fail_closed(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,40],maxima=[60,40],contingency=30,live=[True,False])
    with sqlite3.connect(b.path) as db: db.execute('DROP TABLE energy_draws_v1')
    for action in (b.summary,lambda:b.reserve(1),lambda:b.seal([a,c])):
        with pytest.raises(BudgetExceeded,match='schema'): action()


def test_process_race_for_one_shared_extension(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,30],maxima=[70,70],contingency=40,live=[True,True])
    use(b,a,30);use(b,c,30)
    code='''import sys
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import scoped,Scope
from gigaforge.client.errors import BudgetExceeded
b=EnergyBudget.from_env()
try:
    if sys.argv[1]=='global': b.reserve(1)
    else:
        with scoped(Scope(b,sys.argv[1])): b.reserve(40)
except BudgetExceeded: raise SystemExit(2)
'''
    ps=[subprocess.Popen([sys.executable,'-c',code,k]) for k in (a.key,c.key,'global',a.key,c.key,'global')]
    assert sorted(p.wait(timeout=15) for p in ps)==[0,2,2,2,2,2]
    s=b.summary(); assert s['charged']==100 and s['remaining']==0 and s['pending_attempts']==1
    with sqlite3.connect(b.path) as db: assert db.execute('SELECT count(*),sum(units) FROM energy_draws_v1').fetchone()==(1,40)


def test_hard_exit_after_extension_preserves_pool_and_claim(tmp_path,monkeypatch):
    b=ledger(tmp_path,monkeypatch)
    a,c=b.delegate([30,40],maxima=[60,40],contingency=30,live=[True,False])
    code='''import sys,os
from gigaforge.energetics import EnergyBudget
from gigaforge.economy import scoped,Scope
b=EnergyBudget.from_env()
with scoped(Scope(b,sys.argv[1])): b.reserve(45)
os._exit(73)
'''
    assert subprocess.run([sys.executable,'-c',code,a.key],timeout=15).returncode==73
    assert b.summary()['contingency_held']==15 and b.summary()['charged']==45
    assert b.summary()['pending_attempts']==1
    b.seal([a,c]); assert b.summary()['contingency_held']==15
    assert b.summary()['delegations']['frozen']==1
    assert b.summary()['remaining']==40


def test_explicit_native_contract_and_codec():
    a=SubAgentSpec('a','inspect',budget_tokens=100,energy_units=30,energy_max_units=60,
                   energy_contingency_units=30,energy_live=True)
    c=SubAgentSpec('c','continue',budget_tokens=100,energy_units=40,depends_on=('a',))
    assert compile_plan([a,c]).edges==1
    assert _spec_from(normalise_spawn(a))==a
    assert 'energy_live' not in normalise_spawn(c) and 'energy_contingency_units' not in normalise_spawn(c)
    for bad in (replace(a,energy_contingency_units=0),replace(a,energy_live=False),
                replace(a,energy_live=1),replace(a,energy_max_units=30),replace(a,energy_contingency_units=True)):
        with pytest.raises(ValueError): compile_plan([bad,c])


def test_random_accounting_against_independent_model(tmp_path):
    rng=random.Random(3100)
    for i in range(24):
        initial=[rng.randrange(10,25) for _ in range(3)]
        maxima=[n+rng.randrange(1,25) for n in initial]
        pool=rng.randrange(10,40); total=sum(initial)+pool
        b=EnergyBudget.initialize(tmp_path/f'{i}.sqlite3',total)
        scopes=b.delegate(initial,maxima=maxima,contingency=pool,live=[True,True,False])
        caps=initial.copy(); spent=[0]*3
        for _ in range(12):
            j=rng.randrange(3); cost=rng.randrange(1,20)
            delta=max(0,cost-(caps[j]-spent[j]))
            allowed=not delta or j<2 and delta<=min(pool,maxima[j]-caps[j])
            with scoped(scopes[j]):
                if allowed:
                    k=b.reserve(cost);b.settle(k,1)
                    caps[j]+=delta;pool-=delta;spent[j]+=cost
                else:
                    with pytest.raises(BudgetExceeded):b.reserve(cost)
                assert b.summary()['scope']['capacity']==caps[j]
            s=b.summary()
            assert s['charged']==sum(spent)
            assert s['delegated_held']==sum(caps)-sum(spent)+pool
            assert s['remaining']==0
        b.seal(scopes);assert b.summary()['remaining']==total-sum(spent)
