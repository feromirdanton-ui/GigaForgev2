"""Independent exhaustive tree oracle plus actual file observations."""
import itertools
import json
import random
from types import SimpleNamespace

import pytest
from gigaforge import hypothesis as h
from gigaforge.foresight import choose


def probes(masks, costs=None):
    return [SimpleNamespace(present=frozenset(m),cost=c) for m,c in zip(masks,costs or [1]*len(masks))]


def oracle(remaining, ps, depth):
    # Enumerate feasible (worst residual, worst cumulative cost) pairs of
    # complete decision trees, including stopping at any internal node.
    possibilities = {(len(remaining),0)}
    if depth:
        for i,p in enumerate(ps):
            left,right=remaining&p.present,remaining-p.present
            if not left or not right:
                continue
            rest=ps[:i]+ps[i+1:]
            for a,b in itertools.product(oracle(left,rest,depth-1),oracle(right,rest,depth-1)):
                possibilities.add((max(a[0],b[0]),p.cost+max(a[1],b[1])))
    return possibilities


def test_exact_against_independent_tree_enumeration():
    rng=random.Random(2601)
    for _ in range(250):
        ids=set('ABCDEF'[:rng.randint(2,6)])
        ps=probes([{h for h in sorted(ids) if rng.getrandbits(1)} for _ in range(rng.randint(1,6))],None)
        for p in ps:p.cost=rng.randint(1,5)
        depth=rng.randint(1,4);budget=rng.randint(1,12)
        expected=min(x for x in oracle(ids,ps,depth) if x[1]<=budget)
        actual=choose(ids,ps,depth,budget)
        assert ((actual.worst_remaining,actual.worst_cost) if actual else (len(ids),0))==expected
        if actual:
            p=ps[actual.index];rest=ps[:actual.index]+ps[actual.index+1:]
            attainable={(max(a[0],b[0]),p.cost+max(a[1],b[1])) for a,b in itertools.product(oracle(ids&p.present,rest,depth-1),oracle(ids-p.present,rest,depth-1))}
            assert expected in attainable


def matrix(strategy='lookahead',budget=2):
    return {'hypotheses':list('ABCDEF'),'strategy':strategy,'budget':budget,'limit':2,
            'probes':[{'id':'p'+m,'path':m+'.py','literal':'yes','present':list(m)} for m in ['A','AB','AC','BD']]}


def sample(tmp,world):
    for m in ['A','AB','AC','BD']:(tmp/(m+'.py')).write_text('yes' if world in m else 'no')


def execute(tmp,obj):return h.evaluate(tmp,h.parse(json.dumps(obj)))


@pytest.mark.parametrize('world',list('ABCDEF'))
def test_two_step_lookahead_improves_worst_case(tmp_path,world):
    sample(tmp_path,world);m=matrix();r=execute(tmp_path,m)
    assert r['observations'][0]['id']=='pAC'
    assert r['observations'][0]['projected_worst_remaining']==2
    assert r['observations'][0]['projected_worst_cost']==2
    assert world in r['remaining'] and len(r['remaining'])<=2 and r['spent']<=2
    m.pop('budget');m.pop('strategy');old=execute(tmp_path,m)
    assert old['observations'][0]['id']=='pAB'
    assert len(old['remaining'])== (1 if world in 'AB' else 1 if world=='C' else 3)


def test_cost_budget_changes_selection():
    ids=set('ABCDEF');ps=probes(['A','AB','AC','BD'],[1,1,3,3])
    choice=choose(ids,ps,2,2)
    assert choice.index==1 and choice.worst_remaining==4 and choice.worst_cost==1
    assert choose(ids,ps,2,0) is None


def test_unaffordable_never_reads(tmp_path,monkeypatch):
    m=matrix(budget=1)
    for q in m['probes']:q['cost']=2
    monkeypatch.setattr(h,'sample_regular_text',lambda *a,**k:pytest.fail('must not read'))
    r=execute(tmp_path,m)
    assert r['status']=='budget_limit' and r['spent']==0 and r['remaining']==m['hypotheses']


def test_unavailable_consumes_budget_and_never_eliminates(tmp_path):
    sample(tmp_path,'F');(tmp_path/'AC.py').unlink()
    r=execute(tmp_path,matrix())
    assert r['spent']==2 and r['observations'][0]['status']=='unavailable'
    assert r['status']=='incomplete' and 'F' in r['remaining']
    assert 'excluded' not in r['observations'][0]


@pytest.mark.parametrize('key,value',[('budget',True),('budget',0),('budget',65),('strategy','other'),('strategy',[])])
def test_invalid_options(key,value):
    m=matrix();m[key]=value
    with pytest.raises(ValueError):h.parse(json.dumps(m))


@pytest.mark.parametrize('cost',[True,0,17,1.5,'1'])
def test_invalid_cost(cost):
    m=matrix();m['probes'][0]['cost']=cost
    with pytest.raises(ValueError):h.parse(json.dumps(m))


def test_no_silent_budget_or_cost_on_legacy_policy():
    m=matrix('minimax')
    with pytest.raises(ValueError):h.parse(json.dumps(m))
    del m['budget'];m['probes'][0]['cost']=1
    with pytest.raises(ValueError):h.parse(json.dumps(m))


def test_legacy_identity_unchanged():
    m=matrix();m.pop('strategy');m.pop('budget')
    plan=h.parse(json.dumps(m))
    assert plan.identity==h._digest({'version':h.VERSION,'plan':m})
    assert plan.strategy=='minimax'
