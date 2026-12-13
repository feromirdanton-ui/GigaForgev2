"""Real durable recovery and crash/transaction tests (no model or graph library)."""
import asyncio
import json
import sqlite3
import subprocess
import sys
from typing import TypedDict

import pytest
from gigaforge.native_runtime import (
    CheckpointJournal, END, NativeExecutionError, Transition, execute, inspect_journal,
)


class State(TypedDict):
    count: int


def nodes(calls):
    def increment(s):
        calls.append(s['count'])
        return {'count': s['count']+1}
    return {'increment': Transition(increment, lambda s: END if s['count'] >= 3 else 'increment')}


def run(journal, calls, **kwargs):
    opts = dict(nodes=nodes(calls), schema=State, initial={'count': 0}, start='increment',
                max_transitions=3, journal=journal, episode='episode', workflow_id='count/v1')
    opts.update(kwargs)
    return asyncio.run(execute(**opts))


def interrupt(event):
    raise InterruptedError('after committed transition')


def test_resume_only_unexecuted_suffix(tmp_path):
    db = tmp_path / 'journal.sqlite'
    calls = []
    with CheckpointJournal(db) as j:
        with pytest.raises(InterruptedError):
            run(j, calls, emit=interrupt)
    with CheckpointJournal(db) as j:
        def reconcile(state, node, seq):
            assert (state, node, seq) == ({'count': 1}, 'increment', 1)
            state['count'] = 999  # reconciliation sees a copy, not runtime state
            return True
        assert run(j, calls, resume=True, reconcile=reconcile) == {'count': 3}
        assert run(j, calls, resume=True, reconcile=lambda *a: True) == {'count': 3}
    assert calls == [0, 1, 2]
    result = inspect_journal(db)['episodes'][0]
    assert result['checkpoint']['seq'] == 3 and result['state'] == 'completed'
    assert 'state_json' not in json.dumps(result)


def test_process_crash_after_commit_resumes_at_next_node(tmp_path):
    db, marker = tmp_path/'j.sqlite', tmp_path/'effects.txt'
    script = '''
import asyncio, os, sys
from typing import TypedDict
from pathlib import Path
from gigaforge.native_runtime import CheckpointJournal, END, Transition, execute
class S(TypedDict):
    count: int
mode=sys.argv[3]
def node(s):
    with Path(sys.argv[2]).open('a') as f: f.write(str(s['count'])+'\\n')
    return {'count':s['count']+1}
def emit(e):
    if mode=='crash': os._exit(79)
with CheckpointJournal(sys.argv[1]) as j:
    r=asyncio.run(execute(nodes={'increment':Transition(node,lambda s:END if s['count']==3 else 'increment')},schema=S,initial={'count':0},start='increment',max_transitions=3,episode='episode',journal=j,workflow_id='count/v1',emit=emit,resume=mode=='resume',reconcile=lambda s,n,seq:Path(sys.argv[2]).read_text()=='0\\n'))
    assert r=={'count':3}
'''
    assert subprocess.run([sys.executable,'-c',script,str(db),str(marker),'crash'], timeout=15).returncode == 79
    assert marker.read_text() == '0\n'
    subprocess.run([sys.executable,'-c',script,str(db),str(marker),'resume'], timeout=15, check=True)
    assert marker.read_text() == '0\n1\n2\n'


def test_pending_effect_never_replayed(tmp_path):
    db = tmp_path/'j.sqlite'
    def fail(_):
        raise OSError('effect uncertain')
    with CheckpointJournal(db) as j:
        with pytest.raises(OSError):
            run(j, [], nodes={'increment': Transition(fail, lambda s: END)})
        with pytest.raises(NativeExecutionError, match='outcome unknown'):
            run(j, [], resume=True, reconcile=lambda *a: pytest.fail('must not reconcile pending'))
    assert inspect_journal(db)['episodes'][0]['state'] == 'outcome_unknown'


@pytest.mark.parametrize('change',[{'workflow_id':'count/v2'}, {'max_transitions':4}, {'initial':{'count':1}}])
def test_resume_requires_same_workflow_and_bounds(tmp_path, change):
    with CheckpointJournal(tmp_path/'j.sqlite') as j:
        with pytest.raises(InterruptedError): run(j, [], emit=interrupt)
        with pytest.raises(NativeExecutionError, match='changed'):
            run(j, [], resume=True, reconcile=lambda *a: True, **change)


def test_reconciliation_required_and_fails_closed(tmp_path):
    calls = []
    with CheckpointJournal(tmp_path/'j.sqlite') as j:
        with pytest.raises(InterruptedError): run(j, calls, emit=interrupt)
        with pytest.raises(ValueError, match='reconciliation'):
            run(j, calls, resume=True)
        with pytest.raises(NativeExecutionError, match='reconciliation rejected'):
            run(j, calls, resume=True, reconcile=lambda *a: False)
        with pytest.raises(NativeExecutionError, match='already exists'):
            run(j, calls)
    assert calls == [0]


