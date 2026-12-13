"""Scripted provider, actual shared ReAct nodes and cache; no live API."""
import asyncio
import json
from copy import deepcopy

import pytest

from test_forgefusion_integration import frames, scripted
from test_merge_agent_layer import FakeTool, _react_ctx, _react_runner, _task_state


def setup(monkeypatch, mode):
    monkeypatch.setenv('GIGAFORGE_HOMEOSTASIS', mode)
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY', 'active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT', 'off')
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL', raising=False)
    monkeypatch.setenv('GIGAFORGE_NATIVE_CHECKPOINTS', 'off')


@pytest.mark.parametrize('mode', ['off', 'shadow', 'active'])
def test_repeated_reads_use_real_cache_and_preserve_transcript(tmp_path, monkeypatch, mode):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch, mode)
    text = 'def f():\n    return 42\n' * 50
    (tmp_path / 'a.py').write_text(text)
    reader = FakeTool('read_file', text)
    runner = _react_runner([scripted('read_file', 'a.py')]*3 + [scripted('finish', '[]')], [reader])
    original = runner.client.chat
    seen = []
    async def record(model, messages, **kwargs):
        seen.append(deepcopy(messages))
        return await original(model, messages, **kwargs)
    runner.client.chat = record
    events = []
    result = asyncio.run(run_react_native_async(runner, 'read a.py', _task_state(), ctx=_react_ctx(tmp_path), emit=events.append))
    assert result.finished and reader.calls == 1 and len(seen) == 4
    assert [s['cached'] for s in result.steps[:3]] == [False, True, True]
    assert all('GF_SENSORY_REPEAT' not in m['content'] for m in result.trajectory)
    markers = [m for m in seen[-1] if m['content'].startswith('[GF_SENSORY_REPEAT')]
    assert len(markers) == (2 if mode == 'active' else 0)
    assert sum(m['content'].startswith('Observation (text):\n') for m in seen[-1]) == (1 if mode == 'active' else 3)
    last_frame, = frames(seen[-1])
    if mode == 'active':
        assert last_frame['reflex']['signal'] == 'seek_new_evidence'
    else:
        assert 'reflex' not in last_frame
    reports = [e for e in events if e['event'] == 'react.homeostasis']
    assert len(reports) == (0 if mode == 'off' else 4)
    if reports:
        assert reports[-1]['coalesced'] == 2 and reports[-1]['saved_chars'] > 1000
    for m, claim in zip(seen, runner.budgets.reservations):
        assert claim[0] == (sum(len(i.get('content') or '') for i in m)+2)//3


def test_changed_file_is_not_coalesced(tmp_path, monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch, 'active')
    path = tmp_path / 'a.py'
    path.write_text('old\n'*150)
    class Reader(FakeTool):
        async def run(self, action_input, *, ctx):
            self.calls += 1
            return path.read_text()
    reader = Reader('read_file', '')
    runner = _react_runner([scripted('read_file', 'a.py')]*2+[scripted('finish', '[]')], [reader])
    original = runner.client.chat
    seen = []
    async def record(model, messages, **kwargs):
        seen.append(deepcopy(messages))
        if len(seen) == 2:
            path.write_text('new\n'*150)
        return await original(model, messages, **kwargs)
    runner.client.chat = record
    result = asyncio.run(run_react_native_async(runner, 'read a.py', _task_state(), ctx=_react_ctx(tmp_path)))
    assert result.finished and reader.calls == 2
    assert not any(m['content'].startswith('[GF_SENSORY_REPEAT') for m in seen[-1])


@pytest.mark.parametrize('bad', [None, 42, {'args': 'x'}, {'tool': 9}, {'tool':'grep','args':False}])
def test_malformed_parallel_batch_is_rejected_before_any_call(tmp_path, monkeypatch, bad):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch, 'active')
    grep = FakeTool('grep', 'ok')
    runner = _react_runner([scripted('parallel', json.dumps([{'tool':'grep','args':'x'}, bad])), scripted('finish','[]')], [grep])
    result = asyncio.run(run_react_native_async(runner, 'read', _task_state(), ctx=_react_ctx(tmp_path)))
    assert result.finished and grep.calls == 0
    assert result.steps[0]['blocked'] and result.steps[0]['ok'] is False


def test_parallel_guard_rejects_all_members(tmp_path, monkeypatch):
    from gigaforge.agents.langgraph_react import run_react_native_async
    setup(monkeypatch, 'active')
    grep = FakeTool('grep', 'ok')
    runner = _react_runner([scripted('parallel', json.dumps([{'tool':'grep','args':x} for x in ('safe','blocked')])), scripted('finish','[]')], [grep])
    monkeypatch.setattr(runner.guards, 'screen_tool_call', lambda name, payload: 'ERROR: blocked' if payload == 'blocked' else None)
    result = asyncio.run(run_react_native_async(runner, 'read', _task_state(), ctx=_react_ctx(tmp_path)))
    assert result.finished and grep.calls == 0 and result.steps[0]['blocked']


def test_cancelled_batch_drains_async_siblings(tmp_path, monkeypatch):
    from gigaforge.core.cancellation import CancellationToken
    from gigaforge.agents.observation_cache import ObservationCache
    from gigaforge.core.errors import RunCancelledError
    setup(monkeypatch, 'active')
    ctx = _react_ctx(tmp_path)
    ctx.cancellation = CancellationToken()
    started, ended = [], []
    class Slow(FakeTool):
        async def run(self, action_input, *, ctx):
            started.append(action_input)
            if len(started) == 2:
                ctx.cancellation.cancel('test cancel')
            try:
                await asyncio.sleep(10)
            finally:
                ended.append(action_input)
    runner = _react_runner([], [Slow('grep', '')])
    async def drive():
        with pytest.raises(RunCancelledError):
            await runner._run_parallel([('grep','a'),('grep','b')],ctx=ctx,state=_task_state(),step_idx=0, cache=ObservationCache(root=tmp_path))
        assert sorted(started) == sorted(ended) == ['a','b']
    asyncio.run(drive())
