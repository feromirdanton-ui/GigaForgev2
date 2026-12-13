"""Explicit, local workspace library. No execution state, credentials or file contents.

Drafts are conversation-bound, templates are project-bound text, bookmarks are
navigation only. Nothing here automatically sends, opens or modifies a file.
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
from .synapse_context import project_attachment, relative_attachment

PAGES = frozenset({'overview','forge','explore','orchestrate','files','agents','monitoring','settings','intellectus'})
KINDS = frozenset({'draft','template','bookmark'})
MAX_ITEMS = 48
MAX_TEXT = 24000
MAX_BYTES = 8 * 1024 * 1024
_LOCK = threading.RLock()


def _string(value, limit, field):
    if not isinstance(value, str) or len(value) > limit or '\x00' in value:
        raise ValueError(f'Invalid {field}')
    # Reject isolated surrogate code points, which cannot round-trip in UTF-8.
    value.encode('utf-8')
    return value


def _session(value):
    value = _string(value, 64, 'chat')
    if value and not re.fullmatch(r'[A-Za-z0-9_-]+', value):
        raise ValueError('Invalid chat')
    return value


class WorkspaceLibrary:
    def __init__(self, root: Path, storage: Path | None = None):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError('Project is not a directory')
        key = hashlib.sha256(os.path.normcase(str(self.root)).encode('utf-8')).hexdigest()
        base = Path(storage) if storage is not None else _preferences_path().parent / 'cognitio'
        self.path = base / (key + '.json')
        self.key = key

    def _read(self):
        if not self.path.exists() and not self.path.is_symlink():
            return []
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError('Invalid library file')
        with self.path.open('rb') as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError('Library size limit exceeded')
        data = json.loads(raw)
        if not isinstance(data, dict) or data.get('version') != 1 or data.get('project') != self.key:
            raise ValueError('Invalid library schema/project')
        rows = data.get('items')
        if not isinstance(rows, list) or len(rows) > MAX_ITEMS:
            raise ValueError('Invalid library items')
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'),str) or not re.fullmatch(r'[a-f0-9]{32}', row['id']) or row['id'] in seen:
                raise ValueError('Invalid library item ID')
            seen.add(row['id'])
            if not isinstance(row.get('kind'),str) or not isinstance(row.get('page'),str) or row.get('kind') not in KINDS or row.get('page') not in PAGES or type(row.get('focus')) is not bool:
                raise ValueError('Invalid library item')
            for k, limit in [('title',100),('text',MAX_TEXT),('file',1024),('created',40)]:
                _string(row.get(k),limit,k)
            _session(row.get('chat'))
            paths = row.get('attachments')
            if not isinstance(paths,list) or len(paths)>8:
                raise ValueError('Invalid attachments')
            for path in paths: _string(path,1024,'attachment')
            if len(set(paths)) != len(paths): raise ValueError('Duplicate attachments')
            if row['kind'] != 'draft' and (paths or row['chat']): raise ValueError('Unexpected scoped data')
            if row['kind'] == 'bookmark' and row['text']: raise ValueError('Unexpected bookmark text')
            if row['kind'] != 'bookmark' and row['file']: raise ValueError('Unexpected file')
        return rows

    def _write(self, rows):
        raw = json.dumps({'version':1,'project':self.key,'items':rows}, ensure_ascii=False, indent=2).encode('utf-8')
        atomic_store_write(self.path, raw, limit=MAX_BYTES, label='COGNITIO')

    def items(self):
        with _LOCK: return self._read()

    def save(self, kind, title, text, chat, attachments, page, focus, file=''):
        if kind not in KINDS or page not in PAGES or type(focus) is not bool: raise ValueError('Invalid type or page')
        title = _string(title,100,'title').strip()
        if not title: raise ValueError('Title is required')
        text = _string(text,MAX_TEXT,'text')
        chat = _session(chat)
        paths = []
        if kind == 'draft':
            if len(attachments)>8: raise ValueError('Attachment limit exceeded')
            for raw in attachments:
                rel = relative_attachment(self.root,raw)
                if not rel: raise ValueError('External attachments cannot be saved in drafts')
                project_attachment(self.root,rel)
                if rel not in paths: paths.append(rel)
            if not text.strip() and not paths: raise ValueError('Empty draft')
        elif kind == 'template':
            if not text.strip(): raise ValueError('Empty template')
            chat = ''
        else:
            text = ''; chat = ''
            if file: project_attachment(self.root,file)
        row = {'id':uuid.uuid4().hex,'kind':kind,'title':title,'text':text,'chat':chat,
               'attachments':paths,'page':page,'focus':focus,'file':file if kind=='bookmark' else '',
               'created':datetime.now(timezone.utc).isoformat(timespec='seconds')}
        with _LOCK, store_transaction(self.path):
            rows=self._read()
            if len(rows)>=MAX_ITEMS: raise ValueError('Library is full; delete an item first')
            self._write([row,*rows])
        return row

    def delete(self, item_id):
        with _LOCK, store_transaction(self.path):
            rows=self._read(); remaining=[r for r in rows if r['id']!=item_id]
            if len(remaining)==len(rows): raise ValueError('Item no longer exists')
            self._write(remaining)

    def prepare(self, item_id, chat, *, busy=False, occupied=False, limit=8):
        """Validate all paths before returning a restore plan; no partial restores."""
        row = next((r for r in self.items() if r['id']==item_id),None)
        if row is None: raise ValueError('Item no longer exists')
        if busy: raise ValueError('Wait for the current task to finish')
        if row['kind']=='draft' and row['chat']!=_session(chat): raise ValueError('Draft belongs to another chat')
        if row['kind']!='bookmark' and occupied: raise ValueError('Clear or save the current draft and attachments first')
        if len(row['attachments'])>limit: raise ValueError('Attachment limit exceeded')
        paths=[str(project_attachment(self.root,p)) for p in row['attachments']]
        if row['file']: project_attachment(self.root,row['file'])
        return {**row,'resolved':paths}
