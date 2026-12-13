"""Exercise directed navigation through real native and classic ReAct."""
import asyncio
import hashlib
import re
from copy import deepcopy

import pytest
from gigaforge.agents.context_compiler import SearchContextTool, ReadRangeTool
from gigaforge.agents.langgraph_react import run_react_native_async
from test_merge_agent_layer import FakeChatResult, _react_ctx, _react_runner, _task_state
from test_forgefusion_integration import scripted
from test_navigation_integration import configure, last_cursor, paths


@pytest.mark.parametrize('engine',['native','classic'])
def test_model_navigates_from_verified_anchor(tmp_path,monkeypatch,engine):
    configure(monkeypatch)
    anchor=tmp_path/'main.py'
    anchor.write_text('\n'.join(f'import mod{i:02}' for i in range(9))+'\n')
    for i in range(9): (tmp_path/f'mod{i:02}.py').write_text('answer = 17\n')
    (tmp_path/'reverse.py').write_text('import main\nanswer = 99\n')
    (tmp_path/'noise.py').write_text('answer = 2\n')
    tool=SearchContextTool()
    runner=_react_runner([], [tool,ReadRangeTool()]);ctx=_react_ctx(tmp_path)
    ctx.allow_file_writes=False
    seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==1:
            assert 'static Python dependency navigation' in messages[0]['content']
            return FakeChatResult(scripted('read_range',{'path':'main.py','start':1,'end':9}))
        if len(seen)==2:
            obs=next(m['content'] for m in reversed(messages) if 'sha256=' in m.get('content',''))
            digest=re.search(r'sha256=([a-f0-9]{64})',obs).group(1)
            assert digest==hashlib.sha256(anchor.read_bytes()).hexdigest()
            return FakeChatResult(scripted('search_context',{'query':'answer','focus':{'path':'main.py','sha256':digest,'direction':'imports'}}))
        if len(seen)==3:
            return FakeChatResult(scripted('search_context',{'cursor':last_cursor(messages)}))
        return FakeChatResult(scripted('finish','[]'))
    runner.client.chat=chat
    if engine=='native':
        result=asyncio.run(run_react_native_async(runner,'find dependencies',_task_state(),ctx=ctx))
    else:
        result=asyncio.run(runner.run('find dependencies',_task_state(),ctx=ctx))
    assert result.finished and result.llm_calls==4
    first,second=[paths(step['observation']) for step in result.steps[1:3]]
    assert len(first)==6 and len(second)==3 and not first&second
    assert first|second=={f'mod{i:02}.py' for i in range(9)}
    assert not ctx.read_files and not ctx.read_identities
    if engine=='native':
        for messages,claim in zip(seen,runner.budgets.reservations):
            assert claim[0]==(sum(len(m.get('content') or '') for m in messages)+2)//3


def test_stale_focus_is_failed_observation_not_new_cursor(tmp_path,monkeypatch):
    configure(monkeypatch)
    p=tmp_path/'main.py';p.write_text('import helper\n')
    (tmp_path/'helper.py').write_text('answer = 17\n')
    digest=hashlib.sha256(p.read_bytes()).hexdigest()
    runner=_react_runner([], [SearchContextTool()]);ctx=_react_ctx(tmp_path);seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==1:
            return FakeChatResult(scripted('search_context',{'query':'answer','focus':{'path':'main.py','sha256':digest,'direction':'imports'}}))
        if len(seen)==2:
            p.write_text('import other\n')
            return FakeChatResult(scripted('search_context',{'cursor':last_cursor(messages)}))
        return FakeChatResult(scripted('finish','[]'))
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,'find dependencies',_task_state(),ctx=ctx))
    assert result.finished and result.steps[0]['ok'] and not result.steps[1]['ok']
    assert 'fresh observation' in result.steps[1]['observation']
    assert 'next_cursor=' not in result.steps[1]['observation']
