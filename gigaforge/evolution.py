"""Evidence-gated policy evolution for existing GigaForge controls.

A plan declares a single challenger, immutable task IDs, a shared environment
fingerprint and a testing family size before evaluation. Reports are supplied
by an independent evaluator; this module validates their structure, not their
truthfulness. It never rewrites safety policy or deploys a challenger.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Mapping

VERSION = "egee-v1"


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


@dataclass(frozen=True)
class Genome:
    """An intentionally small, executable policy surface; no arbitrary code."""
    react_engine: str = "langgraph"
    adaptive_react: str = "shadow"
    context_tools: str = "on"
    intelligence: str = "off"
    navigation: str = "off"
    compass: str = "off"
    hypothesis: str = "off"

    def __post_init__(self):
        if self.react_engine not in ("langgraph", "native"):
            raise ValueError("unsupported ReAct engine")
        if self.adaptive_react not in ("off", "shadow", "active"):
            raise ValueError("unsupported adaptive policy")
        if self.context_tools not in ("off", "on"):
            raise ValueError("unsupported context tools policy")
        if self.intelligence not in ("off", "shadow", "active"):
            raise ValueError("unsupported metacognitive policy")
        if self.navigation not in ("off", "active"):
            raise ValueError("unsupported navigation policy")
        if self.compass not in ("off", "shadow", "active"):
            raise ValueError("unsupported compass policy")
        if self.hypothesis not in ("off", "active"):
            raise ValueError("unsupported hypothesis policy")

    def identity_fields(self):
        # Off was the implicit behavior of v1 before Wave 19. Preserve the
        # old genome and experiment digests exactly, including stored trials.
        fields = asdict(self)
        if self.intelligence == "off":
            del fields["intelligence"]
        if self.navigation == "off":
            del fields["navigation"]
        if self.compass == "off":
            del fields["compass"]
        if self.hypothesis == "off":
            del fields["hypothesis"]
        return fields

    @property
    def id(self):
        return fingerprint(self.identity_fields())

    def env(self):
        return {"GIGAFORGE_REACT_ENGINE": self.react_engine,
                "GIGAFORGE_ADAPTIVE_REACT": self.adaptive_react,
                "GIGAFORGE_CONTEXT_TOOLS": self.context_tools,
                "GIGAFORGE_INTELLIGENCE": self.intelligence,
                "GIGAFORGE_NAVIGATION": self.navigation,
                "GIGAFORGE_COMPASS": self.compass,
                "GIGAFORGE_HYPOTHESIS": self.hypothesis}

    def neighbors(self):
        """Deterministic single-locus mutations for attribution (not deployment)."""
        return tuple(replace(self, **{key: value})
                     for key, values in (("react_engine", ("langgraph", "native")),
                                         ("adaptive_react", ("off", "shadow", "active")),
                                         ("context_tools", ("off", "on")),
                                         ("intelligence", ("off", "shadow", "active")),
                                         ("navigation", ("off", "active")),
                                         ("compass", ("off", "shadow", "active")),
                                         ("hypothesis", ("off", "active")))
                     for value in values if getattr(self, key) != value)


def _tasks(values):
    if not isinstance(values, (tuple, list)) or not values:
        raise ValueError("expected a nonempty task list")
    if any(type(x) is not str or not x or x.strip() != x for x in values):
        raise ValueError("invalid task ID")
    if len(set(values)) != len(values):
        raise ValueError("duplicate task ID")
    return tuple(sorted(values))


@dataclass(frozen=True)
class ExperimentPlan:
    champion: Genome
    challenger: Genome
    train: tuple[str, ...]
    holdout: tuple[str, ...]
    environment_sha256: str
    family_size: int = 1
    objective: str = "quality"

    def __post_init__(self):
        if not isinstance(self.champion, Genome) or not isinstance(self.challenger, Genome):
            raise ValueError("policies must be genomes")
        if self.champion == self.challenger:
            raise ValueError("no-op challenger")
        if self.challenger not in self.champion.neighbors():
            raise ValueError("only single-locus challengers are permitted in v1")
        object.__setattr__(self, "train", _tasks(self.train))
        object.__setattr__(self, "holdout", _tasks(self.holdout))
        if set(self.train) & set(self.holdout):
            raise ValueError("train and holdout overlap")
        if len(self.holdout) < 12:
            raise ValueError("at least 12 holdout tasks required")
        if not isinstance(self.environment_sha256, str) or len(self.environment_sha256) != 64 or any(
            ch not in "0123456789abcdef" for ch in self.environment_sha256
        ):
            raise ValueError("environment must be a SHA-256 digest")
        if type(self.family_size) is not int or not 1 <= self.family_size <= 1000:
            raise ValueError("invalid preregistered family size")
        if self.objective not in ("quality", "efficiency"):
            raise ValueError("objective must be quality or efficiency")

    @property
    def id(self):
        fields = asdict(self)
        fields["champion"] = self.champion.identity_fields()
        fields["challenger"] = self.challenger.identity_fields()
        return fingerprint({"version": VERSION, **fields})

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        for arm in ("champion", "challenger"):
            data[arm] = Genome(**data[arm])
        return cls(**data)

    def manifest(self, split, arm):
        if split not in ("train", "holdout") or arm not in ("champion", "challenger"):
            raise ValueError("unknown experiment split or arm")
        return {"version": VERSION, "plan_id": self.id, "split": split, "arm": arm,
                "genome_id": getattr(self, arm).id, "environment_sha256": self.environment_sha256}


def _report(plan, split, arm, report):
    if not isinstance(report, Mapping) or report.get("manifest") != plan.manifest(split, arm):
        raise ValueError(f"manifest mismatch for {split}/{arm}")
    rows = report.get("rows")
    if not isinstance(rows, list):
        raise ValueError("report rows must be a list")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid report row")
        name, success, tokens = row.get("name"), row.get("success"), row.get("tokens_total")
        cost = row.get("cost_micros")
        if type(name) is not str or not name or name in result:
            raise ValueError("missing or duplicate task ID")
        if (type(success) is not bool or type(tokens) is not int or tokens < 0
                or type(cost) is not int or cost < 0):
            raise ValueError(f"invalid measurement: {name}")
        # A failed/missing provider run must be explicitly classified by the
        # evaluator. Missing rows cannot be treated as zero-token failures.
        if row.get("complete") is not True:
            raise ValueError(f"incomplete run: {name}")
        result[name] = (success, tokens, cost)
    if set(result) != set(getattr(plan, split)):
        raise ValueError(f"task set mismatch for {split}/{arm}")
    return result


def _exact_p(wins, losses):
    n = wins + losses
    if not n:
        return 1.0
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(wins, losses)+1)) / (2 ** n))


def _paired(left, right):
    names = sorted(left)
    wins = [n for n in names if not left[n][0] and right[n][0]]
    losses = [n for n in names if left[n][0] and not right[n][0]]
    saved = sum(right[n][1] < left[n][1] for n in names)
    spent = sum(right[n][1] > left[n][1] for n in names)
    baseline = sum(left[n][1] for n in names)
    candidate = sum(right[n][1] for n in names)
    baseline_cost = sum(left[n][2] for n in names)
    candidate_cost = sum(right[n][2] for n in names)
    return {"tasks": len(names), "wins": wins, "regressions": losses,
            "quality_p": _exact_p(len(wins), len(losses)), "token_p": _exact_p(saved, spent),
            "token_savings": (baseline-candidate)/baseline if baseline else None,
            "baseline_tokens": baseline, "candidate_tokens": candidate,
            "baseline_cost_micros": baseline_cost, "candidate_cost_micros": candidate_cost,
            "token_wins": saved, "token_losses": spent}


def screen(plan: ExperimentPlan, metrics: Mapping[str, Any], *, confirm: bool) -> str:
    alpha = .05 / plan.family_size
    if metrics["regressions"]:
        return "quality_regression"
    if plan.objective == "quality":
        if not metrics["wins"]:
            return "no_quality_gain"
        if metrics["candidate_tokens"] * 10 > metrics["baseline_tokens"] * 11:
            return "token_inflation"
        if metrics["candidate_cost_micros"] * 10 > metrics["baseline_cost_micros"] * 11:
            return "cost_inflation"
        if confirm and metrics["quality_p"] >= alpha:
            return "quality_evidence_insufficient"
    else:
        if metrics["wins"]:
            return "outcomes_changed_use_quality_objective"
        if metrics["baseline_tokens"] <= 0 or metrics["candidate_tokens"]*100 > metrics["baseline_tokens"]*95:
            return "token_savings_insufficient"
        if metrics["candidate_cost_micros"] > metrics["baseline_cost_micros"]:
            return "cost_inflation"
        if confirm and (metrics["token_wins"] <= metrics["token_losses"] or metrics["token_p"] >= alpha):
            return "efficiency_evidence_insufficient"
    return "pass"


def evaluate(plan: ExperimentPlan, reports: Mapping[str, Any]) -> dict:
    """Screen on train; then confirm the prespecified objective on holdout.

    Two-sided exact paired tests with Bonferroni correction across the declared
    family. Quality: zero observed regressions, positive net wins, <=10% total
    token and monetary cost inflation. Efficiency: identical outcomes, >=5%
    aggregate token savings, no monetary cost inflation and a significant paired sign test. These are conservative
    empirical promotion recommendations, not population-level guarantees.
    """
    pairs = {}
    if set(reports) != {"train", "holdout"}:
        raise ValueError("expected exactly train and holdout reports")
    for split in ("train", "holdout"):
        arms = reports[split]
        if not isinstance(arms, Mapping) or set(arms) != {"champion", "challenger"}:
            raise ValueError(f"invalid arms for {split}")
        pairs[split] = _paired(*(_report(plan, split, arm, arms[arm])
                                  for arm in ("champion", "challenger")))
    alpha = .05 / plan.family_size
    train_reason = screen(plan, pairs["train"], confirm=False)
    holdout_reason = screen(plan, pairs["holdout"], confirm=True) if train_reason == "pass" else "not_eligible"
    accepted = train_reason == holdout_reason == "pass"
    return {"version": VERSION, "plan_id": plan.id, "objective": plan.objective,
            "evidence_sha256": fingerprint(reports), "accepted": accepted,
            "train_reason": train_reason, "holdout_reason": holdout_reason, "alpha": alpha,
            "metrics": pairs, "candidate_env": plan.challenger.env() if accepted else None,
            "caveat": "Recommendation only. Independent evaluator must enforce preregistration, single-use holdout, identical budgets/models/seeds/environment and independent task units. No automatic deployment."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    neighbors = sub.add_parser("neighbors", help="list single-locus challengers")
    neighbors.add_argument("genome", type=Path)
    plan_cmd = sub.add_parser("manifest", help="print plan ID and report manifests")
    plan_cmd.add_argument("plan", type=Path)
    gate = sub.add_parser("evaluate", help="validate matched train/holdout reports")
    gate.add_argument("plan", type=Path)
    gate.add_argument("reports", type=Path)
    args = parser.parse_args(argv)
    try:
        def load(path):
            return json.loads(path.read_text(encoding="utf-8"))
        if args.command == "neighbors":
            genome = Genome(**load(args.genome))
            output = [{"genome": asdict(g), "id": g.id, "env": g.env()} for g in genome.neighbors()]
        else:
            plan = ExperimentPlan.from_dict(load(args.plan))
            if args.command == "manifest":
                output = {"plan_id": plan.id, "manifests": {s: {a: plan.manifest(s, a)
                          for a in ("champion", "challenger")} for s in ("train", "holdout")}}
            else:
                output = evaluate(plan, load(args.reports))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False))
    return int(args.command == "evaluate" and not output["accepted"])


if __name__ == "__main__":
    raise SystemExit(main())
