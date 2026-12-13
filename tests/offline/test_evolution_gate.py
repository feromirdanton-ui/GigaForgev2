"""The actual policy surface and paired promotion gates, no model calls."""
from dataclasses import replace

import pytest
from gigaforge.evolution import ExperimentPlan, Genome, evaluate


def plan(**kwargs):
    champion = Genome()
    params = dict(champion=champion, challenger=replace(champion, react_engine="native"),
                  train=tuple(f"t{i}" for i in range(8)),
                  holdout=tuple(f"h{i}" for i in range(16)), environment_sha256="a"*64)
    params.update(kwargs)
    return ExperimentPlan(**params)


def reports(p, *, quality=True, gains=8, saved=20, loss=False):
    output = {}
    for split in ("train", "holdout"):
        output[split] = {}
        for arm in ("champion", "challenger"):
            rows = []
            for i, name in enumerate(getattr(p, split)):
                before = (not quality) or i >= gains
                after = (before or i < gains) and not (loss and i == len(getattr(p, split))-1)
                rows.append(dict(name=name, success=before if arm == "champion" else after,
                                 tokens_total=100 if arm == "champion" else 100-saved, cost_micros=100 if arm == "champion" else 100-saved, complete=True))
            output[split][arm] = dict(manifest=p.manifest(split, arm), rows=rows)
    return output


def test_neighbor_genomes_change_one_real_control():
    g = Genome()
    assert len(g.neighbors()) == 10
    for n in g.neighbors():
        assert sum(g.env()[key] != n.env()[key] for key in g.env()) == 1
        assert g.id != n.id


def test_no_overlap_or_duplicate_task_ids():
    p = plan()
    with pytest.raises(ValueError, match="overlap"):
        replace(p, train=(p.holdout[0],))
    with pytest.raises(ValueError, match="duplicate"):
        replace(p, train=("x", "x"))


def test_only_one_mutation_allowed():
    p = plan()
    with pytest.raises(ValueError, match="single-locus"):
        replace(p, challenger=Genome("native", "active", "off"))


def test_plan_identity_is_canonical():
    p = plan()
    assert replace(p, train=tuple(reversed(p.train))).id == p.id
    assert replace(p, family_size=2).id != p.id


def test_paired_quality_gate_accepts_significant_no_regression_gain():
    p = plan()
    result = evaluate(p, reports(p))
    assert result["accepted"]
    assert result["candidate_env"]["GIGAFORGE_REACT_ENGINE"] == "native"
    assert result["metrics"]["holdout"]["quality_p"] == .0078125


def test_regression_rejects_even_with_gain():
    p = plan()
    assert not evaluate(p, reports(p, loss=True))["accepted"]


def test_insufficient_evidence_rejects():
    p = plan()
    result = evaluate(p, reports(p, gains=2))
    assert result["holdout_reason"] == "quality_evidence_insufficient"
    assert result["candidate_env"] is None


def test_family_correction_rejects_same_evidence():
    p = plan(family_size=10)
    assert not evaluate(p, reports(p))["accepted"]


def test_quality_token_inflation_rejects():
    p = plan()
    assert evaluate(p, reports(p, saved=-11))["train_reason"] == "token_inflation"


def test_efficiency_requires_same_outcomes_and_paired_evidence():
    p = plan(objective="efficiency")
    assert evaluate(p, reports(p, quality=False))["accepted"]
    assert not evaluate(p, reports(p, quality=False, saved=1))["accepted"]
    assert not evaluate(p, reports(p, quality=True))["accepted"]


@pytest.mark.parametrize("defect", ["missing", "duplicate", "wrong_manifest", "incomplete", "wrong_type", "wrong_task", "missing_cost"])
def test_reject_incomplete_or_unmatched_evidence(defect):
    p = plan()
    r = reports(p)
    report = r["holdout"]["challenger"]
    rows = report["rows"]
    if defect == "missing": rows.pop()
    elif defect == "duplicate": rows.append(rows[0])
    elif defect == "wrong_manifest": report["manifest"]["environment_sha256"] = "b"*64
    elif defect == "incomplete": rows[0]["complete"] = False
    elif defect == "wrong_type": rows[0]["tokens_total"] = True
    elif defect == "wrong_task": rows[0]["name"] = "unplanned"
    elif defect == "missing_cost": rows[0].pop("cost_micros")
    with pytest.raises(ValueError):
        evaluate(p, r)


