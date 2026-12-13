"""Evidence contracts are explicit, bounded and do not coerce untrusted shapes."""
from dataclasses import replace
from hashlib import sha256

import pytest

from gigaforge.agents.subagent_contract import _spec_from, normalise_spawn, _spawn_from
from gigaforge.collective import Blackboard, MAX_ENTRIES
from gigaforge.conductor import EvidenceRequirement as Need, compile_plan, evidence_requirements
from gigaforge.core.contracts import SubAgentSpec


def specs():
    a = SubAgentSpec('a', 'inspect', focus_paths=('src.py',), budget_tokens=100)
    b = SubAgentSpec('b', 'use', focus_paths=('src.py',), budget_tokens=100,
                     depends_on=('a',), requires_evidence=(Need('a', 'src.py', 2, 3),))
    return a, b


def test_bound_contract_codec_and_legacy():
    a, b = specs()
    plan = compile_plan([b, a])
    assert plan.evidence == (((1, b.requires_evidence[0]),), ())
    assert _spec_from(normalise_spawn(b)) == b
    assert _spec_from(normalise_spawn(a)) == a
    with pytest.raises(ValueError, match='native production'):
        _spawn_from(normalise_spawn(b))


@pytest.mark.parametrize('bad', [None, False, 'a', {}, [None], [{'producer':'a','path':'src.py','start':1}],
                                  [{'producer':'a','path':'src.py','start':1,'end':2,'sha256':'x'}]])
def test_malformed_contract(bad):
    with pytest.raises(ValueError):
        evidence_requirements({'requires_evidence': bad})


@pytest.mark.parametrize('args', [('','src.py',1,1),('a','../src.py',1,1),('a','.env',1,1),
                                  ('a','token.txt',1,1),('a','src.py',True,2),('a','src.py',2,1),
                                  ('a','src.py',1,201),('a','src.py',1,2.0)])
def test_invalid_addresses(args):
    with pytest.raises(ValueError):
        Need(*args)


@pytest.mark.parametrize('kind', ['missing-edge','wrong-source','producer-scope','consumer-scope','duplicate','too-many','too-many-paths'])
def test_plan_rejects_unsatisfied_declarations(kind):
    a,b = specs()
    if kind=='missing-edge': b=replace(b, depends_on=())
    if kind=='wrong-source': b=replace(b, requires_evidence=(Need('b','src.py',1,1),))
    if kind=='producer-scope': a=replace(a, focus_paths=())
    if kind=='consumer-scope': b=replace(b, focus_paths=())
    if kind=='duplicate': b=replace(b, requires_evidence=b.requires_evidence*2)
    if kind=='too-many': b=replace(b, requires_evidence=tuple(Need('a','src.py',i,i) for i in range(1,6)))
    if kind=='too-many-paths': a=replace(a, focus_paths=('src.py',)+tuple(f'file{i}.py' for i in range(64)))
    with pytest.raises(ValueError):
        compile_plan([a,b])


def board(tmp_path):
    p=tmp_path/'src.py'; p.write_text('a\nb\nc\nd\n')
    digest=sha256(p.read_bytes()).hexdigest()
    b=Blackboard('active',['src.py'],3,predecessors=(frozenset(),frozenset(),frozenset({0,1})))
    return p,digest,b,((0,Need('a','src.py',2,3)),)


def test_required_range_is_covering_not_fragment_union(tmp_path):
    _,digest,b,req=board(tmp_path)
    b.start(0); b.start(1)
    b.endpoint(0).publish_range('src.py',2,2,digest)
    b.endpoint(0).publish_range('src.py',3,3,digest)
    b.endpoint(1).publish_range('src.py',1,4,digest)
    b.finish(0,True); b.finish(1,True)
    assert b.required_ranges(2,req) is None


def test_successful_cover_and_revalidation(tmp_path):
    p,digest,b,req=board(tmp_path)
    b.start(0); b.start(1)
    for start,end in [(1,4),(2,3)]: b.endpoint(0).publish_range('src.py',start,end,digest)
    assert b.required_ranges(2,req) is None
    b.finish(0,True); b.finish(1,True)
    refs=b.required_ranges(2,req)
    assert refs[0][1].start==2 and refs[0][1].end==3
    assert b.confirm_required(2,req,refs,tmp_path)
    assert b.snapshot(2,tmp_path)['hints'][0]['start']==2
    p.write_text('changed\n')
    assert not b.confirm_required(2,req,refs,tmp_path)
    assert not b.snapshot(2,tmp_path)['hints']


def test_scoped_conflict_and_failed_producer(tmp_path):
    _,digest,b,req=board(tmp_path)
    b.start(0); b.start(1)
    b.endpoint(0).publish_range('src.py',1,4,digest)
    b.endpoint(1).publish_range('src.py',1,4,'0'*64)
    b.finish(0,True); b.finish(1,True)
    assert b.required_ranges(2,req) is None
    _,digest,b,req=board(tmp_path)
    b.start(0); b.endpoint(0).publish_range('src.py',1,4,digest); b.finish(0,False)
    assert b.required_ranges(2,req) is None


def test_saturation_revokes_admission(tmp_path):
    _,digest,b,req=board(tmp_path)
    b.start(0); b.endpoint(0).publish_range('src.py',1,4,digest); b.finish(0,True)
    refs=b.required_ranges(2,req)
    b.start(1)
    for i in range(1,MAX_ENTRIES+1):
        b.endpoint(1).publish_range('src.py',i,i,digest)
    assert b.required_ranges(2,req) is None
    assert not b.confirm_required(2,req,refs,tmp_path)


def test_required_prioritized_over_popular_hints(tmp_path):
    p=tmp_path/'src.py'; p.write_text('x\n'*10)
    digest=sha256(p.read_bytes()).hexdigest()
    b=Blackboard('active',['src.py'],3,predecessors=(frozenset(),frozenset(),frozenset({0,1})))
    for i in (0,1):
        b.start(i)
        for line in range(1,6): b.endpoint(i).publish_range('src.py',line,line,digest)
    b.endpoint(0).publish_range('src.py',9,9,digest)
    b.finish(0,True);b.finish(1,True)
    assert all(h['start']!=9 for h in b.snapshot(2,tmp_path)['hints'])
    req=((0,Need('a','src.py',9,9)),)
    refs=b.required_ranges(2,req)
    assert b.confirm_required(2,req,refs,tmp_path)
    assert b.snapshot(2,tmp_path)['hints'][0]['start']==9


def test_all_required_ranges_are_conjunctive(tmp_path):
    _,digest,b,req=board(tmp_path)
    b.start(0);b.start(1)
    b.endpoint(0).publish_range('src.py',1,4,digest)
    b.finish(0,True);b.finish(1,True)
    assert b.required_ranges(2,req)
    assert b.required_ranges(2,req+((1,Need('b','src.py',1,1)),)) is None
