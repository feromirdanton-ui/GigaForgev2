from __future__ import annotations

import asyncio
import json
from pathlib import Path
import subprocess
import threading
from types import SimpleNamespace

import pytest

from gigaforge.agents.engine import run_subagents
from gigaforge.core.agents import SubAgentRunner, WorktreeManager
from gigaforge.core.config import CoreConfig, SubAgentConfig
from gigaforge.core.contracts import RunContext, SubAgentSpec, SubAgentResult


def git(root,*args):
    return subprocess.run(['git','-C',str(root),*args],check=True,capture_output=True,text=True).stdout


@pytest.fixture
def repo(tmp_path,monkeypatch):
    monkeypatch.setenv('GIGAFORGE_COLLECTIVE','active')
    root=tmp_path/'repo';root.mkdir()
    (root/'src.py').write_text('def relevant():\n    return 42\n')
    (root/'other.py').write_text('other = 3\n')
    git(root,'init','-q');git(root,'add','.');git(root,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','base')
    return root


def spec(name,*deps,cap=100):
    return SubAgentSpec(name,'inspect',focus_paths=('src.py','other.py'),budget_tokens=cap,depends_on=deps)


def ok(tokens=10):
    return dict(ok=True,tokens=tokens,calls=1,cost_micros=0,usage_reported=True)


def execute(repo, child, specs, *, parent=None, parallel=True, workers=2, manager=None):
    runner=SubAgentRunner(child,config=CoreConfig(repo_root=str(repo)),max_workers=workers,worktrees=manager)
    return run_subagents(runner,specs,lambda *a:None,engine='native',parent_ctx=parent,parallel=parallel)


def test_ready_queue_no_wave_barrier_and_scoped_react(repo,monkeypatch):
    from gigaforge.agents.context_compiler import ReadRangeTool
    from gigaforge.agents.langgraph_react import run_react_native_async
    from test_forgefusion_integration import frames, scripted
    from test_merge_agent_layer import _react_ctx, _react_runner, _task_state
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY','active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT','off')
    monkeypatch.setenv('GIGAFORGE_HOMEOSTASIS','off')
    monkeypatch.setenv('GIGAFORGE_NATIVE_CHECKPOINTS','off')
    slow_started=threading.Event();dependent_finished=threading.Event()
    snapshots=[]
    def child(s,ctx):
        assert 'private_parent' not in ctx.extras
        ws=Path(ctx.extras['worktree'])
        react=_react_ctx(ws);react.collective=ctx.collective
        if s.name=='slow':
            asyncio.run(ReadRangeTool().run(json.dumps({'path':'other.py','start':1,'end':1}),ctx=react))
            slow_started.set()
            assert dependent_finished.wait(15),'dependent was held behind unrelated branch'
        elif s.name=='read':
            assert slow_started.wait(15)
            asyncio.run(ReadRangeTool().run(json.dumps({'path':'src.py','start':1,'end':2}),ctx=react))
            # Worktree writes are not transferred to the dependent.
            (ws/'other.py').write_text('changed by reader\n')
        else:
            try:
                assert (ws/'other.py').read_text()=='other = 3\n'
                runner=_react_runner([scripted('finish','[]')],[])
                original=runner.client.chat
                async def record(model,messages,**kwargs):
                    snapshots.extend(frames(messages));return await original(model,messages,**kwargs)
                runner.client.chat=record
                assert asyncio.run(run_react_native_async(runner,'inspect relevant',_task_state(),ctx=react)).finished
            finally:
                dependent_finished.set()
        return ok()
    parent=RunContext('parent',extras={'private_parent':'secret','budget_tokens':310},state=SimpleNamespace(total_tokens=lambda:10))
    results=execute(repo,child,[spec('dependent','read'),spec('read'),spec('slow')],parent=parent)
    assert [r.name for r in results]==['dependent','read','slow']
    assert all(r.ok for r in results),[r.error for r in results]
    hints=snapshots[0]['collective']['hints']
    assert [h['path'] for h in hints]==['src.py']
    assert hints[0]['peer_slots']==[1]
    assert parent.collective.snapshot(repo)['reported_usage']['reported_tokens']==30
    assert all(not Path(r.worktree).exists() for r in results)
    assert (repo/'other.py').read_text()=='other = 3\n'


def test_transitive_failure_skips_callbacks_and_worktrees(repo):
    called=[]; created=[]
    manager=WorktreeManager(str(repo))
    original=manager.create
    def create(name,**kw): created.append(name);return original(name,**kw)
    manager.create=create
    def child(s,ctx):
        called.append(s.name)
        return {**ok(), 'ok':s.name!='root','error':'failed' if s.name=='root' else ''}
    parent=RunContext('p')
    results=execute(repo,child,[spec('last','middle'),spec('middle','root'),spec('root'),spec('independent')],parent=parent,manager=manager)
    assert set(called)==set(created)=={'root','independent'}
    assert [r.ok for r in results]==[False,False,False,True]
    for r in results[:2]:
        assert r.usage_reported and r.tokens==r.calls==0 and 'prerequisite failed' in r.error
    assert parent.collective.snapshot(repo)['reported_usage']['unknown_terminal_children']==0


@pytest.mark.parametrize('report', [
    {'ok':True}, {'ok':'false','tokens':1,'calls':1,'cost_micros':0,'usage_reported':True},
    {'ok':True,'tokens':101,'calls':1,'cost_micros':0,'usage_reported':True},
    SubAgentResult('imposter',0,True,tokens=1,calls=1,usage_reported=True), 'implicit success',
])
def test_invalid_predecessor_report_blocks_descendants(repo,report):
    called=[]
    def child(s,ctx): called.append(s.name);return report
    results=execute(repo,child,[spec('root'),spec('next','root')],parallel=False)
    assert called==['root'] and not any(r.ok for r in results)
    assert results[0].name=='root' and results[1].usage_reported


@pytest.mark.parametrize('report',[{'ok':True},ok(101)])
def test_parent_budget_uncertainty_closes_future_admission(repo,report):
    called=[]
    def child(s,ctx): called.append(s.name);return report
    parent=RunContext('p',state=SimpleNamespace(total_tokens=lambda:0),extras={'budget_tokens':300})
    results=execute(repo,child,[spec('root'),spec('other'),spec('next','root')],parent=parent,parallel=False)
    assert called==['root'] and all(not r.ok for r in results)
    assert all('admission closed' in r.error for r in results[1:])


def test_cancellation_and_deadline(repo):
    called=[]
    def child(s,ctx): called.append(s.name);ctx.cancellation.cancel('stop');return ok()
    parent=RunContext('p')
    results=execute(repo,child,[spec('root'),spec('next','root'),spec('other')],parent=parent,parallel=False)
    assert called==['root'] and results[0].ok and not any(r.ok for r in results[1:])
    expired=RunContext('expired',deadline=0)
    called.clear()
    results=execute(repo,child,[spec('root'),spec('next','root')],parent=expired)
    assert not called and all(r.usage_reported and r.calls==0 for r in results)


def test_invalid_plan_no_worktree_or_callback(repo):
    manager=WorktreeManager(str(repo))
    def impossible(*a,**kw): pytest.fail('must not execute')
    manager.create=impossible
    parent=RunContext('p',extras={'budget_tokens':199},state=SimpleNamespace(total_tokens=lambda:0))
    with pytest.raises(ValueError,match='remaining parent'):
        execute(repo,impossible,[spec('a'),spec('b','a')],parent=parent,manager=manager)
    with pytest.raises(ValueError,match='cyclic'):
        execute(repo,impossible,[spec('a','b'),spec('b','a')],manager=manager)
    with pytest.raises(ValueError,match='positive bounded'):
        execute(repo,impossible,[spec('a',cap=True),spec('b','a')],manager=manager)


def test_unsupported_backends_and_unisolated_runner(repo):
    runner=SubAgentRunner(lambda *a:pytest.fail('must not execute'),config=CoreConfig(repo_root=str(repo),subagents=SubAgentConfig(use_worktrees=False)))
    specs=[spec('a'),spec('b','a')]
    with pytest.raises(ValueError,match='native production'):
        run_subagents(runner,specs,None,engine='langgraph')
    with pytest.raises(ValueError,match='isolated Git'):
        run_subagents(runner,specs,None,engine='native')
    with pytest.raises(ValueError,match='complete native'):
        runner.spawn_one(specs[1])
    with pytest.raises(ValueError,match='typed native'):
        run_subagents(SimpleNamespace(),specs,None,engine='native')
    # A legacy custom runner can expose the same methods but ignore edges.
    legacy=SimpleNamespace(spawn_one=lambda *a,**kw:pytest.fail('must not execute'),
                           spawn=lambda *a,**kw:pytest.fail('must not execute'))
    with pytest.raises(ValueError,match='typed native'):
        run_subagents(legacy,specs,None,engine='native')


def test_pinned_base_even_if_parent_head_advances(repo):
    base=git(repo,'rev-parse','HEAD').strip()
    observed=[]
    def child(s,ctx):
        ws=Path(ctx.extras['worktree'])
        observed.append(git(ws,'rev-parse','HEAD').strip())
        assert (ws/'src.py').read_text()=='def relevant():\n    return 42\n'
        if s.name=='root':
            (repo/'src.py').write_text('new parent version\n')
            git(repo,'add','src.py');git(repo,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','new head')
        return ok()
    results=execute(repo,child,[spec('root'),spec('next','root')],parallel=False)
    assert all(r.ok for r in results),[r.error for r in results]
    assert observed==[base,base] and git(repo,'rev-parse','HEAD').strip()!=base
    assert (repo/'src.py').read_text()=='new parent version\n'


@pytest.mark.parametrize('dirty',['tracked','untracked','index'])
def test_dirty_base_fails_before_worktree_creation(repo,dirty):
    if dirty=='untracked': (repo/'new.py').write_text('new')
    else:
        (repo/'src.py').write_text('dirty')
        if dirty=='index':git(repo,'add','src.py')
    manager=WorktreeManager(str(repo))
    manager.create=lambda *a,**kw:pytest.fail('must not create')
    with pytest.raises(ValueError,match='clean pinned'):
        execute(repo,lambda *a:pytest.fail('must not execute'),[spec('a'),spec('b','a')],manager=manager)


def test_actual_pipeline_dispatch_and_shared_energy_gate(repo,tmp_path,monkeypatch):
    from gigaforge.core.pipeline import TaskPipeline
    from test_energetics_integration import configure, expected, raw_client, response, MODEL, MESSAGES, CEILING
    cost=expected()
    ledger=configure(monkeypatch,tmp_path,cost)
    monkeypatch.setenv('GIGAFORGE_RUNTIME_PROFILE','native')
    monkeypatch.delenv('GIGAFORGE_SUBAGENT_ENGINE',raising=False)
    events=[]
    def child(s,ctx):
        def handler(request):
            events.append(s.name)
            return response({'total_tokens':10})
        async def run():
            client=raw_client(handler)
            try:
                assert (await client.chat(MODEL,MESSAGES,max_tokens=CEILING)).content=='ok'
            finally:
                await client._http.aclose()
        asyncio.run(run())
        return ok()
    class Trace:
        def event(self,*a,**kw): pass
    class Metrics:
        trace=Trace()
        def incr(self,*a,**kw): pass
        def observe(self,*a,**kw): pass
    from gigaforge.core.contracts import SystemClock
    pipe=SimpleNamespace(config=CoreConfig(repo_root=str(repo)),metrics=Metrics(),clock=SystemClock(),_subagent_body=child)
    rows=TaskPipeline.fan_out(pipe,[spec('root'),spec('next','root'),spec('last','next')],parallel=False)
    assert events==['root'] and [r.ok for r in rows]==[True,False,False]
    assert 'BudgetExceeded' in rows[1].error and 'prerequisite failed' in rows[2].error
    assert ledger.summary()['charged']==cost and ledger.summary()['remaining']==0


def test_diamond_waits_for_both_and_caps_concurrency(repo):
    lock=threading.Lock();started=set();finished=set();active=0;peak=0
    pair=threading.Barrier(2)
    def child(s,ctx):
        nonlocal active,peak
        with lock:
            assert set(s.depends_on)<=finished
            started.add(s.name);active+=1;peak=max(peak,active)
        if s.name in {'b','c'}: pair.wait(10)
        with lock:
            active-=1;finished.add(s.name)
        return ok()
    rows=execute(repo,child,[spec('join','b','c'),spec('c','a'),spec('b','a'),spec('a')],workers=2)
    assert all(r.ok for r in rows),[r.error for r in rows]
    assert peak==2 and started==finished=={'a','b','c','join'}


def test_failed_preexisting_worktree_is_not_removed(repo):
    manager=WorktreeManager(str(repo))
    # Put the owned worktree outside the project so the pinned parent is clean.
    manager.root=str(repo.parent/'worktrees')
    original=manager.create('root',base=manager.head())
    try:
        rows=execute(repo,lambda *a:pytest.fail('must not execute'),[spec('root'),spec('next','root')],manager=manager)
        assert not any(r.ok for r in rows)
        assert rows[0].usage_reported and rows[1].usage_reported
        assert Path(original.path).is_dir()
    finally:
        manager.remove('root')