def test_registry_requires_training_first_and_fixes_single_use_holdout(tmp_path):
    from gigaforge.policy_registry import PolicyRegistry
    p = plan()
    r = reports(p)
    with PolicyRegistry(tmp_path / "policy.db") as registry:
        registry.initialize(p.champion, p.environment_sha256)
        assert registry.register(p)["state"] == "registered"
        with pytest.raises(ValueError, match="training-approved"):
            registry.submit_holdout(p.id, r["holdout"])
        with pytest.raises(ValueError, match="not open"):
            registry.trial(p.id, "holdout", "challenger")
        assert registry.trial(p.id, "train", "challenger")["env"] == p.challenger.env()
        assert registry.submit_train(p.id, r["train"])["state"] == "train_passed"
        with pytest.raises(ValueError, match="already submitted"):
            registry.submit_train(p.id, r["train"])
        assert registry.submit_holdout(p.id, r["holdout"])["state"] == "holdout_accepted"
        with pytest.raises(ValueError, match="training-approved"):
            registry.submit_holdout(p.id, r["holdout"])
        # Evaluation alone does not promote or modify process environment.
        assert registry.current()["revision"] == 0


def test_registry_blocks_holdout_leakage_across_experiments(tmp_path):
    from gigaforge.policy_registry import PolicyRegistry
    p = plan()
    with PolicyRegistry(tmp_path / "policy.db") as registry:
        registry.initialize(p.champion, p.environment_sha256)
        registry.register(p)
        with pytest.raises(ValueError, match="holdout task already assigned"):
            registry.register(replace(p, family_size=2))
        with pytest.raises(ValueError, match="training would reuse holdout"):
            registry.register(replace(p, train=(p.holdout[0],), holdout=tuple(f"new{i}" for i in range(16))))
        with pytest.raises(ValueError, match="holdout task already assigned"):
            registry.register(replace(p, train=("new-train",), holdout=(p.train[0],)+tuple(f"fresh{i}" for i in range(16))))


def test_registry_rejects_stale_promotion_and_supports_auditable_rollback(tmp_path):
    from gigaforge.policy_registry import PolicyRegistry
    p = plan()
    q = replace(p, challenger=replace(p.champion, adaptive_react="active"), holdout=tuple(f"fresh{i}" for i in range(16)))
    path = tmp_path / "policy.db"
    with PolicyRegistry(path) as a, PolicyRegistry(path) as b:
        a.initialize(p.champion, p.environment_sha256)
        for experiment in (p, q):
            a.register(experiment)
            r = reports(experiment)
            a.submit_train(experiment.id, r["train"])
            a.submit_holdout(experiment.id, r["holdout"])
        with pytest.raises(ValueError, match="stale"):
            a.promote(p.id, expected_revision=1)
        assert a.promote(p.id, expected_revision=0)["revision"] == 1
        assert b.current()["genome_id"] == p.challenger.id
        with pytest.raises(ValueError, match="stale"):
            b.promote(q.id, expected_revision=1)
        assert b.rollback(0, expected_revision=1)["revision"] == 2
        assert a.current()["genome_id"] == p.champion.id
        # Even rollback to the old genome does not make old evidence fresh.
        with pytest.raises(ValueError, match="stale"):
            a.promote(q.id, expected_revision=2)
    with PolicyRegistry(path) as reopened:
        assert reopened.current()["revision"] == 2
        assert reopened.current()["source"] == "rollback:0"


