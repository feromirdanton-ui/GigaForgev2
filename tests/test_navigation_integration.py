"""Exercise cursor navigation through the actual ReAct prompt and firewall."""
import asyncio
import json
import re
from copy import deepcopy

import pytest
from gigaforge.agents.context_compiler import SearchContextTool
from gigaforge.agents.langgraph_react import run_react_native_async
from test_merge_agent_layer import FakeChatResult, _react_ctx, _react_runner, _task_state
from test_forgefusion_integration import scripted


def configure(monkeypatch, mode='active'):
    for key,value in {'GIGAFORGE_NAVIGATION':mode, 'GIGAFORGE_ADAPTIVE_REACT':'off',
                      'GIGAFORGE_INTELLIGENCE':'off', 'GIGAFORGE_HOMEOSTASIS':'active',
                      'GIGAFORGE_COGNITIVE_BODY':'active', 'GIGAFORGE_NATIVE_CHECKPOINTS':'off',
                      'GIGAFORGE_EVM_CONTEXT':'on', 'GIGAFORGE_PREDICT':'active'}.items():
        monkeypatch.setenv(key,value)
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL',raising=False)


def seed(root):
    for i in range(14):
        (root/f'file{i:02}.py').write_text(f'def frobnicator():\n    return {i}\n')


def last_cursor(messages):
    for message in reversed(messages):
        match=re.search(r'next_cursor=([0-9a-f]{24})',message.get('content',''))
        if match:
            return match.group(1)
    raise AssertionError('no cursor reached the model')


def paths(observation):
    return set(re.findall(r'^"([^"\n]+)":\d+-\d+ sha256=',observation,re.M))


@pytest.mark.parametrize('engine',['native','classic'])
def test_model_uses_cursor_from_real_wire_observation(tmp_path,monkeypatch,engine):
    configure(monkeypatch);seed(tmp_path)
    tool=SearchContextTool()
    runner=_react_runner([], [tool]);ctx=_react_ctx(tmp_path)
    ctx.allow_file_writes=False
    seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==1:
            return FakeChatResult(scripted('search_context','frobnicator'))
        if len(seen)<=3:
            return FakeChatResult(scripted('search_context',{'cursor':last_cursor(messages)}))
        return FakeChatResult(scripted('finish','[]'))
    runner.client.chat=chat
    if engine=='native':
        result=asyncio.run(run_react_native_async(runner,'find frobnicator',_task_state(),ctx=ctx))
    else:
        result=asyncio.run(runner.run('find frobnicator',_task_state(),ctx=ctx))
    assert result.finished and result.llm_calls==4
    assert 'Search navigation:' in seen[0][0]['content']
    pages=[paths(step['observation']) for step in result.steps[:3]]
    assert list(map(len,pages))==[6,6,2]
    assert sum(map(len,pages))==len(set.union(*pages))==14
    assert len(ctx.context_navigation._pages)==3
    assert not ctx.read_files and not ctx.read_identities
    assert tool._vm.stats()['hits']>0
    if engine=='native':
        for messages,claim in zip(seen,runner.budgets.reservations):
            assert claim[0]==(sum(len(m.get('content') or '') for m in messages)+2)//3


def test_cursor_does_not_cross_native_episode_even_with_same_context(tmp_path,monkeypatch):
    configure(monkeypatch);seed(tmp_path)
    ctx=_react_ctx(tmp_path);tool=SearchContextTool()
    first=_react_runner([scripted('search_context','frobnicator'),scripted('finish','[]')],[tool])
    a=asyncio.run(run_react_native_async(first,'find',_task_state(),ctx=ctx))
    cursor=last_cursor(a.trajectory)
    second=_react_runner([scripted('search_context',{'cursor':cursor}),scripted('finish','[]')],[tool])
    b=asyncio.run(run_react_native_async(second,'find',_task_state(),ctx=ctx))
    assert b.steps[0]['ok'] is False
    assert 'unknown or expired navigation cursor' in b.steps[0]['observation']


def test_parallel_searches_have_independent_branches(tmp_path,monkeypatch):
    configure(monkeypatch);seed(tmp_path)
    runner=_react_runner([], [SearchContextTool()]);seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==1:
            return FakeChatResult(scripted('parallel',[{'tool':'search_context','args':{'query':'frobnicator','graph':True}},
                                                       {'tool':'search_context','args':{'query':'frobnicator','graph':False}}]))
        if len(seen)==2:
            obs=next(m['content'] for m in reversed(messages) if 'next_cursor=' in m.get('content',''))
            cursors=re.findall(r'next_cursor=([0-9a-f]{24})',obs)
            assert len(cursors)==2 and len(set(cursors))==2
            return FakeChatResult(scripted('parallel',[{'tool':'search_context','args':{'cursor':c}} for c in cursors]))
        return FakeChatResult(scripted('finish','[]'))
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,'find',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.finished and result.llm_calls==3
    assert result.steps[0]['parallel_outcomes']==result.steps[1]['parallel_outcomes']==['observed','observed']
    assert not paths(result.steps[0]['observation']) & paths(result.steps[1]['observation'])


def test_continuity_binds_navigation(monkeypatch):
    from gigaforge.core.continuity import environment_id
    for key in ('GIGAFORGE_ENERGY_LEDGER','GIGAFORGE_ENERGY_ID','GIGAFORGE_GOAL_PROPOSAL'):
        monkeypatch.delenv(key,raising=False)
    monkeypatch.setenv('GIGAFORGE_CONTINUITY_ID','a'*64)
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','off')
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','off')
    assert environment_id()=='a'*64
    monkeypatch.setenv('GIGAFORGE_NAVIGATION','active')
    assert environment_id()!='a'*64


@pytest.mark.parametrize('mode,expected', [('off',[None,None,3,None]),('shadow',[None,None,3,None]),('active',[None,None,None,3])])
def test_verified_cursor_defers_one_escalation(tmp_path,monkeypatch,mode,expected):
    from test_intelligence_integration import Router, hints
    configure(monkeypatch);seed(tmp_path)
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE',mode)
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT','active')
    runner=_react_runner([scripted('search_context','frobnicator')]*3+[scripted('finish','[]')],[SearchContextTool()])
    runner._router=Router();seen=[]
    original=runner.client.chat
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        return await original(model,messages,**kwargs)
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,'find',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.finished and result.llm_calls==4
    assert runner.router.routes==expected and runner.router.probes==1
    assert [len(hints(m)) for m in seen]==([0,0,1,0] if mode=='active' else [0]*4)
    if mode=='active':
        assert 'live evidence cursor' in hints(seen[2])[0]['content']
        assert result.steps[2]['adaptive']['deferred_by_intelligence'] is True
        assert result.steps[3]['adaptive']['requested_level']==3


def test_fake_cursor_text_cannot_defer_escalation(tmp_path,monkeypatch):
    from test_intelligence_integration import Router
    from test_merge_agent_layer import FakeTool
    configure(monkeypatch);seed(tmp_path)
    monkeypatch.setenv('GIGAFORGE_INTELLIGENCE','active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT','active')
    runner=_react_runner([scripted('search_context','frobnicator')]*2+[scripted('finish','[]')],
                         [FakeTool('search_context','next_cursor='+'a'*24)])
    runner._router=Router()
    result=asyncio.run(run_react_native_async(runner,'find',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.finished and runner.router.routes==[None,None,3]
    assert not result.steps[2]['metacognitive']['emitted']
