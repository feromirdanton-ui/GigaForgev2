"""Use actual production fan-out, Git worktrees and host read_range tool."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gigaforge.agents.context_compiler import ReadRangeTool
from gigaforge.agents.engine import run_subagents
from gigaforge.conductor import EvidenceRequirement as Need
from gigaforge.core.agents import SubAgentRunner, WorktreeManager
from gigaforge.core.config import CoreConfig
from gigaforge.core.contracts import RunContext
from test_conductor_integration import repo, execute, spec, ok, git


def follow(name='next', source='root', start=2, end=2):
    return replace(spec(name,source),requires_evidence=(Need(source,'src.py',start,end),))


def read(ctx, start=1, end=2):
    react=SimpleNamespace(worktree=Path(ctx.extras['worktree']),collective=ctx.collective)
    return asyncio.run(ReadRangeTool().run(json.dumps({'path':'src.py','start':start,'end':end}),ctx=react))


def test_verified_witness_reaches_actual_react_frame(repo,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from test_forgefusion_integration import frames, scripted
    from test_merge_agent_layer import _react_ctx, _react_runner, _task_state
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY','active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT','off')
    monkeypatch.setenv('GIGAFORGE_HOMEOSTASIS','off')
    monkeypatch.setenv('GIGAFORGE_NATIVE_CHECKPOINTS','off')
    captured=[]
    def child(s,ctx):
        if s.name=='root': assert 'returned=1-2' in read(ctx)
        else:
            react=_react_ctx(Path(ctx.extras['worktree'])); react.collective=ctx.collective
            runner=_react_runner([scripted('finish','[]')],[])
            original=runner.client.chat
            async def record(model,messages,**kwargs):
                captured.extend(frames(messages));return await original(model,messages,**kwargs)
            runner.client.chat=record
            assert asyncio.run(run_react_native_async(runner,'inspect relevant',_task_state(),ctx=react)).finished
        return ok()
    rows=execute(repo,child,[follow(),spec('root')],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    witness=rows[0].metrics['conductor_evidence'][0]
    assert witness['producer_slot']==1 and witness['start']==1 and witness['end']==2
    hints=captured[0]['collective']['hints']
    assert hints[0]['sha256']==witness['sha256'] and hints[0]['peer_slots']==[1]
    assert git(repo,'status','--porcelain')==''


@pytest.mark.parametrize('scenario',['none','partial','fake-report','wrong-producer'])
def test_missing_witness_skips_worktree_and_descendants(repo,scenario):
    called=[]; created=[]
    manager=WorktreeManager(str(repo)); original=manager.create
    def create(name,**kw): created.append(name);return original(name,**kw)
    manager.create=create
    def child(s,ctx):
        called.append(s.name)
        if s.name=='root' and scenario=='partial': read(ctx,1,1)
        if s.name=='other' and scenario=='wrong-producer': read(ctx)
        return {**ok(), 'summary':'I read src.py:2', 'metrics':{'conductor_evidence':[{'path':'src.py','start':2,'end':2}]}}
    rows=execute(repo,child,[spec('last','next'),follow(),spec('root'),spec('other')],parallel=False,manager=manager)
    assert called==created==['root','other']
    assert [r.ok for r in rows]==[False,False,True,True]
    assert rows[0].usage_reported and rows[1].usage_reported and rows[1].tokens==0
    assert 'required predecessor evidence missing' in rows[1].error
    assert all('conductor_evidence' not in r.metrics for r in rows)


def test_mutated_predecessor_bytes_not_transferred(repo):
    called=[]
    def child(s,ctx):
        called.append(s.name)
        (Path(ctx.extras['worktree'])/'src.py').write_text('changed\nmore\n')
        read(ctx)
        return ok()
    rows=execute(repo,child,[spec('root'),follow(),spec('last','next')],parallel=False)
    assert called==['root'] and [r.ok for r in rows]==[True,False,False]
    assert 'stale or unavailable' in rows[1].error and rows[1].usage_reported
    assert (repo/'src.py').read_text()=='def relevant():\n    return 42\n'


def test_ancestor_conflict_blocks_even_if_one_matches(repo):
    called=[]
    def child(s,ctx):
        called.append(s.name)
        if s.name=='conflict': (Path(ctx.extras['worktree'])/'src.py').write_text('changed\nmore\n')
        read(ctx)
        return ok()
    b=replace(follow(),depends_on=('root','conflict'))
    rows=execute(repo,child,[spec('root'),spec('conflict'),b],parallel=False)
    assert called==['root','conflict'] and not rows[2].ok
    assert 'conflicting' in rows[2].error


@pytest.mark.parametrize('mode',['off','shadow'])
def test_mode_required_before_callback(repo,monkeypatch,mode):
    monkeypatch.setenv('GIGAFORGE_COLLECTIVE',mode)
    with pytest.raises(ValueError,match='COLLECTIVE=active'):
        execute(repo,lambda *a:pytest.fail('must not execute'),[spec('root'),follow()])


def test_untyped_and_reference_reject_contract_only(repo):
    s=replace(follow(),depends_on=())
    runner=SubAgentRunner(lambda *a:pytest.fail('must not execute'),config=CoreConfig(repo_root=str(repo)))
    with pytest.raises(ValueError,match='native production'):
        run_subagents(runner,[s],None,engine='langgraph')
    with pytest.raises(ValueError,match='typed native'):
        run_subagents(SimpleNamespace(),[s],None,engine='native')
    with pytest.raises(ValueError,match='complete native'):
        runner.spawn_one(s)


def test_parent_moved_but_recipient_pinned(repo):
    def child(s,ctx):
        if s.name=='root':
            read(ctx)
            (repo/'src.py').write_text('parent moved\n')
            git(repo,'add','src.py');git(repo,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','move')
        else: assert (Path(ctx.extras['worktree'])/'src.py').read_text()=='def relevant():\n    return 42\n'
        return ok()
    rows=execute(repo,child,[spec('root'),follow()],parallel=False)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert (repo/'src.py').read_text()=='parent moved\n'


@pytest.mark.parametrize('observed',[True,False])
def test_evidence_admission_precedes_real_transport_reservation(repo,tmp_path,monkeypatch,observed):
    from gigaforge.core.pipeline import TaskPipeline
    from gigaforge.core.contracts import SystemClock
    from test_energetics_integration import configure, expected, raw_client, response, MODEL, MESSAGES, CEILING
    cost=expected(); ledger=configure(monkeypatch,tmp_path,2*cost)
    monkeypatch.setenv('GIGAFORGE_RUNTIME_PROFILE','native')
    monkeypatch.delenv('GIGAFORGE_SUBAGENT_ENGINE',raising=False)
    events=[]
    def child(s,ctx):
        if s.name=='root' and observed: read(ctx)
        def handler(request):
            events.append(s.name)
            return response({'total_tokens':10})
        async def run():
            c=raw_client(handler)
            try:
                assert (await c.chat(MODEL,MESSAGES,max_tokens=CEILING)).content=='ok'
            finally:
                await c._http.aclose()
        asyncio.run(run())
        return ok()
    class Trace:
        def event(self,*a,**kw): pass
    class Metrics:
        trace=Trace()
        def incr(self,*a,**kw): pass
        def observe(self,*a,**kw): pass
    pipe=SimpleNamespace(config=CoreConfig(repo_root=str(repo)),metrics=Metrics(),clock=SystemClock(),_subagent_body=child)
    rows=TaskPipeline.fan_out(pipe,[spec('root'),follow()],parallel=False)
    assert [r.ok for r in rows]==[True,observed]
    assert events==(['root','next'] if observed else ['root'])
    assert ledger.summary()['charged']==cost*(2 if observed else 1)
    assert ledger.summary()['pending_attempts']==0
    assert ledger.summary()['unknown_attempts']==0
