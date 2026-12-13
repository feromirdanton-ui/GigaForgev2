"""Live quota extensions through the production native fan-out and HTTP path."""
from dataclasses import replace
import threading

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.core.sync_adapter import await_blocking
from gigaforge.energetics import resource_frame
from test_economy_integration import native, assignment, request
from test_conductor_integration import repo, execute, ok
from test_energetics_integration import configure, expected, response


@pytest.mark.parametrize('demand,required',[(2,2),(3,3),(5,2)])
def test_running_root_and_sibling_guarantee(repo,tmp_path,monkeypatch,demand,required):
    cost=expected(); b=configure(monkeypatch,tmp_path,5*cost)
    calls={'first':0,'next':0}; frames=[]
    def child(s,ctx):
        for _ in range(demand if s.name=='first' else 2):
            frames.append((s.name,resource_frame()))
            try:
                def handler(_):
                    calls[s.name]+=1
                    return response({'total_tokens':1})
                await_blocking(request(handler))
            except BudgetExceeded:break
        return {**ok(calls[s.name]),'ok':calls[s.name]>=(required if s.name=='first' else 2)}
    rows=execute(repo,child,[replace(assignment('first',2*cost),energy_max_units=3*cost,
                       energy_live=True,energy_contingency_units=cost),assignment('next',2*cost,'first')],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert calls=={'first':min(demand,3),'next':2}
    assert rows[0].metrics['energy_quota']['capacity']==min(demand,3)*cost
    assert frames[0][1]['scope']['contingency_available']==cost
    assert frames[0][1]['remaining']==0
    assert b.summary()['charged']==sum(calls.values())*cost and b.summary()['delegated_held']==0


def test_running_agents_compete_for_pool_not_guarantees(repo,tmp_path,monkeypatch):
    cost=expected();b=configure(monkeypatch,tmp_path,3*cost)
    barrier=threading.Barrier(2); counts={}
    def child(s,ctx):
        await_blocking(request(lambda _:response({'total_tokens':1})))
        barrier.wait(10)
        try:
            await_blocking(request(lambda _:response({'total_tokens':1})))
            counts[s.name]=2
        except BudgetExceeded:counts[s.name]=1
        return ok(counts[s.name])
    rows=execute(repo,child,[replace(assignment('a',cost),energy_max_units=2*cost,energy_live=True,energy_contingency_units=cost),
                             replace(assignment('b',cost),energy_max_units=2*cost,energy_live=True)],parallel=True)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert sorted(counts.values())==[1,2]
    assert b.summary()['charged']==3*cost and b.summary()['delegated_held']==0


def test_unknown_response_cannot_trigger_live_draw(repo,tmp_path,monkeypatch):
    cost=expected();b=configure(monkeypatch,tmp_path,3*cost)
    calls=[]
    def child(s,ctx):
        calls.append(s.name)
        await_blocking(request(lambda _:response(None)))
        with pytest.raises(BudgetExceeded):await_blocking(request(lambda _:pytest.fail('must not send')))
        return ok()
    rows=execute(repo,child,[replace(assignment('a',cost),energy_max_units=2*cost,energy_live=True,energy_contingency_units=cost),
                             assignment('b',cost,'a')],parallel=False)
    assert calls==['a'] and not any(r.ok for r in rows)
    assert b.summary()['unknown_attempts']==1 and b.summary()['remaining']==2*cost


def test_transfer_then_live_extension(repo,tmp_path,monkeypatch):
    cost=expected();b=configure(monkeypatch,tmp_path,5*cost)
    def child(s,ctx):
        for _ in range(1 if s.name=='a' else 4):await_blocking(request(lambda _:response({'total_tokens':1})))
        return ok()
    rows=execute(repo,child,[assignment('a',2*cost),replace(assignment('b',2*cost,'a'),energy_max_units=4*cost,
                          energy_live=True,energy_contingency_units=cost)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert rows[0].metrics['energy_redistributed']==[{'recipient':'b','units':cost}]
    assert rows[1].metrics['energy_quota']['capacity']==4*cost
    assert b.summary()['charged']==5*cost and b.summary()['delegated_held']==0


def test_native_react_reports_live_headroom_and_new_capacity(repo,tmp_path,monkeypatch):
    import json
    import httpx
    from pathlib import Path
    from gigaforge.agents.langgraph_react import run_react_native
    from test_merge_agent_layer import _react_ctx, _react_runner, _task_state
    from test_energetics_integration import raw_client
    b=configure(monkeypatch,tmp_path,300_000)
    for key,value in {'GIGAFORGE_COGNITIVE_BODY':'active','GIGAFORGE_ADAPTIVE_REACT':'off',
                      'GIGAFORGE_NATIVE_CHECKPOINTS':'off','GIGAFORGE_HOMEOSTASIS':'off',
                      'GIGAFORGE_INTELLIGENCE':'off'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)
    answer=json.dumps({'thought':'done','action':'finish','action_input':'[]'})
    frames=[]
    def child(s,ctx):
        if s.name=='next':return ok()
        # Exhaust the initial quota with a known local reservation before
        # native ReAct sends its first generation request.
        k=b.reserve(100_000);b.settle(k,1)
        def handler(req):
            data=json.loads(req.content)
            frame,=[json.loads(m['content'].splitlines()[1]) for m in data['messages']
                    if m.get('content','').startswith('[GF_RUNTIME_FRAME v1;')]
            frames.append(frame['shared_energy'])
            return httpx.Response(200,json={'choices':[{'message':{'content':answer}}],
                                           'usage':{'prompt_tokens':10,'completion_tokens':10,'total_tokens':20}})
        runner=_react_runner([answer],[]);runner._client=raw_client(handler)
        try:
            out=run_react_native(runner,'inspect',_task_state(),ctx=_react_ctx(Path(ctx.extras['worktree'])))
            assert out.finished and out.llm_calls==1
        finally:await_blocking(runner.client._http.aclose())
        return ok(21)
    rows=execute(repo,child,[replace(assignment('root',100_000),energy_max_units=200_000,
                               energy_live=True,energy_contingency_units=100_000),
                            assignment('next',100_000,'root')],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert len(frames)==1 and frames[0]['remaining']==0
    assert frames[0]['scope']['remaining']==0 and frames[0]['scope']['contingency_available']==100_000
    assert 100_000 < rows[0].metrics['energy_quota']['capacity'] <= 200_000
    assert rows[0].metrics['energy_quota']['charged']==rows[0].metrics['energy_quota']['capacity']
    assert b.summary()['delegated_held']==0
