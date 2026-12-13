"""Elastic completion-bound delegation on the native production path."""
from dataclasses import replace
import threading

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.core.sync_adapter import await_blocking
from gigaforge.energetics import resource_frame
from test_economy_integration import native, assignment, request
from test_conductor_integration import repo, execute, ok
from test_energetics_integration import configure, expected, response


@pytest.mark.parametrize('demand,required', [(1,1),(4,2),(2,2)])
def test_protects_initial_quota_and_reallocates_unused(repo,tmp_path,monkeypatch,demand,required):
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    calls={'first':0,'next':0}; frames={}
    def child(s,ctx):
        frames[s.name]=resource_frame()
        for _ in range(demand if s.name=='first' else 4-required):
            try:
                def handler(_):
                    calls[s.name]+=1
                    return response({'total_tokens':1})
                await_blocking(request(handler))
            except BudgetExceeded: break
        return {**ok(calls[s.name]),'metrics':{'energy_redistributed':'untrusted'}}
    rows=execute(repo,child,[assignment('first',2*cost),
                  replace(assignment('next',2*cost,'first'),energy_max_units=3*cost)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert calls=={'first':required,'next':4-required}
    assert frames['next']['scope']['capacity']==(4-required)*cost
    assert frames['next']['remaining']==0
    assert rows[0].metrics['energy_redistributed']==([{'recipient':'next','units':cost}] if required==1 else [])
    assert 'energy_redistributed' not in rows[1].metrics
    assert b.summary()['charged']==4*cost and b.summary()['delegated_held']==0


def test_priority_and_no_unrelated_transfer(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,6*cost)
    frames={}
    def child(s,ctx):
        frames[s.name]=resource_frame()['scope']['capacity']
        if s.name=='root':
            await_blocking(request(lambda _:response({'total_tokens':1})))
        return ok()
    rows=execute(repo,child,[assignment('root',2*cost),
        replace(assignment('short',cost,'root'),energy_max_units=2*cost),
        replace(assignment('long',cost,'root'),energy_max_units=2*cost),
        assignment('tail',cost,'long'), assignment('other',cost)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert rows[0].metrics['energy_redistributed']==[{'recipient':'long','units':cost}]
    assert frames=={'root':2*cost,'short':cost,'long':2*cost,'tail':cost,'other':cost}
    assert b.summary()['charged']==cost and b.summary()['delegated_held']==0


@pytest.mark.parametrize('kind',['failed','unknown','overdrawn','bad_report'])
def test_failed_donor_does_not_transfer(repo,tmp_path,monkeypatch,kind):
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    called=[]
    def child(s,ctx):
        called.append(s.name)
        await_blocking(request(lambda _:response(None if kind=='unknown' else {'total_tokens':2*cost+1 if kind=='overdrawn' else 1})))
        return {**ok(), 'ok':kind!='failed', 'usage_reported':kind!='bad_report'}
    rows=execute(repo,child,[assignment('root',2*cost),
        replace(assignment('next',2*cost,'root'),energy_max_units=3*cost)],parallel=False)
    assert called==['root'] and [r.ok for r in rows]==[False,False]
    assert not rows[0].metrics.get('energy_redistributed')
    assert rows[1].metrics['energy_quota']['capacity']==2*cost
    assert b.summary()['delegated_held']==0


def test_parallel_predecessors_accumulate_before_successor_starts(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,6*cost)
    barrier=threading.Barrier(2); caps=[]
    def child(s,ctx):
        if s.name!='join':
            barrier.wait(10)
            await_blocking(request(lambda _:response({'total_tokens':1})))
        else:
            caps.append(resource_frame()['scope']['capacity'])
            for _ in range(4): await_blocking(request(lambda _:response({'total_tokens':1})))
        return ok()
    rows=execute(repo,child,[assignment('a',2*cost),assignment('b',2*cost),
        replace(assignment('join',2*cost,'a','b'),energy_max_units=4*cost)],parallel=True)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert caps==[4*cost]
    assert all(r.metrics['energy_redistributed']==[{'recipient':'join','units':cost}] for r in rows[:2])
    assert b.summary()['charged']==6*cost and b.summary()['delegated_held']==0


def test_evidence_requirement_still_blocks_enlarged_grant(repo,tmp_path,monkeypatch):
    from gigaforge.conductor import EvidenceRequirement
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    called=[]
    def child(s,ctx):
        called.append(s.name)
        await_blocking(request(lambda _:response({'total_tokens':1})))
        return ok()
    rows=execute(repo,child,[assignment('root',2*cost),
        replace(assignment('next',2*cost,'root'),energy_max_units=3*cost,
                requires_evidence=(EvidenceRequirement('root','src.py',1,1),))],parallel=False)
    assert called==['root'] and [r.ok for r in rows]==[True,False]
    assert rows[0].metrics['energy_redistributed']==[{'recipient':'next','units':cost}]
    assert rows[1].metrics['energy_quota']['capacity']==3*cost
    assert b.summary()['charged']==cost and b.summary()['delegated_held']==0


def test_pending_donor_never_recycles_after_late_report(repo,tmp_path,monkeypatch):
    from gigaforge.economy import submit_scoped
    from concurrent.futures import ThreadPoolExecutor
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    entered=threading.Event(); release=threading.Event(); jobs=[]
    pool=ThreadPoolExecutor(1)
    try:
        def child(s,ctx):
            assert s.name=='root'
            def handler(_):
                entered.set(); assert release.wait(10)
                return response({'total_tokens':1})
            jobs.append(submit_scoped(pool,lambda:await_blocking(request(handler))))
            assert entered.wait(5)
            return ok()
        rows=execute(repo,child,[assignment('root',2*cost),
            replace(assignment('next',2*cost,'root'),energy_max_units=3*cost)],parallel=False)
        assert [r.ok for r in rows]==[False,False]
        assert rows[0].metrics['energy_quota']['status']=='frozen'
        assert rows[0].metrics['energy_redistributed']==[]
        assert rows[1].metrics['energy_quota']['capacity']==2*cost
        assert b.summary()['delegated_held']==cost
    finally:
        release.set();pool.shutdown(wait=True)
    assert jobs[0].result().content=='ok'
    assert b.summary()['delegated_held']==cost and b.summary()['delegations']['frozen']==1


def test_native_react_frame_uses_enlarged_quota(repo,tmp_path,monkeypatch):
    import json
    import httpx
    from pathlib import Path
    from gigaforge.agents.langgraph_react import run_react_native
    from test_merge_agent_layer import _react_ctx, _react_runner, _task_state
    from test_energetics_integration import raw_client
    b=configure(monkeypatch,tmp_path,200_000)
    for key,value in {'GIGAFORGE_COGNITIVE_BODY':'active','GIGAFORGE_ADAPTIVE_REACT':'off',
                      'GIGAFORGE_NATIVE_CHECKPOINTS':'off','GIGAFORGE_HOMEOSTASIS':'off',
                      'GIGAFORGE_INTELLIGENCE':'off'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)
    answer=json.dumps({'thought':'done','action':'finish','action_input':'[]'})
    frames=[]
    def child(s,ctx):
        if s.name=='root':
            await_blocking(request(lambda _:response({'total_tokens':1})))
            return ok(1)
        def handler(req):
            data=json.loads(req.content)
            frame,=[json.loads(m['content'].splitlines()[1]) for m in data['messages']
                    if m.get('content','').startswith('[GF_RUNTIME_FRAME v1;')]
            frames.append(frame['shared_energy'])
            return httpx.Response(200,json={'choices':[{'message':{'content':answer}}],
                                           'usage':{'prompt_tokens':10,'completion_tokens':10,'total_tokens':20}})
        runner=_react_runner([answer],[]); runner._client=raw_client(handler)
        try:
            out=run_react_native(runner,'inspect',_task_state(),ctx=_react_ctx(Path(ctx.extras['worktree'])))
            assert out.finished and out.llm_calls==1
        finally:await_blocking(runner.client._http.aclose())
        return ok(20)
    rows=execute(repo,child,[assignment('root',100_000),
        replace(assignment('next',100_000,'root'),energy_max_units=200_000)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert len(frames)==1 and frames[0]['remaining']==0
    assert frames[0]['scope']['remaining']==200_000-expected()
    assert frames[0]['scope']['capacity']==rows[1].metrics['energy_quota']['capacity']
