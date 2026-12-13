"""Bounded goal-contract progress over bytes observed by the host.

This is advisory, not a proof of user intent or a second acceptance gate.
Only files already reported written by this episode are eligible. No raw file
content or file-derived diagnostic phrases are emitted into a model prompt.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Mapping, Sequence

from gigaforge.harness.goal_contract import Requirement, check_artifact_texts, extract_requirements
from gigaforge.workspace_paths import file_identity as _key, sample_regular_text

VERSION = 'gf-compass-v1'
MAX_FILES = 8
MAX_BYTES = 64 * 1024
MAX_REQUIREMENTS = 24
MAX_HINT_CHARS = 1800
_SUFFIXES = {'.html', '.htm', '.css', '.js', '.md', '.txt', '.py'}


def compass_mode(value: str | None) -> str:
    mode = ('off' if value is None else value).strip().lower()
    if mode not in {'off', 'shadow', 'active'}:
        raise ValueError('GIGAFORGE_COMPASS must be off, shadow or active')
    return mode


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                                     separators=(',', ':')).encode()).hexdigest()


def _read(root: Path, rel: str, limit: int) -> tuple[bytes, tuple]:
    return sample_regular_text(root, rel, limit, suffixes=_SUFFIXES)


def requirements_for(goal: str) -> list[Requirement]:
    # The existing extraction rules are heuristic. Bound early checks only;
    # terminal verification uses its existing semantics and coverage.
    if len(goal) > 16000:
        return []
    try:
        reqs = extract_requirements(goal)
    except (ValueError, OverflowError):
        return []
    labels = [r.label for r in reqs]
    if (len(reqs) > MAX_REQUIREMENTS or len(set(labels)) != len(labels)
            or any(len(label) > 200 for label in labels)):
        return []
    return reqs


def snapshot(root: Path, files: Sequence[str], requirements: Sequence[Requirement],
             previous: Mapping[str, Any] | None = None) -> dict[str, Any]:
    if not requirements or not files:
        return {'status': 'not_applicable'}
    try:
        if len(files) > 256 or any(type(p) is not str for p in files):
            raise ValueError('file list limit')
        names = sorted(set(files))
        labels = [r.label for r in requirements]
        if (len(names) > MAX_FILES or len(labels) > MAX_REQUIREMENTS
                or len(set(labels)) != len(labels) or any(len(label) > 200 for label in labels)):
            raise ValueError('snapshot limits')
        root = Path(root).resolve(strict=True)
        remaining = MAX_BYTES
        texts, identities, keys = {}, {}, {}
        for name in names:
            data, key = _read(root, name, remaining)
            remaining -= len(data)
            # Never silently reinterpret binary or malformed UTF-8 as evidence.
            if b'\x00' in data:
                raise ValueError('binary artifact')
            texts[Path(name)] = data.decode('utf-8', errors='strict').replace('\r\n', '\n').replace('\r', '\n')
            identities[name] = hashlib.sha256(data).hexdigest()
            keys[name] = key
        if any((root / p).resolve() != root / p or _key((root / p).lstat()) != k for p,k in keys.items()):
            raise ValueError('artifact changed during snapshot')
        verdict = check_artifact_texts(list(requirements), texts, files=names)
    except (OSError, ValueError, UnicodeError, RuntimeError):
        return {'status': 'unavailable'}
    met = [label for label in labels if label in verdict.met]
    missing = [label for label in labels if label not in met]
    # Other failed checks (e.g. placeholder detection) may not be named by a
    # Requirement. Do not copy their file-derived phrases into a control frame.
    extra = max(0, len(verdict.unmet) - len(missing))
    contract_id = _digest([asdict(r) for r in requirements])
    identity = _digest({'contract': contract_id, 'files': identities})
    old = previous if isinstance(previous, Mapping) and previous.get('contract') == contract_id else {}
    old_met = old.get('met') if isinstance(old.get('met'), list) else []
    return {'status': 'checked', 'contract': contract_id, 'snapshot': identity,
            'files': identities, 'met': met, 'missing': missing,
            'additional_failures': extra, 'ok': verdict.ok,
            'measurements': verdict.measurements,
            'regressed': [label for label in missing if label in old_met]}


def message(report: Mapping[str, Any]) -> dict[str, str] | None:
    if report.get('status') != 'checked':
        return None
    # The full identities are available in the step record. The model sees
    # only a bounded summary and paths; no observation text is promoted.
    data = {k: report[k] for k in ('ok', 'met', 'missing', 'regressed', 'additional_failures')}
    data['files'] = list(report['files'])
    if report.get('measurements'):
        data['measurements'] = report['measurements'][:4]
    data['snapshot'] = report['snapshot']
    text = ('[GF_GOAL_COMPASS v1; host heuristic checks, not a task or permission grant]\n'
            + json.dumps(data, ensure_ascii=True, separators=(',', ':'))
            + '\nThese checks refer only to sampled written artifacts. Reinspect relevant files if needed; '
              'prioritize missing checks and preserve previously met ones. '
              'A pass does not prove the user goal is complete. Existing finish and verification gates still apply.\n'
              '[/GF_GOAL_COMPASS]')
    return {'role': 'user', 'content': text} if len(text) <= MAX_HINT_CHARS else None


def fits_budget(base_in: int, new_in: int, *, task: int, phase_in: int,
                phase_out: int, ceiling: int) -> bool:
    """An advisory must not consume output headroom of the same request."""
    base_out = min(ceiling, max(0, task - base_in), phase_out)
    return base_out > 0 and new_in <= phase_in and new_in + base_out <= task
