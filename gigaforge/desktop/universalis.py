"""Durable Living Canvas references; contents and permissions remain elsewhere."""
from __future__ import annotations

from pathlib import Path

from .intellectus import WorkspacePins, _PIN_LOCK, _pin_rows, PIN_STORE_LIMIT
from .preferences import _preferences_path
from .synapse_context import project_attachment
from .workspace_store import atomic_store_write, store_transaction
import json

CANVAS_LIMIT = 4
KINDS = frozenset(('file', 'mission', 'session', 'run'))


def canvas_rows(rows):
    clean = _pin_rows(rows)
    if len(clean) > CANVAS_LIMIT or any(r['kind'] not in KINDS for r in clean):
        raise ValueError('Canvas supports up to four files, missions, sessions or runs')
    return clean


class LivingCanvas(WorkspacePins):
    """Independent, revisioned layout. Only ordered references are persisted."""
    def __init__(self, root: Path, storage: Path | None = None):
        super().__init__(root, storage if storage is not None else _preferences_path().parent / 'universalis')

    def _read(self):
        data = super()._read()
        data['rows'] = canvas_rows(data['rows'])
        return data

    def snapshot(self):
        return {**super().snapshot(), 'project': self.key}

    def save(self, project, revision, rows):
        if project != self.key:
            raise ValueError('Canvas belongs to another project')
        with _PIN_LOCK, store_transaction(self.path):
            previous = self._read()
            if type(revision) is not int or previous['revision'] != revision or revision >= 2**31-1:
                raise ValueError('Canvas revision changed; reload')
            clean = canvas_rows(rows)
            existing = {r['key'] for r in previous['rows']}
            for row in clean:
                if row['kind'] == 'file' and row['key'] not in existing:
                    project_attachment(self.root, row['id'])
            result = {'revision': revision+1, 'rows': clean, 'project': self.key}
            raw = json.dumps({'version': 1, **result}, ensure_ascii=False, indent=2).encode()
            atomic_store_write(self.path, raw, limit=PIN_STORE_LIMIT, label='UNIVERSALIS')
            return result


def record_preview(root: Path, kind: str, ident: str, *, board=None, library=None) -> dict:
    """Explicit, read-only view of a saved instruction, never a restore or launch."""
    from .opus import MissionBoard
    from .cognitio import WorkspaceLibrary
    if kind not in ('mission', 'session'):
        raise ValueError('Unsupported canvas record')
    canvas_rows([{'kind': kind, 'id': ident, 'title': 'Record'}])
    if kind == 'mission':
        rows = (board or MissionBoard(root)).snapshot()['tasks']
        field = 'brief'
    else:
        rows = (library or WorkspaceLibrary(root)).items()
        field = 'text'
    row = next((r for r in rows if r['id'] == ident), None)
    if row is None:
        raise ValueError('Saved record is unavailable')
    text = row[field]
    if kind == 'session' and row['kind'] == 'bookmark':
        text = f"Workspace: {row['page']}\nFile: {row['file'] or '—'}\nFocus: {'on' if row['focus'] else 'off'}"
    if not text:
        return {'path': ident, 'kind': 'metadata', 'size': 0, 'reason': 'No saved instruction'}
    return {'path': ident, 'kind': 'text', 'text': text, 'size': len(text.encode('utf-8')), 'truncated': False}
