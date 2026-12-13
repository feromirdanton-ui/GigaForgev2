"""Local context staging for SYNAPSE; never reads or sends file contents."""
from pathlib import Path
from gigaforge.workspace_paths import workspace_regular_file


def project_attachment(root: Path, relative: str) -> Path:
    """Accept only existing regular files at explicit non-aliased project paths."""
    return workspace_regular_file(root, relative)


def relative_attachment(root: Path, path: str) -> str:
    """Metadata only; external attachments intentionally have no project key."""
    try:
        return Path(path).relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return ''


class RunObservation:
    """Bounded projection of an actual live run, independent of transcript eviction.

    This is UI metadata; it never creates execution state, estimates progress,
    or claims verification. It is reset on explicit conversation/workspace changes.
    """
    def __init__(self):
        from collections import deque
        self._rows = deque(maxlen=40)
        self.reset()

    def reset(self):
        self.known = False
        self.task = ''
        self._rows.clear()
        self.counts = {'step': 0, 'tool': 0, 'error': 0}
        self.plan = []
        self.report = None

    def begin(self, prompt):
        self.reset()
        self.known = True
        self.task = str(prompt or '').strip()[:300]

    def accept(self, row):
        if not self.known or not isinstance(row, dict):
            return
        kind = str(row.get('kind') or '')
        data = row.get('data') or {}
        if not isinstance(data, dict):
            data = {}
        if kind == 'step' and data.get('event') == 'pipeline.plan' and isinstance(data.get('plan'), list):
            self.plan = [p.strip()[:200] for p in data['plan'] if isinstance(p,str) and p.strip()][:24]
        if kind == 'say' and data.get('completion_report') is True and data.get('task_mode') in ('agent','goal'):
            # Keep just the evidence fields used by the observatory, not the whole report/diff.
            checks = data.get('checks') if isinstance(data.get('checks'),list) else []
            files = data.get('files') if isinstance(data.get('files'),list) else []
            self.report = {'completion_report': True, 'task_mode': data['task_mode'],
                'verification_status': str(data.get('verification_status') or '')[:60],
                'accepted': data.get('accepted') if isinstance(data.get('accepted'),bool) else None,
                'checks': [{'status': str(c.get('status') or '')[:60], 'required': c.get('required') is not False} if isinstance(c,dict) else {} for c in checks],
                'files': [{} for _ in files]}
        if kind in self.counts:
            self.counts[kind] += 1
            self._rows.append({'kind':kind,
                'title':str(data.get('event') or data.get('node') or data.get('name') or kind).strip()[:100],
                'detail':str(row.get('text') or '').strip()[:300]})

    def snapshot(self, running=False):
        return {'known':self.known, 'running':bool(running), 'task':self.task,
                'rows':[dict(row) for row in reversed(self._rows)], 'counts':dict(self.counts),
                'report':self.report, 'plan':list(self.plan), 'live':True}
