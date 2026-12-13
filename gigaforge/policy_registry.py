"""Local EGEE policy registry: pre-registration, one-use holdout, CAS promotion.

The database enforces operational consistency within one trusted registry, not
cryptographic attestation of a benchmark, nor secrecy from its filesystem owner.
Promotion and rollback require an explicit operator command. Nothing is deployed
or written to the user's .env automatically.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import tempfile
import time
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

from gigaforge.evolution import ExperimentPlan, Genome, _paired, _report, evaluate, screen


def _dump(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def _load(value):
    return json.loads(value)


def _validate_digest(value):
    if not isinstance(value, str) or len(value) != 64 or any(ch not in "0123456789abcdef" for ch in value):
        raise ValueError("environment must be a SHA-256 digest")


class PolicyRegistry:
    def __init__(self, path: str | Path):
        path = Path(path).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS policy_history_v1 (
                    revision INTEGER PRIMARY KEY, genome TEXT NOT NULL,
                    environment_sha256 TEXT NOT NULL, source TEXT NOT NULL,
                    created_ns INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS experiments_v1 (
                    plan_id TEXT PRIMARY KEY, plan TEXT NOT NULL,
                    champion_revision INTEGER NOT NULL REFERENCES policy_history_v1(revision),
                    state TEXT NOT NULL CHECK(state IN ('registered','train_passed','train_rejected',
                        'holdout_accepted','holdout_rejected')),
                    train_reports TEXT, train_result TEXT, holdout_reports TEXT, verdict TEXT,
                    created_ns INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS task_assignments_v1 (
                    plan_id TEXT NOT NULL REFERENCES experiments_v1(plan_id),
                    split TEXT NOT NULL CHECK(split IN ('train','holdout')),
                    task TEXT NOT NULL, PRIMARY KEY(plan_id,task)
                );
                CREATE INDEX IF NOT EXISTS task_assignments_lookup_v1 ON task_assignments_v1(task,split);
                CREATE TABLE IF NOT EXISTS managed_trials_v1 (
                    plan_id TEXT NOT NULL REFERENCES experiments_v1(plan_id),
                    split TEXT NOT NULL CHECK(split IN ('train','holdout')),
                    arm TEXT NOT NULL CHECK(arm IN ('champion','challenger')),
                    state TEXT NOT NULL CHECK(state IN ('running','complete','failed')),
                    report TEXT, error TEXT, started_ns INTEGER NOT NULL, finished_ns INTEGER,
                    PRIMARY KEY(plan_id,split,arm)
                );
            """)
        except BaseException:
            self.db.close()
            raise

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.db.close()

    def initialize(self, genome: Genome, environment_sha256: str):
        _validate_digest(environment_sha256)
        with self._transaction():
            if self.db.execute("SELECT 1 FROM policy_history_v1 LIMIT 1").fetchone():
                raise ValueError("registry already initialized")
            self.db.execute("INSERT INTO policy_history_v1 VALUES (?,?,?,?,?)",
                            (0, _dump(asdict(genome)), environment_sha256, "initial", time.time_ns()))
        return self.current()

    def current(self):
        row = self.db.execute("SELECT * FROM policy_history_v1 ORDER BY revision DESC LIMIT 1").fetchone()
        if row is None:
            raise ValueError("registry not initialized")
        genome = Genome(**_load(row["genome"]))
        return {"revision": row["revision"], "genome": asdict(genome), "genome_id": genome.id,
                "environment_sha256": row["environment_sha256"], "source": row["source"], "env": genome.env()}

    def _experiment(self, plan_id):
        row = self.db.execute("SELECT * FROM experiments_v1 WHERE plan_id=?", (plan_id,)).fetchone()
        if row is None:
            raise ValueError("unknown experiment")
        return row

    def status(self, plan_id):
        row = self._experiment(plan_id)
        return {"plan_id": plan_id, "state": row["state"], "champion_revision": row["champion_revision"],
                "plan": _load(row["plan"]),
                "train_result": _load(row["train_result"]) if row["train_result"] else None,
                "verdict": _load(row["verdict"]) if row["verdict"] else None}

    def register(self, plan: ExperimentPlan):
        with self._transaction():
            current = self.current()
            if current["genome_id"] != plan.champion.id or current["environment_sha256"] != plan.environment_sha256:
                raise ValueError("plan does not match the current champion and environment")
            if self.db.execute("SELECT 1 FROM experiments_v1 WHERE plan_id=?", (plan.id,)).fetchone():
                raise ValueError("experiment already registered")
            # Strong v1 policy: every holdout task ID is reserved forever in
            # this registry. Training task IDs can be reused only for training.
            for task in plan.holdout:
                if self.db.execute("SELECT 1 FROM task_assignments_v1 WHERE task=? LIMIT 1", (task,)).fetchone():
                    raise ValueError(f"holdout task already assigned: {task}")
            for task in plan.train:
                if self.db.execute("SELECT 1 FROM task_assignments_v1 WHERE task=? AND split='holdout' LIMIT 1", (task,)).fetchone():
                    raise ValueError(f"training would reuse holdout task: {task}")
            self.db.execute("INSERT INTO experiments_v1 (plan_id,plan,champion_revision,state,created_ns) VALUES (?,?,?,'registered',?)",
                            (plan.id, _dump(asdict(plan)), current["revision"], time.time_ns()))
            self.db.executemany("INSERT INTO task_assignments_v1 VALUES (?,?,?)",
                                [(plan.id, split, task) for split in ("train", "holdout")
                                 for task in getattr(plan, split)])
        return self.status(plan.id)

    def submit_train(self, plan_id, arms):
        with self._transaction():
            row = self._experiment(plan_id)
            if row["state"] != "registered":
                raise ValueError("training evidence already submitted or experiment closed")
            plan = ExperimentPlan.from_dict(_load(row["plan"]))
            if not isinstance(arms, dict) or set(arms) != {"champion", "challenger"}:
                raise ValueError("expected champion and challenger reports")
            self._check_managed_reports(plan_id, "train", arms)
            metrics = _paired(*(_report(plan, "train", arm, arms[arm]) for arm in ("champion", "challenger")))
            reason = screen(plan, metrics, confirm=False)
            state = "train_passed" if reason == "pass" else "train_rejected"
            self.db.execute("UPDATE experiments_v1 SET state=?,train_reports=?,train_result=? WHERE plan_id=?",
                            (state, _dump(arms), _dump({"reason": reason, "metrics": metrics}), plan_id))
        return self.status(plan_id)

    def submit_holdout(self, plan_id, arms):
        with self._transaction():
            row = self._experiment(plan_id)
            if row["state"] != "train_passed":
                raise ValueError("holdout requires an open, training-approved experiment")
            plan = ExperimentPlan.from_dict(_load(row["plan"]))
            self._check_managed_reports(plan_id, "holdout", arms)
            verdict = evaluate(plan, {"train": _load(row["train_reports"]), "holdout": arms})
            state = "holdout_accepted" if verdict["accepted"] else "holdout_rejected"
            self.db.execute("UPDATE experiments_v1 SET state=?,holdout_reports=?,verdict=? WHERE plan_id=?",
                            (state, _dump(arms), _dump(verdict), plan_id))
        return self.status(plan_id)

    def promote(self, plan_id, *, expected_revision: int):
        with self._transaction():
            current = self.current()
            row = self._experiment(plan_id)
            if row["state"] != "holdout_accepted":
                raise ValueError("experiment has not passed holdout")
            if expected_revision != current["revision"] or row["champion_revision"] != current["revision"]:
                raise ValueError("stale champion revision; run a new experiment")
            plan = ExperimentPlan.from_dict(_load(row["plan"]))
            if plan.champion.id != current["genome_id"] or plan.environment_sha256 != current["environment_sha256"]:
                raise ValueError("champion or environment changed")
            self.db.execute("INSERT INTO policy_history_v1 VALUES (?,?,?,?,?)",
                            (current["revision"]+1, _dump(asdict(plan.challenger)), plan.environment_sha256,
                             f"promotion:{plan_id}", time.time_ns()))
        return self.current()

    def rollback(self, target_revision: int, *, expected_revision: int):
        with self._transaction():
            current = self.current()
            if expected_revision != current["revision"]:
                raise ValueError("stale champion revision")
            target = self.db.execute("SELECT * FROM policy_history_v1 WHERE revision=?", (target_revision,)).fetchone()
            if target is None or target_revision >= current["revision"]:
                raise ValueError("rollback target must be an earlier revision")
            self.db.execute("INSERT INTO policy_history_v1 VALUES (?,?,?,?,?)",
                            (current["revision"]+1, target["genome"], target["environment_sha256"],
                             f"rollback:{target_revision}", time.time_ns()))
        return self.current()

    def trial(self, plan_id, split, arm):
        row = self._experiment(plan_id)
        plan = ExperimentPlan.from_dict(_load(row["plan"]))
        manifest = plan.manifest(split, arm)
        if row["state"] != ("registered" if split == "train" else "train_passed"):
            raise ValueError("trial not open for this split")
        return {"manifest": manifest, "tasks": list(getattr(plan, split)), "env": getattr(plan, arm).env()}

    def _check_managed_reports(self, plan_id, split, arms):
        rows = list(self.db.execute(
            "SELECT arm,state,report FROM managed_trials_v1 WHERE plan_id=? AND split=?",
            (plan_id, split)))
        if not rows:
            return  # legacy manual evaluation remains supported
        if len(rows) != 2 or any(row["state"] != "complete" for row in rows):
            raise ValueError("managed split requires two complete managed trials; no manual substitution")
        if not isinstance(arms, dict) or set(arms) != {"champion", "challenger"}:
            raise ValueError("expected champion and challenger reports")
        if any(_dump(arms[row["arm"]]) != row["report"] for row in rows):
            raise ValueError("submitted report differs from the stored managed trial")

    def trial_result(self, plan_id, split, arm):
        row = self.db.execute(
            "SELECT * FROM managed_trials_v1 WHERE plan_id=? AND split=? AND arm=?",
            (plan_id, split, arm)).fetchone()
        if row is None:
            raise ValueError("no managed trial")
        return {"plan_id": plan_id, "split": split, "arm": arm, "state": row["state"],
                "report": _load(row["report"]) if row["report"] else None,
                "error": row["error"]}

    def run_trial(self, plan_id, split, arm, environment_sha256, command, *, timeout_s=3600):
        """Launch one trusted evaluator per arm, bind config, retain evidence.

        The child receives a private JSON spec via GIGAFORGE_TRIAL_SPEC and
        must emit a complete EGEE report on stdout. Stderr is inherited.
        Failure or crash consumes the launch. The operator must use a new
        experiment (fresh holdout) rather than rerun until a favorable result.
        This does not attest the evaluator, its environment or its results.
        """
        if not isinstance(command, (list, tuple)) or not command or any(
            not isinstance(arg, str) or not arg for arg in command
        ):
            raise ValueError("explicit evaluator command required")
        if type(timeout_s) is not int or not 1 <= timeout_s <= 86400:
            raise ValueError("invalid evaluator timeout")
        with self._transaction():
            spec = self.trial(plan_id, split, arm)
            if environment_sha256 != spec["manifest"]["environment_sha256"]:
                raise ValueError("environment fingerprint mismatch")
            plan = ExperimentPlan.from_dict(_load(self._experiment(plan_id)["plan"]))
            if self.db.execute("SELECT 1 FROM managed_trials_v1 WHERE plan_id=? AND split=? AND arm=?",
                               (plan_id, split, arm)).fetchone():
                raise ValueError("managed trial already launched; automatic retry forbidden")
            self.db.execute("INSERT INTO managed_trials_v1 (plan_id,split,arm,state,started_ns) VALUES (?,?,?,'running',?)",
                            (plan_id, split, arm, time.time_ns()))
        try:
            with tempfile.TemporaryDirectory(prefix="gf-trial-") as temp:
                spec_path = Path(temp) / "trial.json"
                spec_path.write_text(_dump(spec), encoding="utf-8")
                with tempfile.TemporaryFile() as output:
                    child = subprocess.run(list(command), env={**os.environ, **spec["env"],
                                           "GIGAFORGE_TRIAL_SPEC": str(spec_path)},
                                           stdout=output, check=False, timeout=timeout_s)
                    if child.returncode:
                        raise ValueError(f"evaluator exited with code {child.returncode}")
                    output.seek(0)
                    raw = output.read(16 * 1024 * 1024 + 1)
                    if len(raw) > 16 * 1024 * 1024:
                        raise ValueError("evaluator report exceeds 16 MiB")
                report = json.loads(raw.decode("utf-8"))
                _report(plan, split, arm, report)
                serialized = _dump(report)
            with self._transaction():
                self.trial(plan_id, split, arm)  # split must still be open
                self.db.execute("UPDATE managed_trials_v1 SET state='complete',report=?,finished_ns=? WHERE plan_id=? AND split=? AND arm=? AND state='running'",
                                (serialized, time.time_ns(), plan_id, split, arm))
            return report
        except BaseException as exc:
            # Never include arbitrary child output or credentials in the DB.
            with self._transaction():
                self.db.execute("UPDATE managed_trials_v1 SET state='failed',error=?,finished_ns=? WHERE plan_id=? AND split=? AND arm=? AND state='running'",
                                (type(exc).__name__, time.time_ns(), plan_id, split, arm))
            if isinstance(exc, subprocess.TimeoutExpired):
                raise ValueError("evaluator timed out; trial consumed") from exc
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init"); init.add_argument("genome", type=Path); init.add_argument("environment_sha256")
    reg = sub.add_parser("register"); reg.add_argument("plan", type=Path)
    sub.add_parser("current")
    for cmd in ("train", "holdout"):
        item = sub.add_parser(cmd); item.add_argument("plan_id"); item.add_argument("reports", type=Path)
    status = sub.add_parser("status"); status.add_argument("plan_id")
    trial = sub.add_parser("trial"); trial.add_argument("plan_id"); trial.add_argument("split", choices=("train", "holdout")); trial.add_argument("arm", choices=("champion", "challenger"))
    managed = sub.add_parser("trial-run", help="launch a registered evaluator once under its pinned policy")
    managed.add_argument("plan_id"); managed.add_argument("split", choices=("train", "holdout")); managed.add_argument("arm", choices=("champion", "challenger"))
    managed.add_argument("environment_sha256"); managed.add_argument("argv", nargs=argparse.REMAINDER)
    trial_result = sub.add_parser("trial-result", help="inspect a managed trial without rerunning it")
    trial_result.add_argument("plan_id"); trial_result.add_argument("split", choices=("train", "holdout")); trial_result.add_argument("arm", choices=("champion", "challenger"))
    promote = sub.add_parser("promote"); promote.add_argument("plan_id"); promote.add_argument("--expected-revision", type=int, required=True)
    rollback = sub.add_parser("rollback"); rollback.add_argument("revision", type=int); rollback.add_argument("--expected-revision", type=int, required=True)
    run = sub.add_parser("run", help="execute an operator-supplied command under the current policy")
    run.add_argument("environment_sha256"); run.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if args.command != "init" and not args.db.is_file():
        parser.error("registry does not exist; initialize explicitly")
    try:
        def load(path): return _load(path.read_text(encoding="utf-8"))
        with PolicyRegistry(args.db) as registry:
            if args.command == "init": result = registry.initialize(Genome(**load(args.genome)), args.environment_sha256)
            elif args.command == "register": result = registry.register(ExperimentPlan.from_dict(load(args.plan)))
            elif args.command == "current": result = registry.current()
            elif args.command == "status": result = registry.status(args.plan_id)
            elif args.command == "trial": result = registry.trial(args.plan_id, args.split, args.arm)
            elif args.command == "trial-result": result = registry.trial_result(args.plan_id, args.split, args.arm)
            elif args.command == "trial-run":
                command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
                result = registry.run_trial(args.plan_id, args.split, args.arm, args.environment_sha256, command)
            elif args.command == "train": result = registry.submit_train(args.plan_id, load(args.reports))
            elif args.command == "holdout": result = registry.submit_holdout(args.plan_id, load(args.reports))
            elif args.command == "promote": result = registry.promote(args.plan_id, expected_revision=args.expected_revision)
            elif args.command == "rollback": result = registry.rollback(args.revision, expected_revision=args.expected_revision)
            else:
                current = registry.current()
                if args.environment_sha256 != current["environment_sha256"]:
                    raise ValueError("environment fingerprint mismatch")
                command = args.argv[1:] if args.argv[:1] == ["--"] else args.argv
                if not command:
                    raise ValueError("explicit command required")
                return subprocess.run(command, env={**os.environ, **current["env"]}, check=False).returncode
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
