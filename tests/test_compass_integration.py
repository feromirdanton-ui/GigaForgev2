"""Exercise goal-directed progress in the actual shared native workflow."""
import asyncio
import json
from copy import deepcopy

import pytest
from gigaforge.agents.langgraph_react import run_react_native_async
from gigaforge.agents.react_tools import WriteFileTool, EditFileTool
from gigaforge.core.context_window_guard import ContextWindowGuard, ContextOverflowError
from test_merge_agent_layer import FakeChatResult, _react_ctx, _react_runner, _task_state
from test_forgefusion_integration import scripted
from test_navigation_integration import configure

GOAL='Create a page with cyan and magenta'
MARKER='[GF_GOAL_COMPASS v1;'


def goal():
    state=_task_state();state.goal=GOAL;return state


def pulse(messages):
    hints=[m['content'] for m in messages if m.get('content','').startswith(MARKER)]
    assert len(hints)==1
    return json.loads(hints[0].splitlines()[1])


def set_mode(monkeypatch,mode):
    configure(monkeypatch)
    monkeypatch.setenv('GIGAFORGE_COMPASS',mode)


@pytest.mark.parametrize('mode',['off','shadow','active'])
def test_progress_and_regression_through_react(tmp_path,monkeypatch,mode):
    set_mode(monkeypatch,mode)
    answers=[scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; }</style>'}),
             scripted('edit_file',{'path':'page.html','old_string':'color: cyan;','new_string':'color: magenta;'}),
             scripted('edit_file',{'path':'page.html','old_string':'color: magenta;','new_string':'color: magenta; background: cyan;'}),
             scripted('finish','[]')]
    runner=_react_runner([], [WriteFileTool(),EditFileTool()]);seen=[]
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages));return FakeChatResult(answers[len(seen)-1])
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(tmp_path)))
    assert result.finished and result.llm_calls==4 and not result.contract_unmet
    assert 'background: cyan;' in (tmp_path/'page.html').read_text()
    records=[s['goal_compass'] for s in result.steps if 'goal_compass' in s]
    assert len(records)==(0 if mode=='off' else 3)
    if mode=='active':
        assert pulse(seen[1])['missing']==["colour 'magenta'"]
        assert pulse(seen[2])['regressed']==["colour 'cyan'"]
        assert pulse(seen[3])['ok']
        assert all(r['delivered'] for r in records)
    else:
        assert all(not m.get('content','').startswith(MARKER) for call in seen for m in call)
        assert all(not r['delivered'] for r in records)
    assert not any(m.get('content','').startswith(MARKER) for m in result.trajectory)
    for messages,claim in zip(seen,runner.budgets.reservations):
        assert claim[0]==(sum(len(m.get('content') or '') for m in messages)+2)//3


class RejectHint(ContextWindowGuard):
    def check(self,messages,**kwargs):
        if any(m.get('content','').startswith(MARKER) for m in messages):
            raise ContextOverflowError('optional hint does not fit')
        return super().check(messages,**kwargs)


def test_context_pressure_discards_only_optional_hint(tmp_path,monkeypatch):
    set_mode(monkeypatch,'active')
    runner=_react_runner([scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; background: magenta; }</style>'}),scripted('finish','[]')],[WriteFileTool()])
    result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(tmp_path),guard=RejectHint()))
    assert result.finished and result.llm_calls==2
    assert result.steps[1]['goal_compass']['ok'] and not result.steps[1]['goal_compass']['delivered']


def test_budget_pressure_preserves_base_output_allocation(tmp_path,monkeypatch):
    answers=[scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; background: magenta; }</style>'}),scripted('finish','[]')]
    def run(mode, path, limit=None):
        set_mode(monkeypatch,mode);path.mkdir();runner=_react_runner([], [WriteFileTool()]);seen=[]
        async def chat(model,messages,**kwargs):
            seen.append(deepcopy(messages))
            if len(seen)==1 and limit is not None:runner.budgets.task_remaining=limit
            return FakeChatResult(answers[len(seen)-1])
        runner.client.chat=chat
        result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(path)))
        return result,runner.budgets.reservations,seen
    a,claims,_=run('off',tmp_path/'off')
    # Path-specific bootstrap hints can differ; leave a small margin below hint size.
    b,other,seen=run('active',tmp_path/'new',sum(claims[1])+10)
    assert a.finished and b.finished
    assert not b.steps[1]['goal_compass']['delivered']
    assert other[1][1]==claims[1][1]
    assert all(not m.get('content','').startswith(MARKER) for m in seen[1])


@pytest.mark.parametrize('engine',['native','classic'])
def test_contract_exhaustion_is_not_success(tmp_path,monkeypatch,engine):
    set_mode(monkeypatch,'off')
    runner=_react_runner([scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; }</style>'}),scripted('finish','[]')],[WriteFileTool()])
    ctx=_react_ctx(tmp_path)
    if engine=='native': result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=ctx))
    else: result=asyncio.run(runner.run(GOAL,goal(),ctx=ctx))
    assert not result.finished and result.finish_reason=='contract_unmet'
    assert result.contract_unmet==["colour 'magenta'"]
    assert result.steps[-1]['ok'] is False
    assert result.llm_calls==4


