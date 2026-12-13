"""Opt-in native Goal -> verified Git proposal bridge (trusted local projects).

The trusted operator supplies a pinned base, scope and independent check argv.
A clean checkout is required; the ordinary Goal workspace publication is never
used in this mode. This is not a sandbox or an automatic merge/retry mechanism.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from gigaforge import transactions as tx
from gigaforge.core.continuity import tree_identity, workspace_identity
from gigaforge.core.goal_verification import VerificationCheck, VerificationReport, _safe_excerpt
from gigaforge.neuroscheduler import _check_outcome
from gigaforge.portfolio import Config, _allowed, _clone, _git, _validate, MAX_PATCH
from gigaforge.native_runtime import digest

ENV = 'GIGAFORGE_GOAL_PROPOSAL'


@dataclass(frozen=True)
class ProposalPolicy:
    path: Path
    identity: str
    repo: Path
    base: str
    output: Path
    allowed: tuple[str, ...]
    checks: tuple[tx.Check, ...]
    timeout: int

    def author_context(self) -> str:
        return ("\n\nGF_GOAL_PROPOSAL: This task uses an isolated verified Git proposal, not a checkout update. "
                f"Pinned base: {self.base}. Authorized source paths: {json.dumps(self.allowed, ensure_ascii=True)}. "
                "Report every changed file relative to the original base, including changes from prior cycles. "
                "Keep changes within scope, do not modify trusted verification commands or private Git metadata, "
                "and avoid unrelated/generated files. The harness independently verifies the composed tree "
                "and obtains explicit approval for the canonical patch before publishing the proposal.")

    def validate_workspace(self, workspace, *, fresh: bool) -> None:
        if workspace is None or workspace.destination != self.repo:
            raise ValueError('proposal requires the configured isolated repository workspace')
        if self.path.is_relative_to(self.repo) or self.output.is_relative_to(self.repo):
            raise ValueError('proposal policy and output must be outside repository')
        if Path(os.fsdecode(_git(self.repo, 'rev-parse', '--show-toplevel').strip())).resolve() != self.repo:
            raise ValueError('proposal requires repository root')
        if tx._head(self.repo) != self.base:
            raise ValueError('proposal base is stale')
        # Index changes are not represented in GoalWorkspace. Refuse even if
        # the working files happen to match HEAD.
        if _git(self.repo, 'diff', '--cached', '--name-only', '-z', self.base):
            raise ValueError('proposal requires a clean index')
        if _git(self.repo, 'ls-files', '-z', '--', '.gigaforge'):
            raise ValueError('proposal does not support tracked private metadata')
        if not self.output.is_dir():
            raise ValueError('proposal output root must already exist')
        with tempfile.TemporaryDirectory(prefix='goal-base-', dir=self.output) as temp:
            base = Path(temp) / 'base'
            _clone(self.repo, self.base, base)
            expected = tree_identity(base)
            if tree_identity(self.repo) != expected or (fresh and tree_identity(workspace.root) != expected):
                raise ValueError('proposal requires an exact clean base checkout and initial workspace')

    def prepare(self, workspace, state) -> tuple[VerificationReport, str, dict]:
        """Materialize declared writes, then prove they represent the whole workspace."""
        self.validate_workspace(workspace, fresh=False)
        snapshot = workspace_identity(workspace)
        changed = workspace._normalize_changed_paths(state.get('changed_files') or [])
        if not changed or any(not _allowed(p, self.allowed) for p in changed):
            raise ValueError('proposal has no changes or reported paths exceed scope')
        name = tx._name(state['goal_id'])
        cycle = state['cycle_index']
        if type(cycle) is not int or not 1 <= cycle <= 20:
            raise ValueError('invalid proposal cycle')
        output = self.output / name / f'cycle-{cycle:02d}'
        if output.resolve() != output.absolute():
            raise ValueError('noncanonical proposal output')
        with tempfile.TemporaryDirectory(prefix='goal-patch-', dir=self.output) as temp:
            clone = Path(temp) / 'stage'
            _clone(self.repo, self.base, clone)
            before = _git(clone, 'write-tree').decode().strip()
            for rel in changed:
                src = workspace._safe_target(workspace.root, rel)
                dst = workspace._safe_target(clone, rel)
                if src.exists():
                    if not src.is_file():
                        raise ValueError('proposal only supports regular files')
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                elif dst.exists():
                    if not dst.is_file():
                        raise ValueError('proposal only supports regular file deletion')
                    dst.unlink()
                    parent = dst.parent
                    while parent != clone and not any(parent.iterdir()):
                        parent.rmdir()
                        parent = parent.parent
            # No undisclosed workspace modifications, even untracked/ignored files.
            if tree_identity(clone) != tree_identity(workspace.root):
                raise ValueError('proposal workspace contains unreported or unsupported changes')
            _git(clone, '--literal-pathspecs', 'add', '-A', '-f', '--', *changed)
            paths = tx._delta(clone, before)
            if any(p not in changed or not _allowed(p, self.allowed) for p in paths):
                raise ValueError('actual proposal writes exceed scope')
            # Refuse clean-filter / line-ending conversion of changed bytes.
            for rel in paths:
                file = clone / rel
                if file.exists() and _git(clone, 'show', ':' + rel) != file.read_bytes():
                    raise ValueError('Git transformed approved file bytes')
            tree = _git(clone, 'write-tree').decode().strip()
            patch = _git(clone, 'diff', '--cached', '--binary', '--full-index', '--no-renames',
                         '--no-ext-diff', '--no-textconv')
            if not 0 < len(patch) <= MAX_PATCH:
                raise ValueError('empty or oversized proposal')
            if b'\nGIT binary patch\n' in patch:
                raise ValueError('proposal review supports text patches only')
            text = patch.decode('utf-8', 'strict')
        task = tx.Transaction(self.repo, output, name, self.base, state['goal'], self.allowed,
                              self.checks, (tx.Fragment('goal', patch, self.allowed, tx._sha(patch), tree),),
                              self.timeout)
        result = tx.run(task, publish=False)
        if workspace_identity(workspace) != snapshot:
            raise ValueError('proposal workspace or destination changed during verification')
        passed = result['status'] == 'verified'
        status = 'passed' if passed else 'unavailable'
        summary = f"{result['status']}; independent check logs: {output}"
        if result['status'] == 'verification_rejected':
            # Exit 1 from an intact candidate is a definite failed assertion.
            # Infrastructure faults, timeouts and tree mutation are not evidence
            # that another round of authoring would help.
            try:
                definite_failure = _check_outcome(result['candidate'], result['checks'], baseline=False) is False
            except (ValueError, KeyError, TypeError):
                definite_failure = False
            if definite_failure:
                status = 'failed'
                index = len(result['candidate']) - 1
                log = output / 'candidate-logs' / f'check-{index}.log'
                try:
                    with log.open('rb') as stream:
                        stream.seek(max(0, log.stat().st_size - 4096))
                        excerpt = _safe_excerpt(stream.read(4096).decode('utf-8', 'replace'), limit=600)
                    if excerpt:
                        summary += f"; untrusted test output: {excerpt}"
                except OSError:
                    pass
        report = VerificationReport([VerificationCheck('ForgeTransactions', status, summary)])
        metadata = {'status': result['status'], 'report': str(output / 'transaction.json'),
                    'ref': result['ref'], 'base': self.base, 'tree': tree, 'paths': paths,
                    'patch_sha256': tx._sha(patch), 'workspace_identity': snapshot,
                    'policy_identity': self.identity}
        if passed:
            raw = tx._read(output / 'transaction.json', tx.MAX_REPORT)
            if json.loads(raw) != result:
                raise ValueError('prepared report changed after verification')
            metadata.update(commit=result['commit'], evidence_vm=result['evidence_vm'],
                            report_sha256=tx._sha(raw))
        return report, text, metadata

    def publish(self, workspace, state, cancellation=None) -> dict:
        meta = state['verification']['proposal']
        output = self.output / tx._name(state['goal_id']) / f"cycle-{state['cycle_index']:02d}"
        if (meta['status'] != 'verified' or meta['policy_identity'] != self.identity
                or meta['report'] != str(output / 'transaction.json')
                or tx._sha(state['pending_diff'].encode('utf-8')) != meta['patch_sha256']):
            raise ValueError('proposal does not match approved verification')
        def guard():
            if cancellation is not None and cancellation.cancelled:
                raise ValueError('proposal cancelled before publication')
            current = load_policy()
            if current is None or current.identity != self.identity:
                raise ValueError('proposal policy changed before publication')
            if workspace_identity(workspace) != meta['workspace_identity']:
                raise ValueError('proposal workspace or destination changed after verification')
            if _git(self.repo, 'diff', '--cached', '--name-only', '-z', self.base):
                raise ValueError('proposal index changed after verification')
        guard()
        result = tx.publish_prepared(self.repo, output, expected_report_sha256=meta['report_sha256'],
                                     before_publish=guard)
        return {**meta, 'status': result['status']}


def load_policy() -> ProposalPolicy | None:
    value = os.getenv(ENV, '').strip()
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute() or path.resolve() != path or not path.is_file():
        raise ValueError('proposal policy must be an absolute canonical file')
    raw = tx._read(path, 64 * 1024)
    data = json.loads(raw)
    fields = {'schema', 'repo', 'base', 'output', 'allowed', 'checks', 'timeout', 'trust_checks'}
    if (type(data) is not dict or set(data) != fields or data['schema'] != 'gf-goal-proposal-v1'
            or data['trust_checks'] is not True):
        raise ValueError('invalid or untrusted proposal policy')
    repo, output = (Path(data[k]) for k in ('repo', 'output'))
    if any(not p.is_absolute() or p.resolve() != p for p in (repo, output)):
        raise ValueError('proposal repo and output must be absolute canonical paths')
    allowed = tx._strings(data['allowed'])
    if len(json.dumps(allowed, ensure_ascii=True)) > 4096:
        raise ValueError('proposal scope is too large for bounded author context')
    if (type(data['checks']) is not list or not 1 <= len(data['checks']) <= 16
            or any(type(c) is not dict or set(c) != {'argv', 'witness'} for c in data['checks'])):
        raise ValueError('invalid proposal check contract')
    checks = tuple(tx.Check(tx._strings(c['argv']), c['witness']) for c in data['checks'])
    if not any(c.witness is True for c in checks) or len(checks) > 16:
        raise ValueError('proposal requires a bug witness and at most 16 checks')
    timeout = data['timeout']
    if type(timeout) is not int or not 1 <= timeout <= 600:
        raise ValueError('invalid proposal timeout')
    _validate(Config(repo, output, 'proposal', 1, 1, 1, allowed, checks, timeout))
    return ProposalPolicy(path, digest({'path': str(path), 'sha256': hashlib.sha256(raw).hexdigest()}),
                          repo, tx._oid(data['base']), output, allowed, checks, timeout)
