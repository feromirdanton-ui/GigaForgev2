"""OPUS: project-local planning metadata, independent of Harness execution.

Only explicit user actions change task status. File fingerprints are evidence of
byte equality, not verification or version backups. No commands are executed.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .preferences import _preferences_path
from .workspace_store import atomic_store_write, store_transaction
from .workflow_templates import validate_template, serialize_template
from gigaforge.workspace_paths import open_workspace_file

MAX_TASKS = 100
MAX_DECISIONS = 200
MAX_ARTIFACTS = 100
MAX_BYTES = 4 * 1024 * 1024
MAX_FILE_BYTES = 32 * 1024 * 1024
STATES = ('todo', 'doing', 'done')
_LOCK = threading.RLock()


def _text(value, limit, required=False):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise ValueError('Invalid text or length')
    value.encode('utf-8')
    if required and not value.strip():
        raise ValueError('Text is required')
    return value.strip()


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{32}', value):
        raise ValueError('Invalid item ID')
    return value


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _find(rows, item):
    _id(item)
    for row in rows:
        if row['id'] == item:
            return row
    raise ValueError('Item no longer exists')


def _validate(data, key):
    if not isinstance(data, dict) or type(data.get('version')) is not int or data.get('version') != 1 or data.get('project') != key:
        raise ValueError('Invalid OPUS schema/project')
    if type(data.get('revision')) is not int or data['revision'] < 0:
        raise ValueError('Invalid revision')
    ids = set()
    for field, cap in [('tasks', MAX_TASKS), ('decisions', MAX_DECISIONS), ('artifacts', MAX_ARTIFACTS)]:
        rows = data.get(field)
        if not isinstance(rows, list) or len(rows) > cap:
            raise ValueError('Invalid collection or capacity exceeded')
        for row in rows:
            if not isinstance(row, dict): raise ValueError('Invalid row')
            ident = _id(row.get('id'))
            if ident in ids: raise ValueError('Duplicate ID')
            ids.add(ident)
            _text(row.get('created'), 40, True)
    tasks = {r['id']: r for r in data['tasks']}
    for r in tasks.values():
        _text(r.get('title'), 160, True)
        _text(r.get('brief'), 12000)
        if r.get('state') not in STATES: raise ValueError('Invalid state')
        deps = r.get('deps')
        if not isinstance(deps, list) or len(deps) > 24: raise ValueError('Invalid prerequisites')
        for d in deps:
            if _id(d) not in tasks: raise ValueError('Unknown prerequisite')
        if len(set(deps)) != len(deps): raise ValueError('Duplicate prerequisite')
        if r['state'] != 'todo' and any(tasks[d]['state'] != 'done' for d in deps):
            raise ValueError('Complete prerequisites first; reopen dependent tasks before reopening a prerequisite')
    visited, active = set(), set()
    def visit(i):
        if i in active: raise ValueError('Dependency cycle')
        if i in visited: return
        active.add(i)
        for d in tasks[i]['deps']: visit(d)
        active.remove(i); visited.add(i)
    for i in tasks: visit(i)
    for r in data['decisions']:
        _text(r.get('title'), 160, True); _text(r.get('reason'), 12000, True)
        if _id(r.get('task')) not in tasks: raise ValueError('Unknown decision task')
    seen = set()
    for r in data['artifacts']:
        if _id(r.get('task')) not in tasks: raise ValueError('Unknown artifact task')
        path = _text(r.get('path'), 1024, True)
        if (r['task'], path) in seen: raise ValueError('Duplicate artifact')
        seen.add((r['task'], path))
        if not isinstance(r.get('sha256'),str) or not re.fullmatch(r'[a-f0-9]{64}',r['sha256']): raise ValueError('Invalid fingerprint')
        if type(r.get('size')) is not int or not 0 <= r['size'] <= MAX_FILE_BYTES: raise ValueError('Invalid size')
    return data


def fingerprint(root, relative):
    digest = hashlib.sha256(); size = 0
    with open_workspace_file(root, relative) as (f, before):
        if before.st_size > MAX_FILE_BYTES: raise ValueError('File exceeds 32 MiB fingerprint limit')
        while chunk := f.read(256 * 1024):
            size += len(chunk)
            if size > MAX_FILE_BYTES: raise ValueError('File exceeds fingerprint limit')
            digest.update(chunk)
        if size != before.st_size: raise ValueError('File changed during fingerprint; retry')
    return {'sha256': digest.hexdigest(), 'size': size}


class MissionBoard:
    def __init__(self, root, storage=None):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir(): raise ValueError('Project is not a directory')
        self.key = hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()
        base = Path(storage) if storage is not None else _preferences_path().parent / 'opus'
        self.path = base / (self.key + '.json')

    def _read(self):
        if not self.path.exists() and not self.path.is_symlink():
            return {'version': 1, 'project': self.key, 'revision': 0, 'tasks': [], 'decisions': [], 'artifacts': []}
        if self.path.is_symlink() or not self.path.is_file(): raise ValueError('Invalid board file')
        with self.path.open('rb') as f: raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES: raise ValueError('Board exceeds size limit')
        return _validate(json.loads(raw), self.key)

    def _write(self, data):
        _validate(data, self.key)
        raw = json.dumps(data, ensure_ascii=False, indent=2).encode()
        atomic_store_write(self.path, raw, limit=MAX_BYTES, label='OPUS')

    def snapshot(self):
        with _LOCK: data = self._read()
        return self._project(data)

    @staticmethod
    def _project(data):
        tasks = {r['id']:r for r in data['tasks']}
        depths = {}
        def depth(i):
            if i not in depths:
                depths[i] = 1 + max((depth(d) for d in tasks[i]['deps']), default=0)
            return depths[i]
        return {**data, 'tasks': [{**r, 'blocked': [d for d in r['deps'] if tasks[d]['state'] != 'done'],
                                  'layer': depth(r['id']), 'dependents': [t['id'] for t in tasks.values() if r['id'] in t['deps']]} for r in tasks.values()]}

    def _change_dependencies(self, data, payload):
        # A revision number alone is not a project identity.
        if payload.get('project') != self.key:
            raise ValueError('Project changed; reopen the dependency editor')
        row = _find(data['tasks'], payload.get('id'))
        row['deps'] = payload.get('deps')
        _validate(data, self.key)
        return row['id']

    def preview_dependencies(self, revision, payload):
        """Validate the exact proposed edit without touching disk or execution state."""
        if type(revision) is not int or not isinstance(payload, dict):
            raise ValueError('Invalid command')
        with _LOCK:
            data = self._read()
        if data['revision'] != revision:
            raise ValueError('Board changed; reload before saving')
        before = self._project(data)
        # Projected rows are shallow copies; replacing deps never mutates old lists.
        ident = self._change_dependencies(data, payload)
        after = self._project(data)
        old = {t['id']: t for t in before['tasks']}
        changes = []
        for t in after['tasks']:
            prev = old[t['id']]
            if t['layer'] != prev['layer'] or t['blocked'] != prev['blocked'] or t['deps'] != prev['deps']:
                changes.append({'id':t['id'], 'title':t['title'], 'beforeLayer':prev['layer'],
                                'afterLayer':t['layer'], 'beforeBlocked':bool(prev['blocked']),
                                'afterBlocked':bool(t['blocked'])})
        return {'id':ident, 'revision':revision, 'changes':changes,
                'added':len(set(payload['deps']) - set(old[ident]['deps'])),
                'removed':len(set(old[ident]['deps']) - set(payload['deps'])),
                'newlyBlocked':sum(not c['beforeBlocked'] and c['afterBlocked'] for c in changes),
                'newlyReady':sum(c['beforeBlocked'] and not c['afterBlocked'] for c in changes)}

    def apply(self, revision, action, payload):
        if type(revision) is not int or not isinstance(payload, dict): raise ValueError('Invalid command')
        with _LOCK, store_transaction(self.path):
            data = self._read()
            if data['revision'] != revision: raise ValueError('Board changed; reload before saving')
            tasks, decisions, artifacts = (data[k] for k in ('tasks','decisions','artifacts'))
            ident = uuid.uuid4().hex
            if action == 'saveTask':
                task_id = payload.get('id', '')
                row = _find(tasks, task_id) if task_id else {'id':ident,'created':_now()}
                row.update(title=_text(payload.get('title'),160,True), brief=_text(payload.get('brief'),12000), state=payload.get('state'), deps=payload.get('deps'))
                if not task_id: tasks.append(row)
                ident = row['id']
            elif action == 'setDependencies':
                ident = self._change_dependencies(data, payload)
            elif action == 'instantiateWorkflow':
                plan = validate_template(payload.get('source'), payload.get('prefix',''))
                if len(tasks) + plan['count'] > MAX_TASKS:
                    raise ValueError('Workflow would exceed board capacity')
                ids = {step['key']:uuid.uuid4().hex for step in plan['steps']}
                created = _now()
                tasks.extend({'id':ids[step['key']],'created':created,'title':step['title'],
                              'brief':step['brief'],'state':'todo','deps':[ids[d] for d in step['deps']]}
                             for step in plan['steps'])
                ident = ids[plan['steps'][0]['key']]
            elif action == 'deleteTask':
                row = _find(tasks,payload.get('id'))
                if any(row['id'] in t['deps'] for t in tasks) or any(r['task']==row['id'] for r in decisions+artifacts):
                    raise ValueError('Remove dependent links, decisions and artifacts first')
                tasks.remove(row)
            elif action == 'addDecision':
                task = _find(tasks,payload.get('task'))
                decisions.append({'id':ident,'task':task['id'],'title':_text(payload.get('title'),160,True),'reason':_text(payload.get('reason'),12000,True),'created':_now()})
            elif action == 'addArtifact':
                task = _find(tasks,payload.get('task')); path = _text(payload.get('path'),1024,True)
                artifacts.append({'id':ident,'task':task['id'],'path':path,'created':_now(),**fingerprint(self.root,path)})
            elif action in ('deleteDecision','deleteArtifact'):
                rows = decisions if action == 'deleteDecision' else artifacts
                rows.remove(_find(rows,payload.get('id')))
            else: raise ValueError('Unknown OPUS action')
            data['revision'] += 1
            self._write(data)
            return {'id':ident, 'board':self.snapshot()}

    def compare(self, item):
        row = _find(self.snapshot()['artifacts'],item)
        try: current = fingerprint(self.root,row['path'])
        except (OSError,ValueError) as exc: return {'state':'unavailable','error':str(exc)}
        return {'state':'same' if current['sha256']==row['sha256'] else 'changed', 'baseline':row['sha256'], 'current':current['sha256'], 'baselineSize':row['size'], 'currentSize':current['size']}

    def export_workflow(self):
        """Portable copy of plan only: no IDs, statuses, paths, or run receipts."""
        tasks = self.snapshot()['tasks']
        keys = {t['id']:f's{i+1}' for i,t in enumerate(tasks)}
        return serialize_template('Project workflow',[{'key':keys[t['id']],'title':t['title'],
            'brief':t['brief'],'deps':[keys[d] for d in t['deps']]} for t in tasks])

    def workflow(self, task):
        """Reusable instructions only: no dependencies, status, files or execution."""
        row = _find(self.snapshot()['tasks'], task)
        return {'title': row['title'][:100], 'text': 'Task: '+row['title']+('\n\n'+row['brief'] if row['brief'] else '')}

    def prepare(self, task):
        row = _find(self.snapshot()['tasks'],task)
        if row['blocked'] or row['state']=='done': raise ValueError('Task is blocked or already marked done')
        return 'Task: '+row['title']+('\n\n'+row['brief'] if row['brief'] else '')
