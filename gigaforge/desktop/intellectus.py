"""Read-only project projections and bounded artifact previews for INTELLECTUS."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import struct
import threading
from pathlib import Path

from .sapientia import timeline
from .cognitio import WorkspaceLibrary, PAGES
from .opus import MissionBoard
from .synapse_context import project_attachment
from .preferences import _preferences_path
from .workspace_store import atomic_store_write, store_transaction
from .document_preview import DOCUMENT_LIMIT, extract_document
from gigaforge.workspace_paths import is_sensitive_workspace_path, read_workspace_bytes

TEXT_LIMIT = 64 * 1024
PNG_LIMIT = 2 * 1024 * 1024
TEXT_SUFFIXES = frozenset('txt md markdown py js ts jsx tsx qml json jsonl yaml yml toml ini cfg css html htm xml csv tsv glsl frag vert c cpp h hpp rs go java sh bat ps1 sql rst log diff patch svg'.split())


def next_actions(tasks: list, runs: list, *, execution_available: bool) -> list:
    """Explainable navigation only. Latest stored receipt per mission, never a launch.

    No suggestion of a fresh execution when receipts are unavailable. Older runs
    remain accessible in the history. Manual board status is never changed.
    """
    if not execution_available:
        return []
    latest = {}
    for r in runs:  # ORCHESTRA supplies newest first
        latest.setdefault(r.get('task'), r)
    actions = []
    for t in tasks:
        ident = t['id']
        run = latest.get(ident)
        state = run.get('displayState') if run else None
        review = run.get('review') if run else None
        # Outstanding execution evidence has priority even for manually done tasks.
        if run and state in ('running', 'unconfirmed'):
            kind, priority = state, 0 if state == 'running' else 1
        elif run and state in ('ended', 'runtime_error') and review == 'unreviewed':
            kind, priority = 'review', 2
        elif run and review == 'changes_requested':
            kind, priority = 'revision', 3
        elif run and review == 'accepted' and t['state'] != 'done':
            kind, priority = 'accepted', 4
        elif t['state'] != 'done' and not t['blocked']:
            kind, priority = 'ready', 5
        else:
            continue
        # Only count currently blocked tasks for which this is the sole blocker.
        unlocks = sum(other['blocked'] == [ident] for other in tasks)
        actions.append({'task':ident,'title':t['title'],'kind':kind,
                        'run':run['id'] if kind not in ('ready','accepted') else '',
                        'unlocks':unlocks,'layer':t['layer'],'priority':priority})
    actions.sort(key=lambda a:(a['priority'], -a['unlocks'], a['layer'], a['title'].casefold(), a['task']))
    return actions[:12]


def project_view(root: Path, execution: dict) -> dict:
    """Independent failures stay unknown rather than being presented as empty data."""
    errors = {}
    board = sessions = None
    result = {'tasks': [], 'artifacts': [], 'sessions': [], 'runs': [], 'recommendations': []}
    try:
        board = MissionBoard(root).snapshot()
        result['boardRevision'] = board['revision']
        result['boardProject'] = board['project']
        result['tasks'] = [{k: t[k] for k in ('id', 'title', 'state', 'blocked', 'layer', 'deps') } for t in board['tasks']]
        result['artifacts'] = [{k: a[k] for k in ('id', 'task', 'path', 'size')} for a in board['artifacts']]
        result['decisions'] = len(board['decisions'])
        result['recommendations'] = [t['id'] for t in sorted(result['tasks'], key=lambda t: t['layer']) if not t['blocked'] and t['state'] != 'done']
    except (OSError, ValueError, UnicodeError) as exc:
        errors['board'] = str(exc)
    try:
        sessions = WorkspaceLibrary(root).items()
        result['sessions'] = [{k: s[k] for k in ('id','title','kind','chat','page','file')} for s in sessions]
    except (OSError, ValueError, UnicodeError) as exc:
        errors['sessions'] = str(exc)
    if execution.get('ok'):
        result['runs'] = [{k: r.get(k) for k in ('id', 'title', 'task', 'displayState', 'review', 'session')} for r in execution.get('runs', [])]
        if execution.get('warning'):
            errors['executionWarning'] = str(execution['warning'])
    else:
        errors['execution'] = str(execution.get('error') or 'Execution records unavailable')
    result['nextActions'] = next_actions(result['tasks'], result['runs'], execution_available=bool(execution.get('ok') and not execution.get('warning')) and board is not None)
    result['timeline'] = timeline(board, sessions, execution)
    result['errors'] = errors
    return result


def artifact_preview(root: Path, relative: str) -> dict:
    """Explicit, read-only disk snapshot. Never executes markup or loads external URLs."""
    path = project_attachment(root, relative)
    suffix = path.suffix.casefold().lstrip('.')
    size = path.stat().st_size
    result = {'path': relative, 'size': size, 'kind': 'metadata'}
    if suffix in ('docx','pdf'):
        if size > DOCUMENT_LIMIT:
            return {**result, 'reason':'Document exceeds 4 MiB preview limit'}
        raw, identity = read_workspace_bytes(root, relative, DOCUMENT_LIMIT)
        return {**result, 'size':identity[3], **extract_document(raw, suffix)}
    if suffix not in TEXT_SUFFIXES and suffix != 'png':
        return result
    if suffix == 'png' and size > PNG_LIMIT:
        return {**result, 'reason': 'PNG exceeds 2 MiB'}
    raw, identity = read_workspace_bytes(root, relative, PNG_LIMIT if suffix == 'png' else TEXT_LIMIT,
                                         prefix=suffix != 'png')
    result['size'] = identity[3]
    if suffix == 'png':
        if len(raw) > PNG_LIMIT or len(raw) < 33 or raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[12:16] != b'IHDR':
            return {**result, 'reason': 'Unsupported PNG header or size'}
        w, h = struct.unpack('>II', raw[16:24])
        if not (0 < w <= 4096 and 0 < h <= 4096 and w*h <= 8_000_000):
            return {**result, 'reason': 'PNG dimensions exceed preview limits'}
        return {**result, 'kind':'image', 'width':w, 'height':h, 'source':'data:image/png;base64,' + base64.b64encode(raw).decode('ascii')}
    if b'\x00' in raw:
        return {**result, 'reason':'Binary data'}
    truncated = result['size'] > len(raw)
    try:
        import codecs
        text = codecs.getincrementaldecoder('utf-8-sig')().decode(raw[:TEXT_LIMIT], final=not truncated)
    except UnicodeError:
        return {**result, 'reason':'Not UTF-8'}
    return {**result, 'kind':'text', 'text':text, 'truncated':truncated}

# Durable, project-scoped navigation metadata. No file contents, execution state,
# tokens, prompts or snapshots of unsaved editors are persisted by this store.
_PIN_LOCK = threading.RLock()
PIN_LIMIT = 8
PIN_STORE_LIMIT = 32768


def _pin_rows(rows):
    if not isinstance(rows, list) or len(rows) > PIN_LIMIT:
        raise ValueError('Invalid workspace tab count')
    result, seen = [], set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError('Invalid workspace tab')
        kind, ident, title = (row.get(k) for k in ('kind', 'id', 'title'))
        if not all(isinstance(v, str) for v in (kind, ident, title)):
            raise ValueError('Invalid workspace tab fields')
        if not title.strip() or len(title) > 160 or not ident or len(ident) > 1024 or any(ord(c) < 32 or ord(c) == 127 for c in ident+title):
            raise ValueError('Invalid workspace tab text')
        if kind == 'page':
            if ident not in PAGES: raise ValueError('Unknown workspace page')
        elif kind == 'file':
            if ('\\' in ident or ':' in ident or any(p.casefold() in {'', '.', '..', '.git', '.gigaforge'} for p in ident.split('/')) or is_sensitive_workspace_path(ident)):
                raise ValueError('Invalid workspace file reference')
        elif kind == 'chat':
            if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', ident): raise ValueError('Invalid conversation reference')
        elif kind in ('mission','session','run'):
            if not re.fullmatch(r'[0-9a-f]{32}', ident): raise ValueError('Invalid saved object reference')
        else:
            raise ValueError('Unknown workspace tab type')
        k = kind + ':' + ident
        if k in seen: raise ValueError('Duplicate workspace tab')
        seen.add(k)
        result.append({'key':k, 'kind':kind, 'id':ident, 'title':title.strip()})
    return result


class WorkspacePins:
    def __init__(self, root: Path, storage: Path | None = None):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir(): raise ValueError('Project is not a directory')
        self.key = hashlib.sha256(os.path.normcase(str(self.root)).encode()).hexdigest()
        base = Path(storage) if storage is not None else _preferences_path().parent / 'intellectus'
        self.path = base / (self.key+'.json')

    def _read(self):
        if not self.path.exists() and not self.path.is_symlink():
            return {'revision':0,'rows':[]}
        if self.path.is_symlink() or not self.path.is_file(): raise ValueError('Invalid workspace tab file')
        with self.path.open('rb') as f: raw = f.read(PIN_STORE_LIMIT+1)
        if len(raw)>PIN_STORE_LIMIT: raise ValueError('Workspace tab store exceeds limit')
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get('version')!=1 or data.get('project')!=self.key or type(data.get('revision')) is not int or not 0 <= data['revision'] < 2**31:
            raise ValueError('Invalid workspace tab store schema')
        return {'revision':data['revision'], 'rows':_pin_rows(data.get('rows'))}

    def snapshot(self):
        with _PIN_LOCK: return self._read()

    def save(self, revision, rows):
        with _PIN_LOCK, store_transaction(self.path):
            previous = self._read()
            if type(revision) is not int or revision!=previous['revision']: raise ValueError('Workspace tabs changed; reload')
            clean = _pin_rows(rows)
            # Stale references remain removable; new file pins must be valid now.
            existing = {r['key'] for r in previous['rows']}
            for row in clean:
                if row['kind']=='file' and row['key'] not in existing:
                    project_attachment(self.root,row['id'])
            result = {'revision':revision+1,'rows':clean}
            raw = json.dumps({'version':1,'project':self.key,**result},ensure_ascii=False,indent=2).encode()
            atomic_store_write(self.path, raw, limit=PIN_STORE_LIMIT, label='INTELLECTUS')
            return result
