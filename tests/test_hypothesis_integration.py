"""Product ReAct integration with a controlled author, no provider calls."""
import asyncio
import json
from copy import deepcopy

import pytest
from gigaforge.agents.langgraph_react import run_react_native_async
from gigaforge.agents.react_tools import ToolRegistry
from gigaforge.hypothesis import HypothesisTool
from test_merge_agent_layer import FakeChatResult, _react_ctx, _react_runner, _task_state
from test_forgefusion_integration import scripted
from test_navigation_integration import configure


def plan():
    return {'hypotheses':['A','B'], 'probes':[{'id':'p','path':'config.py','literal':'CACHE=True','present':['A']}], 'limit':1}


def setup(monkeypatch, mode='active'):
    configure(monkeypatch)
    monkeypatch.setenv('GIGAFORGE_HYPOTHESIS',mode)


@pytest.mark.parametrize('mode',['off','active'])
def test_default_registry_and_prompt(tmp_path,monkeypatch,mode):
    setup(monkeypatch,mode)
    registry=ToolRegistry();registry.install_defaults(sandbox=None)
    assert (registry.get('probe_hypotheses') is not None)==(mode=='active')
    runner=_react_runner([],[]);runner.registry.install_defaults(sandbox=None)
    assert ('Hypothesis navigation:' in runner.compose_initial_prompt('locate config',_task_state(),None,read_only=True))==(mode=='active')


@pytest.mark.parametrize('engine',['native','classic'])
def test_probes_current_source_read_only_and_no_read_grant(tmp_path,monkeypatch,engine):
    setup(monkeypatch);(tmp_path/'config.py').write_text('CACHE=True')
    runner=_react_runner([], [HypothesisTool()]);ctx=_react_ctx(tmp_path);ctx.allow_file_writes=False;seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        if len(seen)==1:return FakeChatResult(scripted('probe_hypotheses',plan()))
        if len(seen)==2:
            (tmp_path/'config.py').write_text('CACHE=False')
            return FakeChatResult(scripted('probe_hypotheses',plan()))
        return FakeChatResult(scripted('finish','explanation of alternative B'))
    runner.client.chat=chat
    if engine=='native':result=asyncio.run(run_react_native_async(runner,'locate config',_task_state(),ctx=ctx))
    else:result=asyncio.run(runner.run('locate config',_task_state(),ctx=ctx))
    assert result.finished and result.llm_calls==3
    assert 'Hypothesis navigation:' in seen[0][0]['content']
    reports=[json.loads(s['observation']) for s in result.steps[:2]]
    assert [r['remaining'] for r in reports]==[['A'],['B']]
    assert reports[0]['observations'][0]['sha256']!=reports[1]['observations'][0]['sha256']
    assert not ctx.read_files and not ctx.read_identities and not ctx.read_text_identities
    assert all(not s.get('cached') for s in result.steps[:2])
    assert 'one_consistent' in seen[1][-1]['content'] or any('one_consistent' in m['content'] for m in seen[1])
    if engine=='native':
        for messages,claim in zip(seen,runner.budgets.reservations):
            assert claim[0]==(sum(len(m.get('content') or '') for m in messages)+2)//3


def test_disabled_tool_cannot_be_used_even_if_manually_registered(tmp_path,monkeypatch):
    setup(monkeypatch,'off');(tmp_path/'config.py').write_text('CACHE=True')
    runner=_react_runner([scripted('probe_hypotheses',plan()),scripted('finish','done')],[HypothesisTool()])
    result=asyncio.run(run_react_native_async(runner,'locate config',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.steps[0]['ok'] is False
    assert 'disabled' in result.steps[0]['observation']


def test_probe_does_not_authorize_overwrite(tmp_path,monkeypatch):
    from gigaforge.agents.react_tools import WriteFileTool
    setup(monkeypatch);(tmp_path/'config.py').write_text('CACHE=True')
    runner=_react_runner([scripted('probe_hypotheses',plan()),
                          scripted('write_file',{'path':'config.py','content':'CACHE=False'}),
                          scripted('finish','done')],[HypothesisTool(),WriteFileTool()])
    result=asyncio.run(run_react_native_async(runner,'inspect config',_task_state(),ctx=_react_ctx(tmp_path)))
    assert result.steps[0]['ok'] and result.steps[1]['ok'] is False
    assert 'full read_file' in result.steps[1]['observation']
    assert (tmp_path/'config.py').read_text()=='CACHE=True'


def test_parallel_probes_admitted_as_read_only(tmp_path,monkeypatch):
    setup(monkeypatch);(tmp_path/'config.py').write_text('CACHE=True')
    second=plan();second['probes'][0]['literal']='CACHE=False'
    runner=_react_runner([scripted('parallel',[{'tool':'probe_hypotheses','args':plan()},
                                               {'tool':'probe_hypotheses','args':second}]),
                          scripted('finish','done')],[HypothesisTool()])
    ctx=_react_ctx(tmp_path);ctx.allow_file_writes=False
    result=asyncio.run(run_react_native_async(runner,'inspect config',_task_state(),ctx=ctx))
    assert result.steps[0]['ok'] and result.steps[0]['parallel_outcomes']==['observed','observed']
    assert '"remaining":["A"]' in result.steps[0]['observation']
    assert '"remaining":["B"]' in result.steps[0]['observation']
    assert not ctx.read_files and not ctx.read_identities


@pytest.mark.parametrize('engine',['native','classic'])
def test_lookahead_through_real_tool_registry(tmp_path,monkeypatch,engine):
    setup(monkeypatch)
    obj={'hypotheses':list('ABCDEF'),'strategy':'lookahead','limit':2,'budget':2,'probes':[]}
    for m in ['A','AB','AC','BD']:
        (tmp_path/(m+'.py')).write_text('yes' if 'E' in m else 'no')
        obj['probes'].append({'id':'p'+m,'path':m+'.py','literal':'yes','present':list(m)})
    runner=_react_runner([scripted('probe_hypotheses',obj),scripted('finish','unresolved E or F')],[HypothesisTool()])
    ctx=_react_ctx(tmp_path);ctx.allow_file_writes=False
    if engine=='native':result=asyncio.run(run_react_native_async(runner,'inspect config',_task_state(),ctx=ctx))
    else:result=asyncio.run(runner.run('inspect config',_task_state(),ctx=ctx))
    assert result.finished and result.llm_calls==2
    report=json.loads(result.steps[0]['observation'])
    assert report['remaining']==['E','F'] and report['spent']==2
    assert report['observations'][0]['id']=='pAC' and not ctx.read_files
