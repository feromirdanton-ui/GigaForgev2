"""Actual shared ReAct nodes, local file cache and scripted provider."""
import asyncio
import json
from copy import deepcopy
from types import SimpleNamespace

import pytest
from test_forgefusion_integration import scripted
from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state


def setup(monkeypatch, mode, adaptive='active'):
    for key, value in {'GIGAFORGE_INTELLIGENCE':mode, 'GIGAFORGE_ADAPTIVE_REACT':adaptive,
                       'GIGAFORGE_HOMEOSTASIS':'off', 'GIGAFORGE_COGNITIVE_BODY':'off',
                       'GIGAFORGE_NATIVE_CHECKPOINTS':'off', 'GIGAFORGE_PREDICT':'off'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)


class Router:
    last_route=None
    def __init__(self): self.routes=[]; self.probes=0
    def decide_level(self,*a,**k):
        self.probes+=1
        return SimpleNamespace(level=3,escalated=True)
    def route(self,phase,level=None):
        self.routes.append(level)
        return 'strong' if level else 'base'


def hints(messages):
    return [m for m in messages if m['content'].startswith('[GF_METACOGNITION v1;')]


def record(runner):
    seen=[]
    original=runner.client.chat
    async def chat(model,messages,**kwargs):
        seen.append((model,deepcopy(messages)))
        return await original(model,messages,**kwargs)
    runner.client.chat=chat
    return seen


@pytest.mark.parametrize('mode,expected', [('off',[None,None,3,None]),('shadow',[None,None,3,None]),('active',[None,None,None,3])])
def test_single_deferral_then_escalation(tmp_path,monkeypatch,mode,expected):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch,mode)
    (tmp_path/'a.py').write_text('x=1\n')
    reader=FakeTool('read_file','x=1\n')
    alternative=FakeTool('search_context','other evidence')
    runner=_react_runner([scripted('read_file','a.py')]*3+[scripted('finish','[]')],[reader,alternative])
    runner._router=Router()
    seen=record(runner)
    events=[]
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path),emit=events.append))
    assert result.finished and result.llm_calls==4 and reader.calls==1 and alternative.calls==0
    assert runner.router.routes==expected and runner.router.probes==1
    assert not hints(result.trajectory)
    assert [len(hints(m)) for _,m in seen]==([0,0,1,0] if mode=='active' else [0]*4)
    assert [s['cached'] for s in result.steps[:3]]==[False,True,True]
    assert len([e for e in events if e['event']=='react.metacognitive'])==(0 if mode=='off' else 4)
    if mode=='active':
        assert result.steps[2]['adaptive']['deferred_by_intelligence'] is True
        assert result.steps[3]['adaptive']['requested_level']==3
    for (_,m),claim in zip(seen,runner.budgets.reservations):
        assert claim[0]==(sum(len(i.get('content') or '') for i in m)+2)//3


def test_repeated_read_without_alternative_keeps_escalation(tmp_path,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch,'active')
    (tmp_path/'a.py').write_text('x=1\n')
    runner=_react_runner([scripted('read_file','a.py')]*2+[scripted('finish','[]')],[FakeTool('read_file','x=1\n')])
    runner._router=Router()
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path)))
    assert runner.router.routes==[None,None,3] and not result.steps[2]['adaptive']['deferred_by_intelligence']


def test_partial_batch_host_feedback(tmp_path,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch,'active',adaptive='off')
    runner=_react_runner([scripted('parallel',json.dumps([{'tool':'grep','args':'x'},{'tool':'read_file','args':'a.py'}])),scripted('finish','[]')],
                         [FakeTool('grep','match'),FakeTool('read_file','ERROR: unavailable')])
    seen=record(runner)
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.steps[0]['parallel_outcomes']==['observed','failed']
    assert result.steps[1]['metacognitive']['reason']=='reuse_partial'
    assert 'Keep successful observations' in hints(seen[1][1])[0]['content']


def test_stale_write_advice_uses_real_receipt(tmp_path,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from gigaforge.agents.react_tools import ReadFileTool,WriteFileTool
    setup(monkeypatch,'active',adaptive='off')
    monkeypatch.setenv('GIGAFORGE_PREDICT','active')
    path=tmp_path/'a.txt';path.write_text('old')
    runner=_react_runner([scripted('read_file','a.txt'),scripted('write_file',json.dumps({'path':'a.txt','content':'replacement'})),scripted('finish','[]')],[ReadFileTool(),WriteFileTool()])
    original=runner.client.chat;seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==2:path.write_text('external change')
        return await original(model,messages,**kwargs)
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path)))
    assert path.read_text()=='external change'
    assert result.steps[1]['prediction']['status']=='blocked'
    assert result.steps[2]['metacognitive']['reason']=='refresh_precondition'
    assert 'fresh target evidence' in hints(seen[2])[0]['content']


def test_optional_advice_context_pressure_restores_probe(tmp_path,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from gigaforge.core.context_window_guard import ContextOverflowError
    setup(monkeypatch,'active')
    (tmp_path/'a.py').write_text('x=1\n')
    runner=_react_runner([scripted('read_file','a.py')]*2+[scripted('finish','[]')],
                         [FakeTool('read_file','x=1\n'),FakeTool('search_context','evidence')])
    runner._router=Router()
    seen=record(runner)
    class Guard:
        def check(self,messages,model):
            if hints(messages): raise ContextOverflowError('optional hint does not fit')
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path),guard=Guard()))
    assert result.finished and len(seen)==3 and not any(hints(m) for _,m in seen)
    assert runner.router.routes==[None,None,None,3] and runner.router.probes==1
    assert result.steps[2]['metacognitive']['reason']=='context_pressure'
    assert not result.steps[2]['metacognitive']['emitted']
    assert not result.steps[2]['adaptive']['deferred_by_intelligence']


def test_ledger_retains_host_advice_and_deferral(tmp_path,monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from gigaforge.harness import Harness
    from gigaforge.harness.ledger import RunLedger
    setup(monkeypatch,'active')
    (tmp_path/'a.py').write_text('x=1\n')
    runner=_react_runner([scripted('read_file','a.py')]*2+[scripted('finish','[]')],
                         [FakeTool('read_file','x=1\n'),FakeTool('grep','evidence')])
    runner._router=Router()
    result=asyncio.run(run_react_native_async(runner,'inspect',_task_state(),ctx=_react_ctx(tmp_path)))
    ledger=RunLedger('test')
    Harness()._record_result(ledger,result)
    calls=[r for r in ledger.steps if r.kind=='llm']
    assert calls[-1].detail['metacognitive']['reason']=='change_observation'
    assert calls[-1].detail['adaptive']['deferred_by_intelligence'] is True
    assert ledger.to_dict()


def test_active_mode_is_bound_to_goal_continuity(monkeypatch):
    from gigaforge.core.continuity import environment_id
    for key in ('GIGAFORGE_ENERGY_LEDGER','GIGAFORGE_ENERGY_ID','GIGAFORGE_GOAL_PROPOSAL'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv('GIGAFORGE_CONTINUITY_ID','a'*64)
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','off')
    assert environment_id()=='a'*64
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','shadow')
    shadow=environment_id()
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','active')
    assert environment_id() not in (shadow,'a'*64)
