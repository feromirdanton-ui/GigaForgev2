import asyncio
import json
from pathlib import Path

import pytest

from gigaforge.agents.react_tools import (EditFileTool, ReadFileTool, ReActContext,
                                         WriteFileTool, _remember_file_read)
from gigaforge.predictive_actions import digest


def ctx(root):
    return ReActContext(root, root, None, None)


def run(tool, payload, c):
    return asyncio.run(tool.run(payload if isinstance(payload, str) else json.dumps(payload), ctx=c))


def remember(c, name):
    text = run(ReadFileTool(), name, c)
    _remember_file_read(c, name, text, text)
    return text


@pytest.mark.parametrize('mode', ['off', 'shadow', 'active'])
def test_stale_read_native_driver(tmp_path, monkeypatch, mode):
    from gigaforge.agents.langgraph_react import run_react_native_async
    from test_merge_agent_layer import _react_runner, _task_state
    from test_forgefusion_integration import frames, scripted
    monkeypatch.setenv('GIGAFORGE_PREDICT', mode)
    monkeypatch.setenv('GIGAFORGE_COGNITIVE_BODY', 'active')
    monkeypatch.setenv('GIGAFORGE_ADAPTIVE_REACT', 'off')
    monkeypatch.delenv('GIGAFORGE_NATIVE_JOURNAL', raising=False)
    monkeypatch.setenv('GIGAFORGE_NATIVE_CHECKPOINTS', 'off')
    path = tmp_path / 'a.txt'
    path.write_text('old')
    runner = _react_runner([scripted('read_file','a.txt'),
                            scripted('write_file',json.dumps({'path':'a.txt','content':'replacement'})),
                            scripted('finish','[]')], [ReadFileTool(), WriteFileTool()])
    original = runner.client.chat
    seen = []
    async def record(model, messages, **kwargs):
        seen.append(list(messages))
        if len(seen) == 2:
            path.write_text('changed by another process')
        return await original(model, messages, **kwargs)
    runner.client.chat = record
    events = []
    result = asyncio.run(run_react_native_async(runner, 'change file', _task_state(), ctx=ctx(tmp_path), emit=events.append))
    step = result.steps[1]
    assert result.llm_calls == 3
    if mode == 'active':
        assert path.read_text() == 'changed by another process'
        assert step['blocked'] and not step['ok'] and step['prediction']['status'] == 'blocked'
        assert frames(seen[2])[0]['recent'][-1]['mutation_check'] == 'blocked'
    else:
        assert path.read_text() == 'replacement' and step['ok']
        assert 'mutation_check' not in frames(seen[2])[0]['recent'][-1]
        if mode == 'shadow':
            assert step['prediction']['precondition'] == 'stale_or_unverified_read'
        else:
            assert 'prediction' not in step
    assert len([e for e in events if e['event'] == 'react.predictive_action']) == int(mode != 'off')


def test_fresh_read_then_edit_invalidates_whole_write_permission(tmp_path, monkeypatch):
    monkeypatch.setenv('GIGAFORGE_PREDICT','active')
    p = tmp_path / 'a.txt'; p.write_text('old')
    c = ctx(tmp_path); remember(c, 'a.txt')
    assert c.read_identities['a.txt'] == digest(b'old')
    out = run(EditFileTool(), {'path':'a.txt','old_string':'old','new_string':'new'}, c)
    assert 'postcondition=matched' in out
    assert not c.read_identities and not c.read_files
    assert 'refusing to overwrite' in run(WriteFileTool(), {'path':'a.txt','content':'next'}, c)
    remember(c,'a.txt')
    assert 'postcondition=matched' in run(WriteFileTool(), {'path':'a.txt','content':'next'}, c)
    assert p.read_text() == 'next'


