"""Production native fan-out, core worker threads and metered HTTP transport."""
import asyncio
from dataclasses import replace
import threading

import pytest

from gigaforge.client.errors import BudgetExceeded
from gigaforge.economy import current_scope, scoped
from gigaforge.energetics import resource_frame
from gigaforge.core.sync_adapter import await_blocking
from test_conductor_integration import repo, execute, spec, ok
from test_energetics_integration import configure, expected, raw_client, response, MODEL, MESSAGES, CEILING


@pytest.fixture(autouse=True)
def native(monkeypatch):
    monkeypatch.setenv('GIGAFORGE_RUNTIME_PROFILE','native')
    monkeypatch.setenv('GIGAFORGE_REACT_ENGINE','native')


def assignment(name, quota, *deps):
    return replace(spec(name,*deps),energy_units=quota)


async def request(handler):
    c = raw_client(handler)
    try:
        return await c.chat(MODEL,MESSAGES,max_tokens=CEILING)
    finally:
        await c._http.aclose()


def test_two_agent_quota_preserves_sibling(repo,tmp_path,monkeypatch):
    cost = expected(); b = configure(monkeypatch,tmp_path,4*cost)
    calls=[]; frames=[]
    def child(s,ctx):
        frames.append(resource_frame())
        for i in range(4 if s.name=='greedy' else 2):
            try:
                await_blocking(request(lambda _: (calls.append(s.name),response({'total_tokens':10}))[1]))
            except BudgetExceeded:
                break
        return ok()
    rows=execute(repo,child,[assignment('greedy',2*cost),assignment('sibling',2*cost)],parallel=False)
    assert calls==['greedy','greedy','sibling','sibling']
    assert all(r.ok for r in rows)
    assert all(r.metrics['energy_quota']['charged']==2*cost for r in rows)
    assert frames[0]['remaining']==0 and frames[0]['scope']['remaining']==2*cost
    assert b.summary()['charged']==4*cost and b.summary()['delegated_held']==0
    assert current_scope.get() is None