@pytest.mark.parametrize('sql',[
    "UPDATE forgeflow_cursors_v2 SET state_json='{}'",
    "UPDATE forgeflow_intents_v1 SET input_hash='corrupt'",
    "DELETE FROM forgeflow_intents_v1",
    "UPDATE forgeflow_cursors_v2 SET node='__end__'",
])
def test_corruption_blocks_resume(tmp_path, sql):
    calls = []
    with CheckpointJournal(tmp_path/'j.sqlite') as j:
        with pytest.raises(InterruptedError): run(j, calls, emit=interrupt)
        with j.db: j.db.execute(sql)
        with pytest.raises(NativeExecutionError): run(j, calls, resume=True, reconcile=lambda *a: True)
    assert calls == [0]


def test_transaction_rollback_keeps_pending_and_previous_cursor(tmp_path):
    db = tmp_path/'j.sqlite'
    with CheckpointJournal(db) as j:
        j.db.execute("CREATE TRIGGER reject_commit BEFORE UPDATE ON forgeflow_intents_v1 "
                     "BEGIN SELECT RAISE(ABORT,'fault injection'); END")
        with pytest.raises(sqlite3.IntegrityError, match='fault injection'):
            run(j, [])
        assert j.db.execute('SELECT seq,state_json FROM forgeflow_cursors_v2').fetchone() == (0,'{"count":0}')
        assert j.unresolved() == [('episode',0,'increment')]


def test_stale_resume_cursor_loses_compare_and_swap(tmp_path):
    calls = []
    db = tmp_path/'j.sqlite'
    async def drive():
        with CheckpointJournal(db) as a, CheckpointJournal(db) as b:
            async def reconcile(state, node, seq):
                await execute(nodes=nodes(calls),schema=State,initial={'count':0},start='increment',
                              max_transitions=3,journal=b,episode='episode',workflow_id='count/v1',
                              resume=True,reconcile=lambda *a:True)
                return True
            with pytest.raises(NativeExecutionError,match='stale checkpoint'):
                await execute(nodes=nodes(calls),schema=State,initial={'count':0},start='increment',
                              max_transitions=3,journal=a,episode='episode',workflow_id='count/v1',
                              resume=True,reconcile=reconcile)
    with CheckpointJournal(db) as j:
        with pytest.raises(InterruptedError): run(j, calls, emit=interrupt)
    asyncio.run(drive())
    assert calls == [0,1,2]


def test_transition_bound_survives_resume(tmp_path):
    with CheckpointJournal(tmp_path/'j.sqlite') as j:
        with pytest.raises(NativeExecutionError,match='transition limit'): run(j, [], max_transitions=1)
        with pytest.raises(NativeExecutionError,match='transition limit'):
            run(j, [], max_transitions=1,resume=True,reconcile=lambda *a:True)


def test_checkpoint_size_limit_before_effect(tmp_path):
    calls = []
    with CheckpointJournal(tmp_path/'j.sqlite',max_state_bytes=5) as j:
        with pytest.raises(NativeExecutionError,match='size limit'): run(j,calls)
    assert calls == []


def test_initial_cursor_inspectable_without_transitions(tmp_path):
    path = tmp_path/'j.sqlite'
    with CheckpointJournal(path) as j:
        j.prepare('initial','workflow',{'count':0},'increment',3,resume=False)
    record = inspect_journal(path)['episodes'][0]
    assert record['state'] == 'incomplete' and record['checkpoint']['seq'] == 0


def test_legacy_journal_cannot_enter_checkpoint_episode(tmp_path):
    from gigaforge.native_runtime import IntentJournal
    path=tmp_path/'j.sqlite'
    with CheckpointJournal(path) as j:
        j.prepare('episode','workflow',{'count':0},'increment',3,resume=False)
    with IntentJournal(path) as j:
        with pytest.raises(NativeExecutionError,match='checkpoint journal'):
            j.begin('episode',0,'increment',{'count':0})


def test_private_checkpoint_permissions(tmp_path):
    import os
    if os.name != 'posix': pytest.skip('POSIX mode bits')
    path=tmp_path/'j.sqlite'
    with CheckpointJournal(path) as j:
        run(j,[])
        assert path.stat().st_mode & 0o077 == 0
        for suffix in ('-wal','-shm'):
            sidecar=path.with_name(path.name+suffix)
            if sidecar.exists(): assert sidecar.stat().st_mode & 0o077 == 0
    path.chmod(0o644)
    with pytest.raises(NativeExecutionError,match='private regular file'):
        CheckpointJournal(path)


def test_inspection_handle_cannot_execute_or_reconcile(tmp_path):
    path = tmp_path / "recovery.sqlite"
    calls = []
    with CheckpointJournal(path, retain_initial=True) as writer:
        with pytest.raises(InterruptedError):
            run(writer, calls, emit=interrupt)
    before = inspect_journal(path)
    with CheckpointJournal(path, retain_initial=True, read_only=True) as reader:
        assert reader.read_initial("episode") == {"count": 0}
        with pytest.raises(NativeExecutionError, match="read-only"):
            run(reader, calls, resume=True, reconcile=lambda *_: pytest.fail("unexpected recovery"))
    assert calls == [0] and inspect_journal(path) == before
