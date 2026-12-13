from dataclasses import replace
from types import SimpleNamespace

import pytest

from gigaforge.conductor import compile_plan, dependency_names
from gigaforge.core.contracts import SubAgentSpec, RunContext
from gigaforge.agents.subagent_contract import normalise_spawn, _spec_from


def spec(name, *deps, cap=20):
    return SubAgentSpec(name, 'research', budget_tokens=cap, depends_on=deps)


def test_diamond_and_forward_references():
    plan = compile_plan([spec('d','b','c'), spec('b','a'), spec('c','a'), spec('a')])
    assert plan.prerequisites == (frozenset({1,2}),frozenset({3}),frozenset({3}),frozenset())
    assert plan.ancestors[0] == {1,2,3}
    assert plan.edges == 4 and plan.allocated_tokens == 80
    assert plan.parent_remaining is None


@pytest.mark.parametrize('specs', [
    [spec('a','a'),spec('b')],
    [spec('a','b'),spec('b','a')],
    [spec('a','missing'),spec('b')],
    [spec('a','b','b'),spec('b')],
    [spec('a','a'),spec('a')],
    [spec('a','A'),spec('A')],
    [spec('a','b'),spec('b',cap=0)],
    [spec('a','b'),spec('b',cap=True)],
    [spec('a','b'),spec('b',cap=1.5)],
    [spec('a','b'),spec('b',cap=2**63-1)],
    [spec('a','b'),spec('b'), *[spec(str(i)) for i in range(31)]],
])
def test_invalid_plan(specs):
    with pytest.raises(ValueError):
        compile_plan(specs)


@pytest.mark.parametrize('value', ['a', False, None, [3], [''], ['a'*129], {'a':True}])
def test_invalid_dependency_shape(value):
    with pytest.raises(ValueError):
        dependency_names({'depends_on':value})


def test_parent_cap_and_remaining():
    specs = [spec('a'), spec('b','a')]
    parent = RunContext('parent',extras={'budget_tokens':50},state=SimpleNamespace(total_tokens=lambda:10))
    assert compile_plan(specs,parent).parent_remaining == 40
    with pytest.raises(ValueError,match='remaining parent'):
        compile_plan(specs,parent.child(extras={'budget_tokens':49}))
    with pytest.raises(ValueError,match='usage unavailable'):
        compile_plan(specs,parent.child(state=None))
    with pytest.raises(ValueError,match='invalid parent token usage'):
        compile_plan(specs,parent.child(state=SimpleNamespace(total_tokens=lambda:True)))


def test_plain_plan_unchanged_and_codec():
    assert compile_plan([spec('a',cap=0)]) is None
    a = spec('a','b','c')
    assert _spec_from(normalise_spawn(a)) == a


def test_scope_only_successful_ancestors_and_fresh_ranges(tmp_path):
    import hashlib
    from gigaforge.collective import Blackboard
    path=tmp_path/'src.py';path.write_text('a\nb\nc\n')
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    b=Blackboard('active',['src.py'],4,predecessors=(frozenset(),frozenset({0}),frozenset(),frozenset({0,1})))
    for i in range(3): b.start(i)
    assert b.endpoint(0).publish_range('src.py',1,1,sha)
    assert b.endpoint(1).publish_range('src.py',2,2,sha)
    assert b.endpoint(2).publish_range('src.py',3,3,sha)
    assert not b.endpoint(3).snapshot(tmp_path)['hints']
    b.finish(0,True); b.finish(1,True);b.finish(2,False)
    assert [h['start'] for h in b.endpoint(3).snapshot(tmp_path)['hints']]==[1,2]
    assert [h['start'] for h in b.endpoint(1).snapshot(tmp_path)['hints']]==[1]
    assert not b.endpoint(2).snapshot(tmp_path)['hints']
    assert [h['start'] for h in b.endpoint(None).snapshot(tmp_path)['hints']]==[1,2]
    path.write_text('changed')
    assert not b.endpoint(3).snapshot(tmp_path)['hints']


def test_scoped_conflict_between_ancestors_is_quarantined(tmp_path):
    import hashlib
    from gigaforge.collective import Blackboard
    (tmp_path/'a.py').write_text('x\n')
    sha=hashlib.sha256((tmp_path/'a.py').read_bytes()).hexdigest()
    b=Blackboard('active',['a.py'],4,predecessors=(frozenset(),frozenset(),frozenset({0}),frozenset({0,1})))
    for i in (0,1): b.start(i)
    b.endpoint(0).publish_range('a.py',1,1,sha)
    b.endpoint(1).publish_range('a.py',1,1,'0'*64)
    b.finish(0,True);b.finish(1,True)
    assert b.endpoint(2).snapshot(tmp_path)['hints']
    assert not b.endpoint(3).snapshot(tmp_path)['hints']
    assert b.endpoint(3).snapshot(tmp_path)['conflicting_paths']==1
