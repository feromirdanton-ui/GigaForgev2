"""Native Goal runs shared production nodes; fake author, real workspace effects."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from gigaforge.backend_profile import backend_plan, resolve_backend
from gigaforge.core.goal import GoalStore
from gigaforge.core.goal_workspace import GoalWorkspace
from gigaforge.core.langgraph_goal import run_goal_graph
from gigaforge.native_runtime import inspect_journal


class Author:
    def __init__(self, path):
        self.path = path
        self.calls = 0
        self.budgets = []

    def run(self, prompt, **kwargs):
        self.calls += 1
        self.budgets.append(kwargs['budget_tokens'])
        (self.path / 'calc.txt').write_text(f'correct {self.calls}\n')
        return SimpleNamespace(accepted=True, status='succeeded', changed_files=['calc.txt'],
                               final_diff='test diff', tokens=7, calls=1, summary='fixed')


class Report:
    def __init__(self, passed): self.passed = passed
    def to_dict(self): return {'passed': self.passed, 'checks': []}
    def feedback(self): return 'failed verification' if not self.passed else ''


class Verifier:
    def __init__(self, results=(True,)):
        self.results = results
        self.calls = 0

    def verify(self, root, changed, goal):
        assert (root / 'calc.txt').read_text().startswith('correct')
        result = self.results[min(self.calls, len(self.results)-1)]
        self.calls += 1
        return Report(result)


@pytest.fixture
def scenario(tmp_path):
    root = tmp_path / 'repo'; root.mkdir()
    (root / 'calc.txt').write_text('wrong\n')
    ws = GoalWorkspace(root, 'goal-native-test')
    copy = ws.prepare()
    store = GoalStore(root)
    author = Author(copy)
    return root, ws, store, author


def run(scenario, **kw):
    root, ws, store, author = scenario
    return run_goal_graph(author, repo_root=ws.root, workspace=ws, store=store,
                          goal_id='goal-native-test', goal='fix calc', engine='native',
                          verifier=kw.pop('verifier', Verifier()), **kw)


def test_native_profile_selection(monkeypatch):
    assert backend_plan({}) == dict.fromkeys(('react','subagent','goal'), 'langgraph')
    monkeypatch.setenv('GIGAFORGE_RUNTIME_PROFILE', 'native')
    for key in ('REACT','SUBAGENT','GOAL'):
        monkeypatch.delenv(f'GIGAFORGE_{key}_ENGINE', raising=False)
    from gigaforge.agents.engine import react_engine, subagent_engine
    from gigaforge.runtime_dependencies import ensure_agent_runtime
    assert react_engine() == subagent_engine() == resolve_backend('goal') == 'native'
    assert ensure_agent_runtime(auto_install=False).available
    monkeypatch.setenv('GIGAFORGE_GOAL_ENGINE', 'graph')
    assert resolve_backend('goal', require=False) == 'langgraph'
    monkeypatch.setenv('GIGAFORGE_GOAL_ENGINE', 'typo')
    with pytest.raises(ValueError): backend_plan()


def test_goal_real_workspace_and_checkpoint(scenario):
    root, ws, store, author = scenario
    events=[]
    result=run(scenario, budget_tokens=20, emit=lambda event, body: events.append(event))
    assert result.status == 'completed' and result.tokens == 7 and result.calls == 1
    assert (root/'calc.txt').read_text() == 'correct 1\n'
    assert not ws.root.exists()
    report=inspect_journal(store.root/'goal-native-test.native.sqlite3')['episodes'][0]
    assert report['state']=='completed'
    assert [t['node'] for t in report['transitions']]==['author','verify','approve','publish']
    assert events.count('forgeflow.transition')==4 and 'goal.publish' in events
    assert store.load('goal-native-test')['engine']=='native'
    assert run(scenario, resume=True).status=='completed' and author.calls==1


def test_retry_preserves_cycles_and_budget(scenario):
    result=run(scenario, verifier=Verifier((False,True)), budget_tokens=20)
    assert result.status=='completed' and result.tokens==14
    assert scenario[3].budgets==[20,13]
    assert [c.index for c in result.cycles]==[1,2]
    assert [c.verification['passed'] for c in result.cycles]==[False,True]


def test_reject_never_publishes(scenario):
    result=run(scenario, approve=lambda _: False)
    assert not result.accepted and result.status!='completed'
    assert (scenario[0]/'calc.txt').read_text()=='wrong\n'
    assert not scenario[2].list_recent()[0]['resumable']
    with pytest.raises(RuntimeError, match='reconciliation'):
        run(scenario,resume=True)


def test_stale_workspace_after_approval(scenario):
    def approve(_):
        (scenario[1].root/'calc.txt').write_text('changed after check')
        return True
    result=run(scenario,approve=approve)
    assert result.status=='needs_attention' and 'after verification' in result.error
    assert (scenario[0]/'calc.txt').read_text()=='wrong\n'


def test_cancel_during_approval_never_publishes(scenario):
    from gigaforge.core.cancellation import CancellationToken
    token=CancellationToken()
    def approve(_):
        token.cancel('user stop')
        return True
    result=run(scenario, approve=approve, cancellation=token)
    assert result.status=='cancelled' and not result.accepted
    assert (scenario[0]/'calc.txt').read_text()=='wrong\n'


def test_cancel_before_author(scenario):
    from gigaforge.core.cancellation import CancellationToken
    token=CancellationToken(); token.cancel()
    result=run(scenario,cancellation=token)
    assert result.status=='cancelled' and scenario[3].calls==0


def test_crash_after_author_intent_blocks_replay(scenario):
    class Crash(BaseException): pass
    def broken(*a, **k): raise Crash()
    scenario[3].run=broken
    with pytest.raises(Crash): run(scenario)
    journal=scenario[2].root/'goal-native-test.native.sqlite3'
    state=inspect_journal(journal)['episodes'][0]
    assert state['state']=='outcome_unknown'
    assert scenario[2].load("goal-native-test")["engine"] == "native"
    with pytest.raises((ValueError, RuntimeError), match="already exists"): run(scenario)
    with pytest.raises(RuntimeError, match="reconciliation"): run(scenario, resume=True)


def test_unknown_budget_outcome_not_published(scenario):
    result=run(scenario, budget_tokens=5)
    assert result.status=='blocked' and result.tokens==7
    assert (scenario[0]/'calc.txt').read_text()=='wrong\n'


def test_native_gate_with_invalid_decision(scenario):
    class Gate:
        async def review(self,*a,**k): return SimpleNamespace(decision=None)
    result=run(scenario,gate=Gate())
    assert not result.accepted and (scenario[0]/'calc.txt').read_text()=='wrong\n'


def test_native_goal_async_host(scenario):
    async def host(): return run(scenario)
    assert asyncio.run(host()).status=='completed'


def test_verifier_mutating_changed_file_blocks_publication(scenario):
    class Mutator(Verifier):
        def verify(self, root, changed, goal):
            (root/'calc.txt').write_text('mutated')
            return Report(True)
    result=run(scenario,verifier=Mutator())
    assert result.status=='blocked' and not result.accepted


def test_edited_diff_must_be_verified_again(scenario,monkeypatch):
    from gigaforge.core import langgraph_goal
    def edit(*a,**kw):
        (scenario[1].root/'calc.txt').write_text('correct edited')
        return True,['calc.txt'],''
    monkeypatch.setattr(langgraph_goal,'_apply_edited_diff',edit)
    class Gate:
        async def review(self,*a,**k): return SimpleNamespace(decision='edit',edited_diff='edited')
    verifier=Verifier((True,False))
    result=run(scenario,gate=Gate(),verifier=verifier)
    assert verifier.calls==2 and not result.accepted and result.status!='completed'
    assert (scenario[0]/'calc.txt').read_text()=='wrong\n'


def test_native_no_external_checkpoint_path(scenario,tmp_path):
    with pytest.raises(ValueError,match='canonical journal'):
        run(scenario,checkpoint_path=tmp_path/'other.sqlite3')
    assert scenario[3].calls==0


def test_edited_diff_restore_rejects_escape(scenario,tmp_path):
    from gigaforge.core.langgraph_goal import _apply_edited_diff
    root,ws,store,author=scenario
    outside=tmp_path/'outside.txt'; outside.write_text('safe')
    ok,_,_= _apply_edited_diff('+++ b/../../../outside.txt\n', root=ws.root,workspace=ws,changed_files=[])
    assert not ok and outside.read_text()=='safe'


def test_forked_strategy_has_no_parent_runner():
    from gigaforge.core.strategies import ReActPlan
    from gigaforge.runtime import _fork_runtime_strategy
    parent = ReActPlan(runner_factory=lambda: None, max_steps=17)
    parent.bind_run("parent")
    marker = object()
    parent._last_runner = marker
    child = _fork_runtime_strategy(parent)
    assert child is not parent and child._max_steps == 17
    assert child._runner_factory is None and child._last_runner is None and child._run_id == ""
    child.bind_run("child")
    child._runner_factory = lambda: "child"
    assert parent._run_id == "parent" and parent._last_runner is marker
    assert parent._runner_factory() is None


def test_native_runtime_composition_without_graph(tmp_path, monkeypatch):
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    for key in ("REACT", "SUBAGENT", "GOAL"):
        monkeypatch.delenv(f"GIGAFORGE_{key}_ENGINE", raising=False)
    from gigaforge.runtime import build_runtime
    from gigaforge.runtime_dependencies import ensure_agent_runtime
    assert ensure_agent_runtime(auto_install=False).available
    r = build_runtime(repo_root=tmp_path, isolate_storage=True, probe_models=False)
    try:
        assert Path(r.core_config.repo_root).resolve() == tmp_path.resolve()
    finally:
        r.aclose()


def test_runtime_goal_dispatch_and_external_emit(tmp_path, monkeypatch):
    from gigaforge import runtime as mod
    from gigaforge.core.strategies import ReActPlan
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    for key in ("REACT", "SUBAGENT", "GOAL"):
        monkeypatch.delenv(f"GIGAFORGE_{key}_ENGINE", raising=False)
    (tmp_path / "calc.txt").write_text("wrong\n")
    parent_strategy = ReActPlan(runner_factory=lambda: "parent", max_steps=9)
    parent = mod.Runtime(pipeline=SimpleNamespace(client=object()), client=object(),
                         core_config=SimpleNamespace(repo_root=tmp_path), settings=None,
                         store=None, l0_store=None, firewall=None, indexer=None,
                         plan_strategy=parent_strategy)
    events=[]
    def build(**kwargs):
        assert kwargs["plan_strategy"] is not parent_strategy
        assert kwargs["plan_strategy"]._runner_factory is None
        assert kwargs["telemetry_root"] == tmp_path
        return SimpleNamespace(can_run=True, pipeline=Author(kwargs["repo_root"]), aclose=lambda: None)
    monkeypatch.setattr(mod,"build_runtime",build)
    result=parent.run_goal("fix",verifier=Verifier(),emit=lambda name,payload:events.append(name))
    assert result.status == "completed" and "goal.publish" in events
    assert (tmp_path/"calc.txt").read_text()=="correct 1\n"
    assert parent_strategy._runner_factory()=="parent"


def test_native_chat_backend_uses_selected_profile(tmp_path, monkeypatch):
    from gigaforge.ui.chat import default_engine, ChatSession
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    for key in ("REACT", "SUBAGENT", "GOAL"):
        monkeypatch.delenv(f"GIGAFORGE_{key}_ENGINE", raising=False)
    calls=[]
    def run_goal(goal, **kwargs):
        calls.append(kwargs)
        return {"status":"completed", "accepted":True, "goal_id":"goal-chat"}
    engine=default_engine(store=None, goal_mode=True, goal_runner_factory=run_goal, chat_dir=tmp_path)
    assert engine.backend.name == "native"
    list(engine.backend.stream("hello", ChatSession(directory=tmp_path)))
    assert calls[0]["engine"] == "native"


def test_destination_conflict_is_not_overwritten(scenario):
    def approve(_):
        (scenario[0]/"calc.txt").write_text("user change\n")
        return True
    result=run(scenario,approve=approve)
    assert result.status=="needs_attention" and not result.accepted
    assert (scenario[0]/"calc.txt").read_text()=="user change\n"


def test_native_profile_mixed_configuration_still_probes_reference(monkeypatch):
    import gigaforge.runtime_dependencies as dependencies
    monkeypatch.setenv("GIGAFORGE_RUNTIME_PROFILE", "native")
    monkeypatch.setenv("GIGAFORGE_GOAL_ENGINE", "langgraph")
    monkeypatch.setattr(dependencies,"_probe_agent_runtime",lambda: dependencies.RuntimeDependencyStatus(False,"reference unavailable"))
    assert not dependencies.ensure_agent_runtime(auto_install=False).available