@pytest.mark.parametrize('engine',['native','classic'])
def test_contract_repair_clears_previous_unmet(tmp_path,monkeypatch,engine):
    set_mode(monkeypatch,'active')
    answers=[scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; }</style>'}),scripted('finish','[]'),
             scripted('edit_file',{'path':'page.html','old_string':'color: cyan;','new_string':'color: cyan; background: magenta;'}),scripted('finish','[]')]
    runner=_react_runner(answers,[WriteFileTool(),EditFileTool()]);ctx=_react_ctx(tmp_path)
    if engine=='native': result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=ctx))
    else: result=asyncio.run(runner.run(GOAL,goal(),ctx=ctx))
    assert result.finished and result.finish_reason=='finish_action' and not result.contract_unmet
    assert result.steps[1]['ok'] is False


@pytest.mark.parametrize('engine',['native','classic'])
def test_read_only_goal_does_not_require_written_artifact(tmp_path,monkeypatch,engine):
    set_mode(monkeypatch,'active')
    runner=_react_runner([scripted('finish','explanation of the colour')],[WriteFileTool()]);ctx=_react_ctx(tmp_path)
    ctx.allow_file_writes=False
    if engine=='native': result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=ctx))
    else: result=asyncio.run(runner.run(GOAL,goal(),ctx=ctx))
    assert result.finished and result.llm_calls==1 and not result.contract_unmet


def test_failed_optional_reservation_retries_without_hint(tmp_path,monkeypatch):
    from gigaforge.client.errors import BudgetExceeded
    set_mode(monkeypatch,'active')
    runner=_react_runner([], [WriteFileTool()]);seen=[];attempts=[]
    original=runner.budgets.reserve
    def reserve(phase,tokens_in,tokens_out,**kwargs):
        attempts.append((tokens_in,tokens_out))
        if len(attempts)==2:raise BudgetExceeded('concurrent input pressure')
        return original(phase,tokens_in,tokens_out,**kwargs)
    runner.budgets.reserve=reserve
    async def chat(model,messages,**kwargs):
        seen.append(deepcopy(messages))
        return FakeChatResult(scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; background: magenta; }</style>'}) if len(seen)==1 else scripted('finish','[]'))
    runner.client.chat=chat
    result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(tmp_path)))
    assert result.finished and result.llm_calls==2 and len(attempts)==3
    assert attempts[1][0]>attempts[2][0] and attempts[1][1]==attempts[2][1]
    assert not result.steps[1]['goal_compass']['delivered']
    assert not any(m.get('content','').startswith(MARKER) for m in seen[1])


def test_location_alias_tracks_actual_written_file(tmp_path,monkeypatch):
    set_mode(monkeypatch,'active')
    runner=_react_runner([scripted('write_file',{'location':'page.html','content':'<style>body { color: cyan; background: magenta; }</style>'}),scripted('finish','[]')],[WriteFileTool()])
    result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(tmp_path)))
    assert result.finished and result.written_files==['page.html']
    assert result.steps[1]['goal_compass']['ok'] and result.steps[1]['goal_compass']['delivered']


def test_controlled_actor_can_avoid_one_rejected_finish(tmp_path,monkeypatch):
    # The scripted actor consumes real host feedback; no claim about LLM quality.
    def run(mode):
        set_mode(monkeypatch,mode);root=tmp_path/mode;root.mkdir()
        runner=_react_runner([], [WriteFileTool(),EditFileTool()]);seen=[];edited=False
        async def chat(model,messages,**kwargs):
            nonlocal edited
            seen.append(deepcopy(messages))
            if len(seen)==1:
                return FakeChatResult(scripted('write_file',{'path':'page.html','content':'<style>body { color: cyan; }</style>'}))
            needs_change=any(m.get('content','').startswith('CONTRACT:') or (m.get('content','').startswith(MARKER) and '"missing":["colour' in m['content']) for m in messages)
            if needs_change and not edited:
                edited=True
                return FakeChatResult(scripted('edit_file',{'path':'page.html','old_string':'color: cyan;','new_string':'color: cyan; background: magenta;'}))
            return FakeChatResult(scripted('finish','[]'))
        runner.client.chat=chat
        result=asyncio.run(run_react_native_async(runner,GOAL,goal(),ctx=_react_ctx(root)))
        assert result.finished
        return result, (root/'page.html').read_bytes(),sum(a for a,b in runner.budgets.reservations)
    off,baseline,off_in=run('off')
    active,produced,active_in=run('active')
    assert off.llm_calls==4 and active.llm_calls==3
    assert baseline==produced
    assert any(step.get('contract_unmet') for step in off.steps) and not any(step.get('contract_unmet') for step in active.steps)
    assert off_in>0 and active_in>0