def test_reentrant_sync_and_core_dag_propagate_scope(repo,tmp_path,monkeypatch):
    from gigaforge.core.dag import DagExecutor, CheckpointStore
    from gigaforge.core.contracts import NodeSpec
    from gigaforge.core.config import CoreConfig
    cost=expected(); b=configure(monkeypatch,tmp_path,10*cost)
    calls=[]; errors=[]
    def child(s,ctx):
        if s.name=='sibling': return ok()
        async def nested():
            # This runs on the shared sync loop, then re-enters it.
            return await_blocking(request(lambda _: (calls.append(s.name),response({'total_tokens':1}))[1]))
        def node(_ctx,_inputs):
            try:
                await_blocking(nested())
            except BudgetExceeded:
                errors.append('denied')
            return {}
        store=CheckpointStore(str(tmp_path/'dag.sqlite3'))
        try:
            dag=DagExecutor([NodeSpec('x',node),NodeSpec('y',node)],config=CoreConfig(repo_root=str(repo)),checkpoints=store)
            result=dag.run(parallel=True)
            assert result.ok
        finally: store.close()
        return ok()
    rows=execute(repo,child,[assignment('first',cost),assignment('sibling',cost)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert calls==['first'] and errors==['denied']
    assert b.summary()['charged']==cost


def test_unknown_report_blocks_dependent(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,2*cost)
    called=[]
    def child(s,ctx):
        called.append(s.name)
        await_blocking(request(lambda _:response(None)))
        return {**ok(), 'metrics': {'energy_quota':{'charged':0}}}
    rows=execute(repo,child,[assignment('root',cost),assignment('next',cost,'root')],parallel=False)
    assert called==['root'] and [r.ok for r in rows]==[False,False]
    assert rows[0].metrics['energy_quota']['unknown_attempts']==1
    assert rows[1].metrics['energy_quota']['charged']==0
    assert b.summary()['remaining']==cost


def test_missing_evidence_releases_unused_grant(repo,tmp_path,monkeypatch):
    from test_symbiosis_integration import follow
    cost=expected(); b=configure(monkeypatch,tmp_path,2*cost)
    calls=[]
    def child(s,ctx):
        calls.append(s.name); await_blocking(request(lambda _:response({'total_tokens':1}))); return ok()
    rows=execute(repo,child,[assignment('root',cost),replace(follow(),energy_units=cost)],parallel=False)
    assert calls==['root'] and not rows[1].ok
    assert rows[1].metrics['energy_quota']['status']=='closed'
    assert b.summary()['remaining']==cost


def test_batch_denial_before_worktrees(repo,tmp_path,monkeypatch):
    from gigaforge.core.agents import WorktreeManager
    b=configure(monkeypatch,tmp_path,100)
    manager=WorktreeManager(str(repo))
    monkeypatch.setattr(manager,'create',lambda *a,**k:pytest.fail('must not create'))
    with pytest.raises(BudgetExceeded):
        execute(repo,lambda *a:pytest.fail('must not execute'),[assignment('a',51),assignment('b',50)],manager=manager)
    assert b.summary()['remaining']==100


def test_late_worker_is_sealed(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    entered=threading.Event(); release=threading.Event(); late=[]; denied=[]
    from gigaforge.economy import submit_scoped
    from concurrent.futures import ThreadPoolExecutor
    pool=ThreadPoolExecutor(1)
    try:
        def child(s,ctx):
            if s.name=='root':
                def worker():
                    # No attempt yet; the scope must remain bound in this thread.
                    entered.set(); assert release.wait(5)
                    try: await_blocking(request(lambda _: (late.append('sent'),response({'total_tokens':1}))[1]))
                    except BudgetExceeded: denied.append(True)
                submit_scoped(pool,worker)
                assert entered.wait(5)
            else: release.set()
            return ok()
        rows=execute(repo,child,[assignment('root',cost),assignment('next',cost,'root')],parallel=False)
        assert all(r.ok for r in rows)
    finally:
        release.set();pool.shutdown(wait=True)
    assert denied==[True] and not late and b.summary()['charged']==0


def test_unsupported_reference_and_nested(repo,tmp_path,monkeypatch):
    from gigaforge.agents.engine import run_subagents
    from gigaforge.core.agents import SubAgentRunner
    from gigaforge.core.config import CoreConfig
    b=configure(monkeypatch,tmp_path,100)
    runner=SubAgentRunner(lambda *a:pytest.fail('must not execute'),config=CoreConfig(repo_root=str(repo)))
    specs=[assignment('a',50),assignment('b',50)]
    with pytest.raises(ValueError,match='native production'):
        run_subagents(runner,specs,None,engine='langgraph')
    monkeypatch.setenv('GIGAFORGE_REACT_ENGINE','langgraph')
    with pytest.raises(ValueError,match='native ReAct'):
        runner.spawn(specs)
    a,=b.delegate([50])
    with scoped(a):
        with pytest.raises(ValueError,match='nested'):
            runner.spawn([spec('legacy')])
    b.seal([a])


def test_native_react_observes_own_remaining(repo,tmp_path,monkeypatch):
    import json
    import httpx
    from pathlib import Path
    from gigaforge.energetics import allocation_units
    from gigaforge.agents.langgraph_react import run_react_native
    from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state
    b=configure(monkeypatch,tmp_path,200_000)
    for key,value in {'GIGAFORGE_COGNITIVE_BODY':'active','GIGAFORGE_ADAPTIVE_REACT':'off',
                      'GIGAFORGE_NATIVE_CHECKPOINTS':'off','GIGAFORGE_HOMEOSTASIS':'off',
                      'GIGAFORGE_INTELLIGENCE':'off'}.items():monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)
    answers=[json.dumps({'thought':'inspect','action':'grep','action_input':'x'}),
             json.dumps({'thought':'done','action':'finish','action_input':'[]'})]
    seen=[]
    def child(s,ctx):
        if s.name=='idle':return ok(0)
        def handler(req):
            data=json.loads(req.content)
            frame,=[json.loads(m['content'].splitlines()[1]) for m in data['messages']
                    if m.get('content','').startswith('[GF_RUNTIME_FRAME v1;')]
            seen.append((frame['shared_energy'],allocation_units(data)))
            return httpx.Response(200,json={'choices':[{'message':{'content':answers[len(seen)-1]}}],
                                           'usage':{'prompt_tokens':10,'completion_tokens':10,'total_tokens':20}})
        runner=_react_runner(answers,[FakeTool('grep','found')])
        runner._client=raw_client(handler)
        try:
            out=run_react_native(runner,'find x',_task_state(),ctx=_react_ctx(Path(ctx.extras['worktree'])))
            assert out.finished and out.llm_calls==2
        finally:await_blocking(runner.client._http.aclose())
        return ok(40)
    rows=execute(repo,child,[assignment('active',100_000),assignment('idle',100_000)],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert seen[0][0]['remaining']==0 and seen[0][0]['scope']['remaining']==100_000
    assert seen[1][0]['scope']['charged']==seen[0][1]
    assert seen[1][0]['scope']['remaining']==100_000-seen[0][1]
    assert rows[0].metrics['energy_quota']['charged']==sum(n for _,n in seen)
    assert b.summary()['charged']==sum(n for _,n in seen)


def test_overrun_rejects_success_and_skips_successor(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,3*cost)
    called=[]
    def child(s,ctx):
        called.append(s.name)
        await_blocking(request(lambda _:response({'total_tokens':cost+1})))
        return ok()
    rows=execute(repo,child,[assignment('root',cost),assignment('next',cost,'root')],parallel=False)
    assert called==['root'] and [r.ok for r in rows]==[False,False]
    assert rows[0].metrics['energy_quota']['overdrawn']==1
    assert b.summary()['charged']==cost+1 and b.summary()['delegated_held']==0


def test_parallel_siblings_have_distinct_scopes(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,3*cost)
    barrier=threading.Barrier(2); lock=threading.Lock(); seen={}; calls=[]
    def child(s,ctx):
        with lock: seen[s.name]=current_scope.get().key
        barrier.wait(5)
        await_blocking(request(lambda _: (calls.append(s.name),response({'total_tokens':1}))[1]))
        with pytest.raises(BudgetExceeded):
            await_blocking(request(lambda _:pytest.fail('quota bypass')))
        return ok()
    rows=execute(repo,child,[assignment('a',cost),assignment('b',cost)],parallel=True)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert len(set(seen.values()))==2 and sorted(calls)==['a','b']
    assert b.summary()['charged']==2*cost and b.summary()['remaining']==cost


def test_inflight_request_freezes_scope_and_blocks_successor(repo,tmp_path,monkeypatch):
    cost=expected(); b=configure(monkeypatch,tmp_path,4*cost)
    entered=threading.Event(); release=threading.Event(); calls=[]
    from gigaforge.economy import submit_scoped
    from concurrent.futures import ThreadPoolExecutor
    pool=ThreadPoolExecutor(1); jobs=[]
    try:
        def child(s,ctx):
            assert s.name=='root'
            def handler(_):
                calls.append('root');entered.set();assert release.wait(10)
                return response({'total_tokens':1})
            jobs.append(submit_scoped(pool,lambda:await_blocking(request(handler))))
            assert entered.wait(5)
            return ok()
        rows=execute(repo,child,[assignment('root',2*cost),assignment('next',2*cost,'root')],parallel=False)
        assert [r.ok for r in rows]==[False,False]
        assert rows[0].metrics['energy_quota']['status']=='frozen'
        assert rows[0].metrics['energy_quota']['pending_attempts']==1
        assert b.summary()['delegated_held']==cost
    finally:
        release.set();pool.shutdown(wait=True)
    assert calls==['root'] and jobs[0].result().content=='ok'
    s=b.summary();assert s['pending_attempts']==0 and s['delegations']['frozen']==1
    assert s['delegated_held']==cost and s['charged']==cost
