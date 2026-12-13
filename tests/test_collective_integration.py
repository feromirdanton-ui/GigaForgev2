import asyncio
import json
import subprocess
import threading
from pathlib import Path

import pytest

from gigaforge.collective import Blackboard
from gigaforge.agents.context_compiler import ReadRangeTool, SearchContextTool
from gigaforge.agents.react_tools import ReadFileTool
from test_forgefusion_integration import frames, scripted
from test_merge_agent_layer import _react_ctx, _react_runner, _task_state


def git(root, *args):
    return subprocess.run(['git','-C',str(root),*args], check=True, capture_output=True, text=True).stdout


@pytest.mark.parametrize('mode', ['active','shadow','off'])
def test_actual_git_peer_to_react_and_parent(tmp_path, monkeypatch, mode):
    from gigaforge.agents.engine import run_subagents
    from gigaforge.core.agents import SubAgentRunner
    from gigaforge.core.config import CoreConfig
    from gigaforge.core.contracts import SubAgentSpec, RunContext
    monkeypatch.setenv('GIGAFORGE_COLLECTIVE',mode)
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY','active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT','off')
    monkeypatch.setenv('GIGAFORGE_HOMEOSTASIS','off')
    monkeypatch.setenv('GIGAFORGE_NATIVE_CHECKPOINTS','off')
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)
    root = tmp_path/'repo'; root.mkdir()
    (root/'src.py').write_text('def relevant():\n    return "PRIVATE_SOURCE_SENTINEL"\n')
    git(root,'init','-q'); git(root,'add','.'); git(root,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','base')
    ready = threading.Event()
    done = threading.Event()
    seen = []
    def child(spec, ctx):
        assert 'private_parent' not in ctx.extras
        ws = Path(ctx.extras['worktree'])
        react = _react_ctx(ws); react.collective = ctx.collective
        if spec.name == 'one':
            text = asyncio.run(ReadRangeTool().run(json.dumps({'path':'src.py','start':1,'end':2}),ctx=react))
            assert 'PRIVATE_SOURCE_SENTINEL' in text
            ready.set()
            assert done.wait(10)
            return {'ok':True,'tokens':71,'calls':1,'cost_micros':12,'usage_reported':True}
        assert ready.wait(10)
        from gigaforge.agents.langgraph_react import run_react_native_async
        runner = _react_runner([scripted('finish','[]')],[])
        original = runner.client.chat
        async def record(model,messages,**kwargs):
            seen.extend(messages)
            return await original(model,messages,**kwargs)
        runner.client.chat = record
        try:
            result = asyncio.run(run_react_native_async(runner,'inspect relevant',_task_state(),ctx=react))
            assert result.finished and not frames(result.trajectory)
            return {'ok':True,'tokens':89,'calls':1,'cost_micros':15,'usage_reported':True}
        finally:
            done.set()
    runner = SubAgentRunner(child,config=CoreConfig(repo_root=str(root)),max_workers=2)
    parent = RunContext(run_id='parent',extras={'private_parent':'secret'})
    specs = [SubAgentSpec(name=n,goal='inspect',focus_paths=('src.py',),budget_tokens=1000) for n in ('one','two')]
    result = run_subagents(runner,specs,lambda *a:None,parent_ctx=parent,engine='native')
    assert all(r.ok for r in result), [r.error for r in result]
    assert [r.tokens for r in result] == [71,89]
    assert all(r.usage_reported for r in result)
    frame, = frames(seen)
    if mode=='active':
        assert frame['collective']['hints'][0]['path']=='src.py'
        assert frame['collective']['hints'][0]['end']==2
        assert 'PRIVATE_SOURCE_SENTINEL' not in json.dumps(frame)
    else:
        assert 'collective' not in frame
    if mode=='off':
        assert parent.collective is None
    else:
        snap = parent.collective.snapshot(root)
        assert snap['batch_status']['reported_ok']==2
        assert snap['reported_usage'] == {'reported_children':2,'unknown_terminal_children':0,
                                          'allocated_tokens':2000,'reported_tokens':160,
                                          'reported_calls':2,'reported_cost_micros':27}
        assert snap['hints'][0]['start']==1
        (root/'src.py').write_text('changed')
        assert not parent.collective.snapshot(root)['hints']
    assert not any(Path(r.worktree).exists() for r in result)


def test_host_tools_publish_only_returned_ranges(tmp_path):
    (tmp_path/'src.py').write_text('def interesting():\n    return 42\n')
    (tmp_path/'other.py').write_text('def interesting():\n    return 0\n')
    b = Blackboard('active',['src.py'],2); b.start(0); b.start(1)
    ctx = _react_ctx(tmp_path); ctx.collective = b.endpoint(0)
    assert 'return 42' in asyncio.run(ReadFileTool().run('src.py',ctx=ctx))
    assert 'return 0' in asyncio.run(ReadFileTool().run('other.py',ctx=ctx))
    assert 'interesting' in asyncio.run(SearchContextTool().run('interesting',ctx=ctx))
    hints = b.endpoint(1).snapshot(tmp_path)['hints']
    assert hints and all(h['path']=='src.py' for h in hints)
    assert all('text' not in h for h in hints)


def test_workflow_frames_are_fresh(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from test_truncated_patch_completion import _pipeline,_context
    import hashlib
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY','active')
    (tmp_path/'src.py').write_text('x\n')
    b=Blackboard('active',['src.py'],2); b.start(0); b.start(1)
    b.endpoint(0).publish_range('src.py',1,1,hashlib.sha256(b'x\n').hexdigest())
    pipe=_pipeline([SimpleNamespace(content='first',finish_reason='stop'),SimpleNamespace(content='second',finish_reason='stop')])
    pipe.config=SimpleNamespace(repo_root=str(tmp_path))
    ctx=_context(); ctx.collective=b.endpoint(1)
    # Exercise the actual outgoing-message builder, not a second representation.
    a=pipe._body_messages('code',[{'role':'user','content':'task'}],ctx,attempt=1)
    (tmp_path/'src.py').write_text('changed')
    c=pipe._body_messages('code',[{'role':'user','content':'task'}],ctx,attempt=2)
    assert frames(a)[0]['collective']['hints']
    assert not frames(c)[0]['collective']['hints']


def test_child_usage_roundtrip_parent_accounting_and_unknown():
    from gigaforge.core.agents import SubAgentRunner, SubAgentHandle
    from gigaforge.core.contracts import SubAgentSpec
    from gigaforge.core.pipeline_helpers import _account_child_usage
    from gigaforge.core.state import TaskState
    from gigaforge.agents.langgraph_subagents import _carry, _to_result
    runner = SubAgentRunner(lambda *args: None)
    handle = SubAgentHandle(0, SubAgentSpec('child','fix'))
    child = runner._normalise_result(handle, {'ok':True, 'diff':'patch',
        'tokens':100,'calls':3,'cost_micros':25,'usage_reported':True,
        'phase_usages': {'code': {'prompt_tokens':50,'completion_tokens':20,'total_tokens':70,'calls':2}},
        'phase_cost_micros':{'code':20}}, None)
    restored = _to_result(_carry(child), as_object=True)
    assert restored.diff == 'patch' and restored.usage_reported
    state = TaskState(run_id='parent',goal='test')
    state.record_phase_usage('code', {'prompt_tokens':4,'completion_tokens':6,'total_tokens':10,'calls':1,'cost_micros':3})
    r = _account_child_usage(state, restored)
    assert r['usage_reported']
    assert state.total_tokens() == 110 and state.total_calls() == 4
    assert state.cost_micros == 28 and state.phase_cost_micros == {'code':23,'subagents':5}
    # A missing report is not equivalent to a known zero.
    unknown = runner._normalise_result(handle, {'ok':False,'error':'crash','tokens':True}, None)
    assert not _account_child_usage(state, unknown)['usage_reported']
    assert state.total_tokens() == 110


def test_usage_phase_totals_preserved_when_top_level_is_smaller():
    from gigaforge.core.pipeline_helpers import _account_child_usage
    from gigaforge.core.state import TaskState
    state = TaskState(run_id='r',goal='x')
    r = _account_child_usage(state, {'usage_reported':True, 'tokens':1,'calls':1,'cost_micros':0,
        'phase_usages':{'code':{'prompt_tokens':8,'completion_tokens':2,'total_tokens':10,'calls':2}},
        'phase_cost_micros':{'code':9}})
    assert r['tokens']==10 and r['calls']==2 and r['cost_micros']==9
    assert state.total_tokens()==10 and state.total_calls()==2 and state.cost_micros==9


def test_failed_create_does_not_remove_existing_owned_worktree(tmp_path, monkeypatch):
    from gigaforge.core.agents import SubAgentRunner, WorktreeManager
    from gigaforge.core.config import CoreConfig
    from gigaforge.core.contracts import SubAgentSpec, RunContext
    monkeypatch.setenv('GIGAFORGE_COLLECTIVE','active')
    root = tmp_path/'repo'; root.mkdir()
    (root/'src.py').write_text('x\n')
    git(root,'init','-q'); git(root,'add','.'); git(root,'-c','user.name=test','-c','user.email=test@example.invalid','commit','-qm','base')
    manager=WorktreeManager(str(root)); prior=manager.create('child')
    try:
        runner=SubAgentRunner(lambda *a: {'ok':True},config=CoreConfig(repo_root=str(root)),worktrees=manager)
        parent=RunContext(run_id='p')
        result=runner.spawn([SubAgentSpec('child','x',focus_paths=('src.py',))],parent_ctx=parent,cleanup=True)
        assert not result[0].ok and Path(prior.path).exists()
        assert not runner.spawn_one(SubAgentSpec('child','x')).ok and Path(prior.path).exists()
    finally:
        manager.remove('child')


def test_production_child_pipeline_forwards_report_and_endpoint(tmp_path, monkeypatch):
    from types import SimpleNamespace
    import gigaforge.core.pipeline as mod
    from gigaforge.core.config import CoreConfig
    from gigaforge.core.contracts import RunContext, SubAgentSpec
    original = mod.TaskPipeline
    endpoint = Blackboard('active',['src.py'],1).endpoint(0)
    observed = {}
    class Child:
        def __init__(self, **kwargs):
            observed['config'] = kwargs['config']
        def run(self, *args, **kwargs):
            assert self._collective_endpoint is endpoint
            assert self._cognitive_actor_role == 'subagent'
            assert kwargs['budget_tokens'] == 100
            return mod.PipelineResult(accepted=False, tokens=45, calls=1, cost_micros=6,
                                      phase_usages={'code':{'prompt_tokens':30,'completion_tokens':15,'total_tokens':45,'calls':1}},
                                      phase_cost_micros={'code':6}, error='rejected by tests')
        def close(self):
            observed['closed'] = True
    monkeypatch.setattr(mod,'TaskPipeline',Child)
    parent = SimpleNamespace(config=CoreConfig(repo_root=str(tmp_path)),firewall=None,test_runner=None,
                             client=None,store=None,router=None,cache=None,metrics=None,checkpoints=None,
                             clock=None,_child_goal=lambda spec:spec.goal)
    ctx = RunContext(run_id='p',collective=endpoint,extras={'worktree':str(tmp_path)})
    result = original._subagent_body(parent,SubAgentSpec('child','fix',budget_tokens=100),ctx)
    assert result['ok'] is False and result['usage_reported']
    assert result['tokens']==45 and result['calls']==1 and result['cost_micros']==6
    assert result['phase_usages']['code']['total_tokens']==45
    assert observed['closed']