def test_registry_rejected_trial_never_becomes_active(tmp_path):
    from gigaforge.policy_registry import PolicyRegistry
    p = plan()
    r = reports(p, loss=True)
    with PolicyRegistry(tmp_path / "policy.db") as registry:
        registry.initialize(p.champion, p.environment_sha256)
        registry.register(p)
        # In this fixture, 8 training failures turn into wins, except one;
        # force a genuine train regression by flipping an incumbent pass.
        r["train"]["champion"]["rows"][-1]["success"] = True
        assert registry.submit_train(p.id, r["train"])["state"] == "train_rejected"
        with pytest.raises(ValueError, match="not passed holdout"):
            registry.promote(p.id, expected_revision=0)
        assert registry.current()["revision"] == 0


def test_registry_cli_run_uses_active_policy_only_with_matching_environment(tmp_path):
    import json
    import subprocess
    import sys
    from gigaforge.policy_registry import PolicyRegistry
    p = plan()
    path = tmp_path / "policy.db"
    with PolicyRegistry(path) as registry:
        registry.initialize(p.champion, p.environment_sha256)
    command = [sys.executable, "-m", "gigaforge.policy_registry", str(path), "run"]
    child = ["--", sys.executable, "-c", "import os,json;print(json.dumps(os.environ['GIGAFORGE_REACT_ENGINE']))"]
    good = subprocess.run(command+[p.environment_sha256]+child, capture_output=True, text=True, timeout=15)
    assert good.returncode == 0 and json.loads(good.stdout) == "langgraph"
    bad = subprocess.run(command+["b"*64]+child, capture_output=True, text=True, timeout=15)
    assert bad.returncode != 0 and "fingerprint mismatch" in bad.stderr


def test_cost_gate_is_not_equivalent_to_token_gate():
    p = plan()
    r = reports(p)
    for row in r["train"]["challenger"]["rows"]:
        row["cost_micros"] = 120
    assert evaluate(p, r)["train_reason"] == "cost_inflation"
    p = plan(objective="efficiency")
    r = reports(p, quality=False)
    for row in r["holdout"]["challenger"]["rows"]:
        row["cost_micros"] = 101
    assert evaluate(p, r)["holdout_reason"] == "cost_inflation"


def test_legacy_identity_unchanged_and_off_explicitly_pinned():
    from dataclasses import asdict
    from gigaforge.evolution import fingerprint, VERSION
    p = plan()
    old = asdict(p)
    for arm in ('champion','challenger'):
        del old[arm]['intelligence']
        del old[arm]['navigation']
        del old[arm]['compass']
        del old[arm]['hypothesis']
    assert p.champion.id == fingerprint(old['champion'])
    assert p.id == fingerprint({'version':VERSION, **old})
    restored=ExperimentPlan.from_dict(old)
    assert restored.id==p.id and restored.champion.env()['GIGAFORGE_INTELLIGENCE']=='off'


def test_new_locus_uses_existing_preregistration_and_rollback(tmp_path):
    from gigaforge.policy_registry import PolicyRegistry
    champion=Genome(react_engine='native',adaptive_react='active')
    p=plan(champion=champion,challenger=replace(champion,intelligence='active'))
    r=reports(p)
    with PolicyRegistry(tmp_path/'policy.db') as registry:
        registry.initialize(champion,p.environment_sha256)
        registry.register(p)
        assert registry.trial(p.id,'train','champion')['env']['GIGAFORGE_INTELLIGENCE']=='off'
        assert registry.trial(p.id,'train','challenger')['env']['GIGAFORGE_INTELLIGENCE']=='active'
        registry.submit_train(p.id,r['train'])
        registry.submit_holdout(p.id,r['holdout'])
        assert registry.promote(p.id,expected_revision=0)['env']['GIGAFORGE_INTELLIGENCE']=='active'
        assert registry.rollback(0,expected_revision=1)['env']['GIGAFORGE_INTELLIGENCE']=='off'


def test_new_locus_does_not_allow_multi_control_experiment():
    p=plan()
    with pytest.raises(ValueError,match='single-locus'):
        replace(p,challenger=replace(p.champion,intelligence='active',react_engine='native'))
