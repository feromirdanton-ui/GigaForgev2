"""ForgeTransactions: verified, model-free composition and explicit Git publication.

Only trusted repositories, patches and checks. Git clones are not sandboxes.
A publication creates a new proposal ref, never updates a checked-out branch.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from gigaforge.portfolio import (Check, Config, MAX_PATCH, _allowed, _checks,
                                 _clone, _git, _json, _validate)
from gigaforge.evidence_receipts import acceptance_receipt, portfolio_receipt

MAX_PARTS = 16
MAX_REPORT = 16 * MAX_PATCH
PREFIX = 'refs/gigaforge/transactions/'


def _oid(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', value):
        raise ValueError('invalid Git object identity')
    return value


def _name(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,79}', value):
        raise ValueError('invalid transaction or fragment name')
    return value


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(path: Path, limit: int) -> bytes:
    with path.open('rb') as f:
        data = f.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError('empty or oversized input')
    return data


@dataclass(frozen=True)
class Fragment:
    name: str
    patch: bytes
    allowed: tuple[str, ...]
    sha256: str
    expected_tree: str | None = None  # optional, only for one canonical portfolio winner


@dataclass(frozen=True)
class Transaction:
    repo: Path
    output: Path
    name: str
    base: str
    task: str
    allowed: tuple[str, ...]
    checks: tuple[Check, ...]
    fragments: tuple[Fragment, ...]
    timeout: int = 300


def _strings(value) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not value or any(type(x) is not str or not x or '\x00' in x for x in value):
        raise ValueError('expected nonempty string array')
    return tuple(value)


def _config(tx: Transaction, allowed: tuple[str, ...]) -> Config:
    return Config(tx.repo, tx.output, tx.task, 1, 1, 1, allowed, tx.checks, tx.timeout)


def _validate_tx(tx: Transaction) -> None:
    _name(tx.name)
    _oid(tx.base)
    _strings(tx.allowed)
    if type(tx.timeout) is not int or tx.timeout <= 0:
        raise ValueError('invalid timeout')
    _validate(_config(tx, tx.allowed))
    if not 1 <= len(tx.fragments) <= MAX_PARTS:
        raise ValueError('invalid fragment count')
    names = set()
    total = 0
    for part in tx.fragments:
        _name(part.name)
        if part.name in names:
            raise ValueError('duplicate fragment identity')
        names.add(part.name)
        if type(part.patch) is not bytes or not 0 < len(part.patch) <= MAX_PATCH or _sha(part.patch) != part.sha256:
            raise ValueError('fragment integrity check failed')
        total += len(part.patch)
        _strings(part.allowed)
        _validate(_config(tx, part.allowed))
        if any(not _allowed(p, tx.allowed) for p in part.allowed):
            raise ValueError('fragment scope exceeds transaction scope')
        if part.expected_tree is not None:
            _oid(part.expected_tree)
            if len(tx.fragments) != 1:
                raise ValueError('expected tree applies only to a single canonical patch')
    if total > MAX_PATCH:
        raise ValueError('oversized transaction')


def _head(repo: Path) -> str:
    return _oid(_git(repo, 'rev-parse', '--verify', 'HEAD^{commit}').decode().strip())


def _delta(repo: Path, before: str) -> list[str]:
    raw = _git(repo, 'diff', '--cached', '--no-renames', '--raw', '-z', before, '--').split(b'\0')
    if raw[-1] != b'' or (len(raw)-1) % 2:
        raise ValueError('invalid Git delta')
    names = []
    for i in range(0, len(raw)-1, 2):
        header, path = raw[i:i+2]
        old, new, *_ = header[1:].split()
        if (old not in (b'000000', b'100644', b'100755')
                or new not in (b'000000', b'100644', b'100755')
                or (old != new and old != b'000000' and new != b'000000')
                or (old == b'000000' and new == b'100755')):
            raise ValueError('unsupported file mode change')
        name = path.decode('utf-8', 'strict')
        if any(x.lower() in ('.git', '.gigaforge') for x in name.split('/')):
            raise ValueError('protected path')
        names.append(name)
    if not names:
        raise ValueError('empty fragment change')
    return names


def _overlap(a: str, b: str) -> bool:
    # Conservative across case-insensitive filesystems, including file/dir swaps.
    a, b = a.casefold(), b.casefold()
    return a == b or a.startswith(b + '/') or b.startswith(a + '/')


def _save(path: Path, record: dict) -> None:
    _json(path, record)
    if os.name == 'posix':
        fd = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _publish_ref(repo: Path, ref: str, base: str, commit: str) -> None:
    # One atomic ref transaction. HEAD is verified, never changed. The new
    # proposal ref must not exist, even if it is a symbolic reference.
    data = f'start\nverify HEAD {base}\noption no-deref\ncreate {ref} {commit}\nprepare\ncommit\n'.encode('ascii')
    _git(repo, 'update-ref', '--stdin', data=data)


def run(tx: Transaction, *, publish: bool = False) -> dict:
    """Compose disjoint patches and verify the whole tree; optionally publish.

    No auto-rebase, no checkout mutation, no model calls. The complete base
    commit is the conservative read set. Explicit publication is create-only.
    """
    _validate_tx(tx)
    repo, output = tx.repo.resolve(), tx.output.resolve()
    ref = PREFIX + tx.name
    if Path(os.fsdecode(_git(repo, 'rev-parse', '--show-toplevel').strip())).resolve() != repo:
        raise ValueError('source must be the repository root')
    common = Path(os.fsdecode(_git(repo, 'rev-parse', '--git-common-dir').strip()))
    if output.is_relative_to((repo / common).resolve()):
        raise ValueError('output must be outside Git metadata')
    if _head(repo) != tx.base:
        raise ValueError('source HEAD differs from pinned base')
    output.mkdir(parents=True, exist_ok=False)
    target = output / 'transaction.json'
    contract = [dict(argv=list(c.argv), witness=c.witness) for c in tx.checks]
    result = dict(schema='gf-transaction-v1', name=tx.name, base=tx.base,
                  ref=ref, task=tx.task, allowed=list(tx.allowed), checks=contract,
                  timeout=tx.timeout, status='staging', fragments=[], model_calls=0,
                  publication_requested=publish)
    _save(target, result)
    try:
        stage = output / 'stage'
        _clone(repo, tx.base, stage)
        before = _git(stage, 'write-tree').decode().strip()
        claimed: list[str] = []
        for part in tx.fragments:
            _git(stage, 'apply', '--index', '--check', '-', data=part.patch)
            _git(stage, 'apply', '--index', '-', data=part.patch)
            paths = _delta(stage, before)
            if any(not _allowed(p, part.allowed) or not _allowed(p, tx.allowed) for p in paths):
                raise ValueError('fragment writes outside its assigned scope')
            if any(_overlap(p, q) for i, p in enumerate(paths) for q in claimed + paths[:i]):
                raise ValueError('overlapping fragment writes')
            claimed.extend(paths)
            after = _oid(_git(stage, 'write-tree').decode().strip())
            if part.expected_tree is not None and after != part.expected_tree:
                raise ValueError('fragment expected tree mismatch')
            result['fragments'].append(dict(name=part.name, patch_sha256=part.sha256,
                                            allowed=list(part.allowed), paths=paths,
                                            before_tree=before, after_tree=after))
            before = after
            _save(target, result)
        tree = before
        canonical = _git(stage, 'diff', '--cached', '--binary', '--full-index', '--no-renames', '--no-ext-diff', '--no-textconv')
        if not 0 < len(canonical) <= MAX_PATCH:
            raise ValueError('empty or oversized composed patch')
        if tx.fragments[0].expected_tree is not None and canonical != tx.fragments[0].patch:
            raise ValueError('portfolio canonical patch mismatch')
        (output / 'composed.patch').write_bytes(canonical)
        result.update(tree=tree, patch_sha256=_sha(canonical), status='verifying')
        _save(target, result)
        baseline = output / 'baseline'
        _clone(repo, tx.base, baseline)
        logs = output / 'baseline-logs'; logs.mkdir()
        ok, records = _checks(baseline, tx.checks, logs, tx.timeout, baseline=True,
                              tree=_git(baseline, 'write-tree').strip())
        result['baseline'] = records
        if not ok:
            result['status'] = 'baseline_rejected'
            return result
        logs = output / 'candidate-logs'; logs.mkdir()
        ok, records = _checks(stage, tx.checks, logs, tx.timeout, baseline=False, tree=tree.encode())
        result['candidate'] = records
        if not ok:
            result['status'] = 'verification_rejected'
            return result
        result['evidence_vm'] = acceptance_receipt(base=tx.base, task=tx.task,
            allowed=list(tx.allowed), checks=contract, timeout=tx.timeout, tree=tree,
            patch_sha256=result['patch_sha256'], baseline=result['baseline'], candidate=records)
        commit = _oid(_git(stage, '-c', 'user.name=GigaForge', '-c', 'user.email=gigaforge@local',
                           'commit-tree', tree, '-p', tx.base, '-m',
                           f'GigaForge transaction {tx.name}\n\nEvidence: {result["evidence_vm"]["root_sha256"]}').decode().strip())
        _git(stage, 'update-ref', '--no-deref', 'refs/gigaforge/prepared', commit, '0' * len(commit))
        result.update(commit=commit, status='verified')
        if not publish:
            return result
        _publish_prepared(repo, output, result)
        return result
    except BaseException as exc:
        if result['status'] == 'publication_intent':
            # The outcome of a failed or interrupted command may be uncertain.
            result['status'] = 'publication_unknown'
        else:
            result['status'] = 'error'
        result['error'] = f'{type(exc).__name__}: {exc}'[:2000]
        raise
    finally:
        _save(target, result)


def _publish_prepared(repo: Path, output: Path, result: dict, *, before_publish=None) -> None:
    """Shared create-only publication primitive; caller owns report lifecycle."""
    commit, tree, base = result['commit'], result['tree'], result['base']
    _git(repo, 'fetch', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules',
         '--no-auto-gc', '--refmap=', '--', str(output / 'stage'), commit)
    if (_git(repo, 'rev-parse', f'{commit}^{{tree}}').decode().strip() != tree
            or _git(repo, 'rev-list', '--parents', '-n', '1', commit).decode().split() != [commit, base]):
        raise ValueError('imported commit identity mismatch')
    if before_publish is not None:
        before_publish()
    result['publication_requested'] = True
    result['status'] = 'publication_intent'
    _save(output / 'transaction.json', result)
    _publish_ref(repo, result['ref'], base, commit)
    result['status'] = 'published'


def _consistent_receipt(data: dict, output: Path) -> bytes:
    patch = _read(output / 'composed.patch', MAX_PATCH)
    if _sha(patch) != data['patch_sha256']:
        raise ValueError('composed patch digest mismatch')
    receipt = acceptance_receipt(base=_oid(data['base']), task=data['task'],
        allowed=data['allowed'], checks=data['checks'], timeout=data['timeout'],
        tree=_oid(data['tree']), patch_sha256=data['patch_sha256'],
        baseline=data['baseline'], candidate=data['candidate'])
    if receipt != data.get('evidence_vm'):
        raise ValueError('inconsistent transaction receipt')
    return patch


def publish_prepared(repo: Path, output: Path, *, expected_report_sha256: str,
                     before_publish: Callable[[], None] | None = None) -> dict:
    """Publish an already verified proposal bound to an independently retained report hash.

    This is not a retry API. Caller must supply fresh authorization and serialize
    invocation (native Goal records a pending intent before calling this).
    No checks are rerun; the verified commit, patch and receipt are revalidated.
    """
    repo, output = repo.resolve(), output.resolve()
    if Path(os.fsdecode(_git(repo, 'rev-parse', '--show-toplevel').strip())).resolve() != repo:
        raise ValueError('source must be the repository root')
    common = Path(os.fsdecode(_git(repo, 'rev-parse', '--git-common-dir').strip()))
    if output.is_relative_to((repo / common).resolve()):
        raise ValueError('output must be outside Git metadata')
    target = output / 'transaction.json'
    raw = _read(target, MAX_REPORT)
    if _sha(raw) != expected_report_sha256:
        raise ValueError('prepared report differs from approved report')
    result = json.loads(raw)
    if (result['schema'] != 'gf-transaction-v1' or result['status'] != 'verified'
            or result['publication_requested'] is not False
            or result['ref'] != PREFIX + _name(result['name'])):
        raise ValueError('not a prepared transaction')
    if output.is_relative_to(repo) or _head(repo) != result['base']:
        raise ValueError('invalid output or stale base')
    patch = _consistent_receipt(result, output)
    stage = output / 'stage'
    commit, tree, base = (_oid(result[k]) for k in ('commit', 'tree', 'base'))
    if (_git(stage, 'rev-parse', '--verify', 'refs/gigaforge/prepared').decode().strip() != commit
            or _git(stage, 'rev-parse', f'{commit}^{{tree}}').decode().strip() != tree
            or _git(stage, 'rev-list', '--parents', '-n', '1', commit).decode().split() != [commit, base]
            or _git(stage, 'diff', '--binary', '--full-index', '--no-renames', '--no-ext-diff',
                    '--no-textconv', base, commit) != patch):
        raise ValueError('prepared commit differs from approved patch')
    try:
        _publish_prepared(repo, output, result, before_publish=before_publish)
        return result
    except BaseException as exc:
        result['status'] = ('publication_unknown' if result['status'] == 'publication_intent' else 'error')
        result['error'] = f'{type(exc).__name__}: {exc}'[:2000]
        raise
    finally:
        _save(target, result)


def inspect(repo: Path, report: Path) -> dict:
    """Read-only reconciliation of an explicit publication, never retries."""
    data = json.loads(_read(report, MAX_REPORT))
    if data['schema'] != 'gf-transaction-v1' or data['ref'] != PREFIX + _name(data['name']):
        raise ValueError('invalid transaction report')
    if data['status'] not in ('publication_intent', 'publication_unknown', 'published'):
        raise ValueError('report contains no publication intent')
    _consistent_receipt(data, report.parent)
    expected, base = _oid(data['commit']), _oid(data['base'])
    # symbolic refs must never count as a publication, even if they resolve
    # to the intended object.
    ref = data['ref']
    rows = _git(repo, 'for-each-ref', '--format=%(refname)%00%(objectname)%00%(symref)', ref).splitlines()
    matches = [r.split(b'\0') for r in rows if r.split(b'\0', 1)[0].decode() == ref]
    if not matches:
        return dict(status='not_observed', ref=ref, expected=expected)
    _, actual, symbolic = matches[0]
    if symbolic or actual.decode() != expected:
        return dict(status='conflict', ref=ref, expected=expected, actual=actual.decode())
    if (_git(repo, 'rev-parse', f'{expected}^{{tree}}').decode().strip() != _oid(data['tree'])
            or _git(repo, 'rev-list', '--parents', '-n', '1', expected).decode().split() != [expected, base]):
        raise ValueError('published object identity mismatch')
    return dict(status='observed_published', ref=ref, commit=expected)


def from_portfolio(repo: Path, report: Path, output: Path, name: str, timeout: int) -> Transaction:
    data = json.loads(_read(report, MAX_REPORT))
    if data['schema'] != 'gf-portfolio-v1' or data['status'] != 'verified' or type(data['winner']) is not int:
        raise ValueError('not a verified portfolio')
    rows = [r for r in data['candidates'] if r['index'] == data['winner']]
    if len(rows) != 1 or rows[0]['status'] != 'verified' or portfolio_receipt(data, rows[0]) != data.get('evidence_vm'):
        raise ValueError('missing or inconsistent portfolio receipt')
    row = rows[0]
    allowed = _strings(data['allowed'])
    patch = _read(report.parent / 'winner.patch', MAX_PATCH)
    return Transaction(repo, output, name, data['base'], data['task'], allowed,
        tuple(Check(_strings(c['argv']), c['witness']) for c in data['checks']),
        (Fragment('winner', patch, allowed, row['patch_sha256'], row['tree']),), timeout)


def from_manifest(repo: Path, manifest: Path, output: Path, name: str, timeout: int) -> Transaction:
    data = json.loads(_read(manifest, MAX_REPORT))
    if data['schema'] != 'gf-transaction-input-v1':
        raise ValueError('invalid manifest schema')
    parts = data['fragments']
    if not isinstance(parts, list) or not 1 <= len(parts) <= MAX_PARTS:
        raise ValueError('invalid fragment count')
    return Transaction(repo, output, name, data['base'], data['task'], _strings(data['allowed']),
        tuple(Check(_strings(c['argv']), c['witness']) for c in data['checks']),
        tuple(Fragment(p['name'], _read(manifest.parent / p['patch'], MAX_PATCH),
                       _strings(p['allowed']), p['sha256']) for p in parts), timeout)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for command in ('compose', 'portfolio'):
        p = sub.add_parser(command)
        p.add_argument('--repo', type=Path, required=True)
        p.add_argument('--manifest' if command == 'compose' else '--report', type=Path, required=True)
        p.add_argument('--out', type=Path, required=True)
        p.add_argument('--name', required=True)
        p.add_argument('--timeout', type=int, default=300)
        p.add_argument('--trust-checks', action='store_true', required=True)
        p.add_argument('--publish', action='store_true', help='create a new proposal ref, not a branch update')
    p = sub.add_parser('inspect')
    p.add_argument('--repo', type=Path, required=True)
    p.add_argument('--report', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'inspect':
            result = inspect(args.repo.resolve(), args.report)
            print(json.dumps(result))
            return 0 if result['status'] == 'observed_published' else 1
        source = args.manifest if args.command == 'compose' else args.report
        loader = from_manifest if args.command == 'compose' else from_portfolio
        tx = loader(args.repo, source, args.out, args.name, args.timeout)
        result = run(tx, publish=args.publish)
        print(json.dumps({k: result[k] for k in ('status', 'ref', 'base')}, ensure_ascii=False))
        return 0 if result['status'] in ('verified', 'published') else 1
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f'transaction: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
