"""ORCHESTRA: local execution receipts, human review and bounded text baselines.

Uses OPUS for prerequisites and the existing Harness for execution. Never schedules
or executes a command. No tool output, prompts or credentials in run receipts.
"""
from __future__ import annotations
import difflib
import hashlib
import json
import os
import threading
import uuid
from collections import deque
from pathlib import Path
from .opus import MissionBoard, _id, _text, _now, _find
from .preferences import _preferences_path
from .workspace_store import atomic_store_write, store_transaction
from gigaforge.workspace_paths import read_workspace_bytes

LOCK = threading.RLock()
MAX_RUNS = 100
MAX_BASELINES = 20
MAX_TEXT = 64 * 1024
MAX_STORE = 4 * 1024 * 1024


def short(value, n=100):
    return str(value or '').replace('\x00', '')[:n]


class ExecutionTrace:
    """Event projection for a single explicit launch, not an inferred execution DAG."""
    def __init__(self):
        self.counts = {'step': 0, 'tool': 0, 'error': 0}
        self.events = deque(maxlen=40)
        self.agents = {}
        self.report = None
        self.report_count = 0

    def accept(self, row):
        if not isinstance(row, dict): return
        k = row.get('kind'); d = row.get('data')
        if not isinstance(k, str): return
        if not isinstance(d, dict): d = {}
        if k in self.counts:
            self.counts[k] += 1
            self.events.append({'kind': k, 'event': short(d.get('event') or d.get('node') or d.get('name') or k)})
        if k == 'step' and d.get('event') in ('subagent.start', 'subagent.finish'):
            name = short(d.get('name'))
            if name and (name in self.agents or len(self.agents) < 64):
                a = self.agents.setdefault(name, {'name': name, 'started': 0, 'finished': 0, 'failed': 0, 'unknown': 0})
                if d['event'] == 'subagent.start': a['started'] += 1
                else:
                    a['finished'] += 1
                    if d.get('ok') is False: a['failed'] += 1
                    elif d.get('ok') is not True: a['unknown'] += 1
        if k == 'say' and d.get('completion_report') is True and d.get('task_mode') == 'agent':
            self.report_count += 1
            checks = d.get('checks') if isinstance(d.get('checks'), list) else []
            tally = {}
            for c in checks:
                status = short(c.get('status') if isinstance(c, dict) else '', 60) or 'unknown'
                # Bound keys, preserve total count.
                if status not in tally and len(tally) >= 16: status = 'other'
                tally[status] = tally.get(status, 0) + 1
            self.report = {'verification': short(d.get('verification_status'), 60),
                           'accepted': d.get('accepted') if type(d.get('accepted')) is bool else None,
                           'checks': tally, 'checkCount': len(checks)}

    def snapshot(self):
        return {'counts': dict(self.counts), 'events': list(self.events),
                'agents': list(self.agents.values()), 'report': self.report, 'reportCount': self.report_count}


def read_text(root, relative):
    raw, _ = read_workspace_bytes(root, relative, MAX_TEXT)
    text = raw.decode('utf-8')
    if '\x00' in text or any(ord(c) < 32 and c not in '\t\r\n' for c in text): raise ValueError('Only UTF-8 text is supported')
    return text, hashlib.sha256(raw).hexdigest()


