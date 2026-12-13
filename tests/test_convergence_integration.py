"""Native Goal -> transaction: real Git, checks, approval and process death."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from gigaforge import transactions as tx
from gigaforge.core.goal import GoalStore
from gigaforge.core.goal_workspace import GoalWorkspace
from gigaforge.core.langgraph_goal import run_goal_graph
from gigaforge.native_runtime import inspect_journal, NativeExecutionError

GOAL = 'convergence-test'


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root).decode().strip()


class Author:
    def __init__(self, workspace, *, wrong=False, hidden=False):
        self.workspace = workspace
        self.calls = 0
        self.wrong = wrong
        self.hidden = hidden

    def run(self, prompt, **kwargs):
        assert "GF_GOAL_PROPOSAL" in prompt and "calc.py" in prompt
        self.calls += 1
        (self.workspace.root / 'calc.py').write_text('value = 2\n' if self.wrong else 'value = 1\n')
        if self.hidden:
            (self.workspace.root / 'dependency.py').write_text('value = 99\n')
        return SimpleNamespace(accepted=True, status='succeeded', changed_files=['calc.py'],
                               final_diff='untrusted author diff', tokens=7, calls=1, summary='fixed')


def config(root, output):
    return dict(schema='gf-goal-proposal-v1', repo=str(root), base=git(root, 'rev-parse', 'HEAD'),
                output=str(output), allowed=['calc.py'], timeout=10, trust_checks=True,
                checks=[dict(argv=[sys.executable, '-B', '-c', 'from calc import value; assert value in (0, 1, 2)'], witness=False),
                        dict(argv=[sys.executable, '-B', '-c', 'from calc import value; assert value == 1'], witness=True)])


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / 'repo'; root.mkdir()
    git(root, 'init', '-q')
    (root / 'calc.py').write_text('value = 0\n')
    (root / 'dependency.py').write_text('value = 3\n')
    git(root, 'add', '.')
    git(root, '-c', 'user.name=Test', '-c', 'user.email=test@local', 'commit', '-qm', 'base')
    out = tmp_path / 'out'; out.mkdir()
    policy = tmp_path / 'policy.json'; policy.write_text(json.dumps(config(root, out)))
    monkeypatch.setenv('GIGAFORGE_GOAL_PROPOSAL', str(policy))
    monkeypatch.setenv('GIGAFORGE_CONTINUITY_ID', '1' * 64)
    return root, out, policy


def invoke(root, *, author=None, approve=lambda _: True, resume=False, **kwargs):
    ws = GoalWorkspace(root, GOAL)
    if not resume and not ws.root.exists():
        ws.prepare()
    return run_goal_graph(author or Author(ws), repo_root=ws.root, workspace=ws,
                          store=GoalStore(root), goal_id=GOAL, goal='fix calc', engine='native',
                          approve=approve, resume=resume, max_cycles=kwargs.pop('max_cycles', 1), budget_tokens=20, **kwargs)


def report_path(out):
    return out / GOAL / 'cycle-01' / 'transaction.json'


def refs(root):
    return git(root, 'for-each-ref', '--format=%(refname)', tx.PREFIX)


def test_verified_proposal_and_exact_approval(setup):
    root, out, _ = setup
    approved = []
    result = invoke(root, approve=lambda diff: approved.append(diff) or True)
    assert result.status == 'completed', result.error
    assert result.tokens == 7 and result.published_files == []
    assert result.proposal['status'] == 'published'
    assert 'untrusted author diff' not in approved[0] and '+value = 1' in approved[0]
    patch = report_path(out).parent / 'composed.patch'
    assert approved[0].endswith(patch.read_text())
    assert hashlib.sha256(patch.read_bytes()).hexdigest() == result.proposal['patch_sha256']
    assert git(root, 'show', result.proposal['ref'] + ':calc.py') == 'value = 1'
    assert (root / 'calc.py').read_text() == 'value = 0\n'
    assert git(root, 'rev-parse', 'HEAD') == result.proposal['base']
    assert tx.inspect(root, report_path(out))['status'] == 'observed_published'
    assert GoalStore(root).load(GOAL)['proposal'] == result.proposal
    assert result.to_dict()['proposal'] == result.proposal
    assert GoalWorkspace(root, GOAL).root.exists()


def test_rejected_approval_preserves_prepared_only(setup):
    root, out, _ = setup
    result = invoke(root, approve=lambda _: False)
    assert not result.accepted and not refs(root)
    assert json.loads(report_path(out).read_text())['status'] == 'verified'
    assert (root / 'calc.py').read_text() == 'value = 0\n'


def test_candidate_failure_never_asks_approval(setup):
    root, out, _ = setup
    called = []
    result = invoke(root, author=Author(GoalWorkspace(root, GOAL), wrong=True),
                    approve=lambda diff: called.append(diff) or True)
    assert not result.accepted and not called and not refs(root)
    assert json.loads(report_path(out).read_text())['status'] == 'verification_rejected'


def test_unreported_changes_refused(setup):
    root, out, _ = setup
    result = invoke(root, author=Author(GoalWorkspace(root, GOAL), hidden=True))
    assert not result.accepted and 'unreported' in result.error and not refs(root)
    assert not report_path(out).exists()


@pytest.mark.parametrize('change', ['workspace', 'destination', 'report', 'patch', 'policy', 'index', 'head', 'ref'])
def test_approval_boundary_rechecks(setup, change):
    root, out, policy = setup
    def approve(_):
        if change == 'workspace':
            (GoalWorkspace(root, GOAL).root / 'dependency.py').write_text('value = 4\n')
        elif change == 'destination':
            (root / 'dependency.py').write_text('value = 4\n')
        elif change == 'report':
            p = report_path(out); p.write_text(p.read_text() + '\n')
        elif change == 'patch':
            p = report_path(out).parent / 'composed.patch'; p.write_bytes(p.read_bytes()+b'\n')
        elif change == 'policy':
            policy.write_text(policy.read_text()+'\n')
        elif change == 'index':
            (root/'dependency.py').write_text('value = 4\n'); git(root,'add','dependency.py')
            (root/'dependency.py').write_text('value = 3\n')
        elif change == 'head':
            git(root,'-c','user.name=Test','-c','user.email=test@local','commit','--allow-empty','-qm','new')
        else:
            git(root, 'update-ref', tx.PREFIX+GOAL, git(root,'rev-parse','HEAD'))
        return True
    result = invoke(root, approve=approve)
    assert not result.accepted, change
    if change == 'ref':
        assert git(root,'rev-parse',tx.PREFIX+GOAL)==git(root,'rev-parse','HEAD')
    else:
        assert not refs(root)
    assert (root/'calc.py').read_text() == 'value = 0\n'


def test_dirty_base_fails_before_author(setup):
    root, _, _ = setup
    (root/'dependency.py').write_text('dirty\n')
    author = Author(GoalWorkspace(root, GOAL))
    with pytest.raises(ValueError, match='clean base'):
        invoke(root, author=author)
    assert author.calls == 0


def test_explicit_approval_required(setup):
    root, _, _ = setup
    author = Author(GoalWorkspace(root, GOAL))
    with pytest.raises(ValueError, match='approval'):
        invoke(root, author=author, approve=None)
    assert author.calls == 0


def test_missing_continuity_identity_refused(setup, monkeypatch):
    root, _, _ = setup
    monkeypatch.delenv('GIGAFORGE_CONTINUITY_ID')
    with pytest.raises(ValueError, match='CONTINUITY_ID'):
        invoke(root)


def crash(root, point):
    if point == 'ref':
        original = tx._publish_ref
        def fail(*args):
            original(*args)
            os._exit(73)
        tx._publish_ref = fail
    def emit(event, payload):
        if point in {'author','publish'} and event == 'forgeflow.transition' and payload['node'] == point:
            os._exit(73)
    invoke(root, emit=emit)
    raise AssertionError('expected process death')


def interrupt(root, point):
    project = Path(__file__).resolve().parents[1]
    proc = subprocess.run([sys.executable, __file__, str(root), point], cwd=project,
                          env={**os.environ,'PYTHONPATH':str(project)}, capture_output=True, timeout=30)
    assert proc.returncode == 73, proc.stderr.decode(errors='replace')


def test_resume_after_author_without_second_author(setup):
    root, out, _ = setup
    interrupt(root, 'author')
    author = Author(GoalWorkspace(root, GOAL))
    result = invoke(root, author=author, resume=True)
    assert result.accepted and author.calls == 0 and result.tokens == 7
    assert tx.inspect(root, report_path(out))['status'] == 'observed_published'


@pytest.mark.parametrize('change', ['remove','mutate'])
def test_resume_cannot_change_publication_policy(setup, monkeypatch, change):
    root, _, policy = setup
    interrupt(root, 'author')
    if change == 'remove': monkeypatch.delenv('GIGAFORGE_GOAL_PROPOSAL')
    else: policy.write_text(policy.read_text()+'\n')
    with pytest.raises(NativeExecutionError, match='environment identity changed'):
        invoke(root, resume=True)
    assert not refs(root)
    assert (root/'calc.py').read_text() == 'value = 0\n'


def test_pending_publication_crash_inspection_without_replay(setup):
    root, out, _ = setup
    interrupt(root, 'ref')
    assert json.loads(report_path(out).read_text())['status'] == 'publication_intent'
    journal=GoalStore(root).root/f'{GOAL}.native.sqlite3'
    before=inspect_journal(journal)
    assert tx.inspect(root, report_path(out))['status']=='observed_published'
    with pytest.raises(NativeExecutionError, match='outcome unknown'):
        invoke(root,resume=True)
    assert inspect_journal(journal)==before
    assert (root/'calc.py').read_text()=='value = 0\n'


def test_terminal_projection_rebuild_preserves_proposal(setup):
    root, out, _ = setup
    interrupt(root, 'publish')
    (root/'calc.py').write_text('user edit\n')
    author = Author(GoalWorkspace(root, GOAL))
    result=invoke(root,author=author,resume=True,approve=None)
    assert result.accepted and result.proposal['status']=='published' and author.calls==0
    assert (root/'calc.py').read_text()=='user edit\n'
    assert tx.inspect(root,report_path(out))['status']=='observed_published'


def test_cancellation_after_approval_never_publishes(setup):
    from gigaforge.core.cancellation import CancellationToken
    root, _, _ = setup
    cancellation = CancellationToken()
    def approve(_):
        cancellation.cancel('operator cancelled')
        return True
    result = invoke(root, approve=approve, cancellation=cancellation)
    assert not result.accepted and not refs(root)


def test_prepared_commit_replaced_after_approval(setup):
    root, out, _ = setup
    def approve(_):
        stage = report_path(out).parent / 'stage'
        git(stage, 'update-ref', 'refs/gigaforge/prepared', git(root, 'rev-parse', 'HEAD'))
        return True
    result = invoke(root, approve=approve)
    assert not result.accepted and 'approved patch' in result.error and not refs(root)


def test_runtime_product_dispatch(setup, monkeypatch):
    from gigaforge import runtime as mod
    root, out, _ = setup
    client = object()
    runtime = mod.Runtime(pipeline=SimpleNamespace(client=client), client=client,
                          core_config=SimpleNamespace(repo_root=root), settings=None,
                          store=None, l0_store=None, firewall=None, indexer=None)
    author = Author(GoalWorkspace(root, GOAL))
    monkeypatch.setattr(mod, 'build_runtime', lambda **kw: SimpleNamespace(
        can_run=True, pipeline=author, aclose=lambda: None))
    result = runtime.run_goal('fix calc', goal_id=GOAL, engine='native', approve=lambda _: True,
                              max_cycles=1, budget_tokens=20)
    assert result.accepted and author.calls == 1
    assert tx.inspect(root, report_path(out))['status'] == 'observed_published'


def test_cli_review_is_explicit_and_json_stdout_clean(setup, monkeypatch):
    import importlib
    from typer.testing import CliRunner
    cli = importlib.import_module('gigaforge.cli.app')
    root, out, _ = setup
    class Runtime:
        def run_goal(self, goal, **kwargs):
            assert kwargs.pop('verifier') is None
            return invoke(root, approve=kwargs['approve'])
        def aclose(self): pass
    def build(repo):
        monkeypatch.setitem(cli.state, 'runtime', Runtime())
    monkeypatch.setattr(cli, '_build_pipeline', build)
    runner = CliRunner()
    no_flag = runner.invoke(cli.app, ['goal', 'fix calc', '--repo', str(root)])
    assert no_flag.exit_code != 0 and not report_path(out).exists()
    result = runner.invoke(cli.app, ['goal', 'fix calc', '--repo', str(root), '--review-proposal', '--json'], input='y\n')
    assert result.exit_code == 0, (result.output, result.exception)
    assert json.loads(result.stdout)['proposal']['status'] == 'published'
    assert 'Create this Git proposal' in result.stderr
    assert '+value = 1' in result.stderr


def test_two_file_composition_verified_as_one_tree(setup):
    root, out, policy = setup
    data = json.loads(policy.read_text())
    data['allowed'].append('dependency.py')
    data['checks'].append(dict(argv=[sys.executable,'-B','-c',
        'from calc import value; from dependency import value as dep; assert value + dep == 3'], witness=False))
    policy.write_text(json.dumps(data))
    class TwoFiles(Author):
        def run(self, *args, **kwargs):
            result = super().run(*args, **kwargs)
            (self.workspace.root/'dependency.py').write_text('value = 2\n')
            result.changed_files.append('dependency.py')
            return result
    result=invoke(root,author=TwoFiles(GoalWorkspace(root,GOAL)))
    assert result.accepted, result.error
    assert set(result.proposal['paths'])=={'calc.py','dependency.py'}
    assert git(root,'show',result.proposal['ref']+':dependency.py')=='value = 2'
    assert (root/'dependency.py').read_text()=='value = 3\n'


def test_definite_failure_feedback_retries_but_retains_budget(setup):
    root, out, _ = setup
    class Retry(Author):
        def run(self, prompt, **kwargs):
            if self.calls:
                assert 'untrusted test output' in prompt and 'AssertionError' in prompt
            self.wrong = self.calls == 0
            return super().run(prompt, **kwargs)
    author=Retry(GoalWorkspace(root,GOAL))
    result=invoke(root,author=author,max_cycles=2)
    assert result.accepted, result.error
    assert result.tokens==14 and author.calls==2
    assert json.loads(report_path(out).read_text())['status']=='verification_rejected'
    assert result.proposal['report'].endswith('cycle-02/transaction.json')


def test_indeterminate_candidate_stops_without_another_author(setup):
    root, out, policy = setup
    data=json.loads(policy.read_text())
    data['checks'][0]['argv']=[sys.executable,'-B','-c','from calc import value; raise SystemExit(2 if value else 0)']
    policy.write_text(json.dumps(data))
    author=Author(GoalWorkspace(root,GOAL))
    result=invoke(root,author=author,max_cycles=3)
    assert not result.accepted and result.status=='blocked' and author.calls==1 and not refs(root)
    assert result.cycles[0].verification['passed'] is None


def test_classic_runner_cannot_bypass_proposal_policy(setup):
    from gigaforge.core.goal import GoalRunner
    root, _, _ = setup
    author=Author(GoalWorkspace(root,GOAL))
    with pytest.raises(ValueError,match='native Goal'):
        GoalRunner(author,repo_root=root).run('fix calc')
    assert author.calls==0


if __name__ == '__main__':
    crash(Path(sys.argv[1]),sys.argv[2])
