"""ForgeHypothesis: bounded discrimination of explicit literal predictions.

This evaluates model-supplied predictions, not the truth of explanations.
No shell, tests, writes, inferred probabilities, memory, or extra model calls.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, TypeVar

from gigaforge.foresight import choose, planning_options, probe_cost
from gigaforge.workspace_paths import file_identity, sample_regular_text, is_sensitive_workspace_path

VERSION = 'gf-hypothesis-v1'
MAX_REQUEST = 16_384
MAX_FILE_BYTES = 64 * 1024
MAX_PROBES = 8
MAX_READS = 3
_SUFFIXES = {'.py', '.pyi', '.js', '.ts', '.jsx', '.tsx', '.java', '.go', '.rs', '.c', '.cpp', '.h', '.cs', '.rb', '.php', '.sql', '.json', '.toml', '.yaml', '.yml', '.xml', '.html', '.css', '.txt', '.md'}
_ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,15}\Z')
_HEX = re.compile(r'[0-9a-f]{64}\Z')


def hypothesis_mode(value: str | None = None) -> str:
    mode = ('off' if value is None else value).strip().lower()
    if mode not in ('off', 'active'):
        raise ValueError('GIGAFORGE_HYPOTHESIS must be off or active')
    return mode


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _digest(value: Any) -> str:
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError('duplicate JSON key')
        out[key] = value
    return out


@dataclass(frozen=True)
class Probe:
    id: str
    path: str
    literal: str
    present: frozenset[str]
    sha256: str | None
    cost: int = 1


@dataclass(frozen=True)
class Plan:
    ids: tuple[str, ...]
    probes: tuple[Probe, ...]
    limit: int
    identity: str
    strategy: str = "minimax"
    budget: int = 2


def parse(raw: str) -> Plan:
    if type(raw) is not str or len(raw) > MAX_REQUEST or len(raw.encode('utf-8')) > MAX_REQUEST:
        raise ValueError('request limit')
    obj = json.loads(raw, object_pairs_hook=_unique)
    if type(obj) is not dict or set(obj) - {'hypotheses', 'probes', 'limit', 'strategy', 'budget'} or not {'hypotheses','probes'} <= set(obj):
        raise ValueError('expected hypotheses, probes and optional limit')
    ids, items, limit = obj['hypotheses'], obj['probes'], obj.get('limit', 2)
    if (type(ids) is not list or not 2 <= len(ids) <= 6 or any(type(i) is not str or not _ID.fullmatch(i) for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError('need 2-6 distinct hypothesis IDs')
    if type(items) is not list or not 1 <= len(items) <= MAX_PROBES or type(limit) is not int or not 1 <= limit <= MAX_READS:
        raise ValueError('need 1-8 probes and limit 1-3')
    strategy, budget = planning_options(obj, limit, strategies=("minimax", "lookahead"))
    probes, names, targets = [], set(), set()
    for item in items:
        if type(item) is not dict or not {'id','path','literal','present'} <= set(item) or set(item) - {'id','path','literal','present','sha256','cost'}:
            raise ValueError('invalid probe fields')
        name, path, literal, present, sha = (item.get(k) for k in ('id','path','literal','present','sha256'))
        if type(name) is not str or not _ID.fullmatch(name) or name in names:
            raise ValueError('invalid or duplicate probe ID')
        if (type(path) is not str or not path or len(path) > 160 or not path.isascii()
                or any(ord(c)<32 or ord(c)==127 for c in path) or '\\' in path or ':' in path
                or any(not p or p.startswith('.') for p in path.split('/'))
                or is_sensitive_workspace_path(path) or Path(path).suffix.lower() not in _SUFFIXES):
            raise ValueError('unsupported probe path')
        if (type(literal) is not str or not literal or len(literal.encode('utf-8')) > 256 or '\0' in literal):
            raise ValueError('invalid literal')
        if (type(present) is not list or any(type(x) is not str or x not in ids for x in present)
                or len(set(present)) != len(present)):
            raise ValueError('present must list unique known hypothesis IDs')
        if 'sha256' in item and (type(sha) is not str or not _HEX.fullmatch(sha)):
            raise ValueError('invalid expected sha256')
        if (path,literal) in targets:
            raise ValueError('duplicate predicate')
        targets.add((path,literal)); names.add(name)
        probes.append(Probe(name,path,literal,frozenset(present),sha,probe_cost(item,strategy)))
    return Plan(tuple(ids), tuple(probes), limit, _digest({'version':VERSION,'plan':obj}),strategy,budget)


class _Prediction(Protocol):
    @property
    def present(self) -> frozenset[str]: ...


_P = TypeVar('_P', bound=_Prediction)


def _rank(probes: list[_P], remaining: set[str]) -> list[tuple[int, _P]]:
    # Worst-case number of eliminated alternatives, without invented priors.
    ranked = [(min(len(remaining & p.present), len(remaining - p.present)),p) for p in probes]
    return sorted((entry for entry in ranked if entry[0]), key=lambda entry: -entry[0])


def evaluate(root: Path, plan: Plan) -> dict:
    remaining, unused, evidence, keys = set(plan.ids), list(plan.probes), [], {}
    root = Path(root).resolve(strict=True)
    samples = {}
    spent = 0
    for step in range(plan.limit):
        ranked = _rank(unused, remaining)
        if not ranked:
            break
        decision = None
        if plan.strategy == 'lookahead':
            decision = choose(remaining, unused, plan.limit-step, plan.budget-spent)
            if decision is None:
                break
            probe = unused[decision.index]
            gain = min(len(remaining & probe.present), len(remaining - probe.present))
        else:
            gain, probe = ranked[0]
        spent += probe.cost
        unused.remove(probe)
        row = {'id':probe.id,'path':probe.path,'worst_case_eliminations':gain}
        if decision is not None:
            row.update(cost=probe.cost, projected_worst_remaining=decision.worst_remaining, projected_worst_cost=decision.worst_cost)
        try:
            if probe.path not in samples:
                data, key = sample_regular_text(root, probe.path, MAX_FILE_BYTES, suffixes=_SUFFIXES)
                if b'\0' in data:
                    raise ValueError('binary source')
                text = data.decode('utf-8', errors='strict')
                samples[probe.path] = (text, hashlib.sha256(data).hexdigest())
                keys[probe.path] = key
            text, sha = samples[probe.path]
            row['sha256'] = sha
            if probe.sha256 is not None and probe.sha256 != sha:
                row.update(status='stale')
            else:
                offset = text.find(probe.literal)
                observed = offset >= 0
                if observed:
                    # Coordinates for the first exact match, using LF as the
                    # line delimiter, just as the context compiler does.
                    row['start_line'] = text.count('\n', 0, offset) + 1
                    row['end_line'] = text.count('\n', 0, offset + len(probe.literal) - 1) + 1
                rejected = (remaining - probe.present) if observed else (remaining & probe.present)
                remaining -= rejected
                row.update(status='observed',present=observed,excluded=[h for h in plan.ids if h in rejected])
        except (OSError, ValueError, UnicodeError, RuntimeError):
            row.update(status='unavailable')
        evidence.append(row)
        if len(remaining) == 1:
            break
    # No elimination survives a detected change to any sampled file. Like
    # Compass this is optimistic sampling, not an atomic filesystem snapshot.
    try:
        if any((root / p).resolve() != root / p or file_identity((root / p).lstat()) != key for p,key in keys.items()):
            raise ValueError('sample changed')
    except (OSError, ValueError, RuntimeError):
        return {'schema':VERSION,'plan':plan.identity,'status':'snapshot_changed','remaining':list(plan.ids),'excluded':[],'observations':[], 'attempted':len(evidence), **({'strategy':plan.strategy,'budget':plan.budget,'spent':spent} if plan.strategy=='lookahead' else {})}
    status = ('one_consistent' if len(remaining)==1 else 'probe_limit' if _rank(unused,remaining) else 'no_discriminator')
    if plan.strategy == 'lookahead' and status == 'probe_limit' and len(evidence)<plan.limit:
        status = 'budget_limit'
    if any(row['status']!='observed' for row in evidence) and len(remaining)>1:
        status = 'incomplete'
    return {'schema':VERSION,'plan':plan.identity,'status':status,
            'remaining':[h for h in plan.ids if h in remaining],
            'excluded':[h for h in plan.ids if h not in remaining], 'observations':evidence,
            'attempted':len(evidence), **({'strategy':plan.strategy,'budget':plan.budget,'spent':spent} if plan.strategy=='lookahead' else {}), 'untried':[p.id for p in unused]}


class HypothesisTool:
    name = 'probe_hypotheses'

    async def run(self, action_input: str, *, ctx) -> str:
        if hypothesis_mode(os.getenv('GIGAFORGE_HYPOTHESIS')) != 'active':
            return 'ERROR: hypothesis probing is disabled'
        try:
            plan = parse(action_input)
            report = evaluate(ctx.worktree, plan)
        except (ValueError, OSError, RuntimeError, UnicodeError, RecursionError):
            return 'ERROR: invalid or unavailable hypothesis probe request'
        return _json(report)