class Orchestra:
    def __init__(self, root, storage=None, board=None):
        self.board = board or MissionBoard(root)
        self.root = self.board.root
        self.key = self.board.key
        self.path = (Path(storage) if storage is not None else _preferences_path().parent / 'orchestra') / (self.key + '.json')

    def _read(self):
        if not self.path.exists() and not self.path.is_symlink(): return {'version': 1, 'project': self.key, 'runs': [], 'baselines': []}
        if self.path.is_symlink() or not self.path.is_file(): raise ValueError('Invalid ORCHESTRA file')
        with self.path.open('rb') as f: raw = f.read(MAX_STORE + 1)
        if len(raw) > MAX_STORE: raise ValueError('ORCHESTRA storage limit')
        d = json.loads(raw)
        if not isinstance(d, dict) or d.get('version') != 1 or d.get('project') != self.key: raise ValueError('Invalid ORCHESTRA schema/project')
        for k, limit in [('runs', MAX_RUNS), ('baselines', MAX_BASELINES)]:
            rows = d.get(k)
            if not isinstance(rows, list) or len(rows) > limit: raise ValueError('Invalid collection')
            ids = set()
            for r in rows:
                if not isinstance(r, dict): raise ValueError('Invalid record')
                i = _id(r.get('id'))
                if i in ids: raise ValueError('Duplicate record')
                ids.add(i)
                if k == 'runs':
                    _id(r.get('task')); _text(r.get('title'), 160, True)
                    if r.get('state') not in ('pending', 'ended', 'runtime_error', 'not_started'): raise ValueError('Invalid run state')
                    if r.get('review') not in ('unreviewed', 'accepted', 'changes_requested'): raise ValueError('Invalid review')
                    if not isinstance(r.get('trace'), dict): raise ValueError('Invalid trace')
                else:
                    _text(r.get('path'), 1024, True)
                    if not isinstance(r.get('text'), str) or len(r['text'].encode()) > MAX_TEXT: raise ValueError('Invalid baseline')
                    if hashlib.sha256(r['text'].encode()).hexdigest() != r.get('sha256'): raise ValueError('Corrupt baseline')
        return d

    def _write(self, d):
        raw = json.dumps(d, ensure_ascii=False, separators=(',', ':')).encode()
        atomic_store_write(self.path, raw, limit=MAX_STORE, label='ORCHESTRA')

    def execution_view(self, live_id=''):
        with LOCK: d = self._read()
        runs = [{**r, 'displayState': ('running' if r['id'] == live_id else 'unconfirmed') if r['state'] == 'pending' else r['state']} for r in reversed(d['runs'])]
        return {'runs': runs, 'baselines': [{k:v for k,v in r.items() if k != 'text'} for r in reversed(d['baselines'])]}

    def view(self, live_id=''):
        b = self.board.snapshot()
        return {'tasks': b['tasks'], 'revision': b['revision'], **self.execution_view(live_id),
                'recommendations': [r['id'] for r in sorted(b['tasks'], key=lambda t: (t['layer'], t['created'], t['id'])) if not r['blocked'] and r['state'] != 'done']}

    def begin(self, task, revision, profile, subagents):
        with LOCK, store_transaction(self.path):
            b = self.board.snapshot()
            if revision != b['revision']: raise ValueError('Mission changed; reload')
            t = _find(b['tasks'], task)
            if t['blocked'] or t['state'] == 'done': raise ValueError('Mission is blocked or marked done')
            prompt = 'Task: '+t['title']+('\n\n'+t['brief'] if t['brief'] else '')
            d = self._read()
            if len(d['runs']) >= MAX_RUNS: raise ValueError('Run history is full; remove a record')
            r = {'id': uuid.uuid4().hex, 'task':task, 'title':t['title'], 'boardRevision':revision,
                 'promptHash':hashlib.sha256(prompt.encode()).hexdigest(), 'created':_now(), 'finished':'',
                 'profile':short(profile), 'subagents':bool(subagents), 'session':'', 'state':'pending', 'review':'unreviewed', 'trace':{}}
            d['runs'].append(r); self._write(d)
            return r['id'], prompt

    def finish(self, ident, state, trace, session=""):
        if state not in ('ended', 'runtime_error', 'not_started'): raise ValueError('Invalid terminal state')
        with LOCK, store_transaction(self.path):
            d = self._read(); r = _find(d['runs'], ident)
            if r['state'] != 'pending': raise ValueError('Already finalized')
            r.update(state=state, finished=_now(), trace=trace, session=short(session,64) if state!='not_started' else ''); self._write(d)

    def review(self, ident, verdict):
        if verdict not in ('accepted','changes_requested','unreviewed'): raise ValueError('Invalid review')
        with LOCK, store_transaction(self.path):
            d = self._read(); r = _find(d['runs'],ident)
            if r['state'] not in ('ended','runtime_error'): raise ValueError('No confirmed completed run to review')
            r.update(review=verdict, reviewed=_now()); self._write(d)

    def capture(self, relative):
        text, digest = read_text(self.root, relative)
        with LOCK, store_transaction(self.path):
            d = self._read()
            if len(d['baselines']) >= MAX_BASELINES: raise ValueError('Baseline capacity reached')
            r = {'id':uuid.uuid4().hex,'path':relative,'text':text,'sha256':digest,'created':_now()}
            d['baselines'].append(r); self._write(d); return r['id']

    def diff(self, ident):
        with LOCK: r = _find(self._read()['baselines'], ident)
        text, digest = read_text(self.root,r['path'])
        # Avoid quadratic SequenceMatcher on huge repetitive line sets.
        old, new = r['text'].splitlines(keepends=True), text.splitlines(keepends=True)
        if len(old) + len(new) > 4000: raise ValueError('Diff limit: 4000 combined lines')
        lines = list(difflib.unified_diff(old,new,fromfile='baseline/'+r['path'],tofile='current/'+r['path'],n=3))
        # Explicit markers for unterminated lines.
        body = ''.join(line if line.endswith('\n') else line+'\n\\ No newline at end of file\n' for line in lines)
        return {'same':digest==r['sha256'],'diff':body[:48000], 'truncated':len(body)>48000, 'baseline':r['sha256'],'current':digest}

    def remove(self, kind, ident, live_id=''):
        if kind not in ('runs','baselines'): raise ValueError('Unknown collection')
        if ident == live_id: raise ValueError('Cannot remove active run')
        with LOCK, store_transaction(self.path):
            d=self._read(); d[kind].remove(_find(d[kind],ident)); self._write(d)