def test_explicit_hash_from_actual_range(tmp_path, monkeypatch):
    from gigaforge.agents.context_compiler import ReadRangeTool
    monkeypatch.setenv('GIGAFORGE_PREDICT','off')
    p = tmp_path / 'a.py'; p.write_text('x = 1\n')
    c = ctx(tmp_path)
    observation = run(ReadRangeTool(), {'path':'a.py','start':1,'end':1}, c)
    sha = observation.split('sha256=')[1].splitlines()[0]
    assert sha == digest(b'x = 1\n')
    assert 'updated' in run(EditFileTool(), {'path':'a.py','old_string':'1','new_string':'2','expected_sha256':sha}, c)
    assert c.prediction_receipt['status'] == 'matched'
    assert 'explicit_identity_mismatch' in run(EditFileTool(), {'path':'a.py','old_string':'2','new_string':'3','expected_sha256':sha}, c)
    assert p.read_text() == 'x = 2\n'


def test_truncated_or_lossy_read_does_not_grant_identity(tmp_path, monkeypatch):
    monkeypatch.setenv('GIGAFORGE_PREDICT','active')
    p = tmp_path / 'a.txt'; p.write_bytes(b'\xff')
    c = ctx(tmp_path); remember(c,'a.txt')
    assert not c.read_identities
    assert 'stale_or_unverified_read' in run(WriteFileTool(), {'path':'a.txt','content':'new'}, c)
    p.write_text('old'); remember(c,'a.txt')
    _remember_file_read(c,'a.txt','old','o')
    assert not c.read_identities
    assert 'stale_or_unverified_read' in run(WriteFileTool(), {'path':'a.txt','content':'new'}, c)


def test_explicit_guard_does_not_grant_permissions(tmp_path, monkeypatch):
    monkeypatch.setenv('GIGAFORGE_PREDICT','active')
    c = ctx(tmp_path); c.allow_file_writes = False
    assert 'disabled' in run(WriteFileTool(), {'path':'a.txt','content':'new','expected_sha256':'absent'}, c)
    assert not (tmp_path/'a.txt').exists()
    c.allow_file_writes = True
    p = tmp_path/'a.txt'; p.write_text('old')
    assert 'refusing to overwrite' in run(WriteFileTool(), {'path':'a.txt','content':'new','expected_sha256':digest(b'old')}, c)
    assert p.read_text() == 'old'


def test_active_edit_refuses_oversized_source(tmp_path, monkeypatch):
    from gigaforge.predictive_actions import MAX_BYTES
    monkeypatch.setenv('GIGAFORGE_PREDICT','active')
    p = tmp_path / 'a.txt'; p.write_bytes(b'old' + b'x' * MAX_BYTES)
    c = ctx(tmp_path)
    out = run(EditFileTool(), {'path':'a.txt','old_string':'old','new_string':'new'}, c)
    assert 'bounded edit source' in out and c.prediction_receipt['status'] == 'blocked'
    assert p.read_bytes().startswith(b'old')


def test_explicit_creation_identity(tmp_path, monkeypatch):
    monkeypatch.setenv('GIGAFORGE_PREDICT','off')
    c = ctx(tmp_path)
    out = run(WriteFileTool(), {'path':'new.txt','content':'new','expected_sha256':'absent'}, c)
    assert 'created' in out and c.prediction_receipt['status'] == 'matched'
    assert (tmp_path/'new.txt').read_text() == 'new'


def test_explicit_whole_overwrite_requires_current_read_even_off(tmp_path, monkeypatch):
    monkeypatch.setenv('GIGAFORGE_PREDICT','off')
    p = tmp_path / 'a.txt'; p.write_text('old')
    c = ctx(tmp_path); remember(c,'a.txt')
    p.write_text('changed')
    args = {'path':'a.txt','content':'next','expected_sha256':digest(b'changed')}
    assert 'stale_or_unverified_read' in run(WriteFileTool(), args, c)
    assert p.read_text() == 'changed'
    remember(c,'a.txt')
    assert 'updated' in run(WriteFileTool(), args, c)
    assert p.read_text() == 'next'
