"""ForgeEnergetics: shared, durable admission at model transport boundaries.

Units are conservative local allocation units (serialized input bytes + an
explicit output token ceiling + fixed overhead), NOT a provider billing limit.
Reports can increase a charge, but never release reservations. The operator
must initialize a private ledger explicitly and pin its random identity.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import stat
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from gigaforge.client.errors import BudgetExceeded
from gigaforge.resource_envelope import AdmissionDenied, ResourceEnvelope, _units

PATH_ENV = "GIGAFORGE_ENERGY_LEDGER"
ID_ENV = "GIGAFORGE_ENERGY_ID"
OVERHEAD = 64


@dataclass(frozen=True)
class EnergyBudget:
    path: Path
    identity: str

    @classmethod
    def from_env(cls) -> EnergyBudget | None:
        path, identity = os.getenv(PATH_ENV, ""), os.getenv(ID_ENV, "")
        if not path and not identity:
            return None
        if not path or not Path(path).is_absolute() or not re.fullmatch(r"[0-9a-f]{32}", identity):
            raise BudgetExceeded("energy ledger requires an absolute path and a pinned 32-hex identity")
        return cls(Path(path), identity)

    @classmethod
    def initialize(cls, path: Path, cap: int) -> EnergyBudget:
        _units(cap, positive=True)
        path = path.absolute()
        identity = uuid.uuid4().hex
        # Never overwrite/reset an existing ledger. Parent must already exist.
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(fd)
        with ResourceEnvelope(path, cap) as env:
            with env.db:
                env.db.execute("CREATE TABLE energy_identity_v1 (id INTEGER PRIMARY KEY CHECK(id=1), identity TEXT NOT NULL)")
                env.db.execute("INSERT INTO energy_identity_v1 VALUES (1,?)", (identity,))
        return cls(path, identity)

    @contextmanager
    def _open(self):
        # mode=rw is critical: ResourceEnvelope's normal constructor would
        # create a new database if an existing ledger were accidentally lost.
        db = None
        try:
            st = self.path.lstat()
            if not stat.S_ISREG(st.st_mode) or (os.name == "posix" and st.st_mode & 0o077):
                raise BudgetExceeded("energy ledger must be a private regular file")
            db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True, timeout=10)
            db.execute("PRAGMA synchronous=FULL")
            row = db.execute("SELECT identity FROM energy_identity_v1 WHERE id=1").fetchone()
            if row != (self.identity,):
                raise BudgetExceeded("energy ledger identity mismatch")
            cap = db.execute("SELECT cap FROM envelope_v1 WHERE id=1").fetchone()
            if cap is None:
                raise BudgetExceeded("energy ledger missing capacity")
            # Reuse the portfolio's exact reservation and settlement rules,
            # without its create-if-missing constructor.
            env = ResourceEnvelope.__new__(ResourceEnvelope)
            env.cap, env.db = _units(cap[0], positive=True), db
            yield env
        except AdmissionDenied as exc:
            raise BudgetExceeded(str(exc)) from exc
        except (OSError, sqlite3.Error, ValueError, KeyError) as exc:
            raise BudgetExceeded(f"energy ledger admission/reconciliation failed: {type(exc).__name__}") from exc
        finally:
            if db is not None:
                db.close()

    def summary(self) -> dict[str, Any]:
        with self._open() as env:
            from gigaforge.economy import schema, balances, current_scope, contingency_held, live_headroom
            env.db.execute("BEGIN")  # consistent read snapshot across claims and grants
            grants, held = balances(env.db) if schema(env.db) else ({}, 0)
            # No claim keys, request content or paths in the model-facing view.
            counts = {"pending": 0, "unknown": 0, "reported": 0, "verified": 0}
            charged = 0
            for amount, status in env.db.execute("SELECT charged,status FROM claims_v1"):
                charged += _units(amount)
                counts[status] += 1
            result = {"capacity": env.cap, "charged": charged,
                      "remaining": max(0, env.cap - charged - held),
                      "overdrawn": max(0, charged + held - env.cap),
                      "pending_attempts": counts["pending"], "unknown_attempts": counts["unknown"]}
            if grants:
                result["delegated_held"] = held
                result["delegations"] = {status: sum(r["status"] == status for r in grants.values())
                                         for status in ("open", "closed", "frozen")}
            pool = contingency_held(env.db)
            if pool:
                result["contingency_held"] = pool
            scope = current_scope.get()
            if scope is not None:
                if scope.budget != self or scope.key not in grants:
                    raise BudgetExceeded("energy scope identity mismatch")
                result["scope"] = dict(grants[scope.key])
                extra = live_headroom(env.db, scope.key, grants[scope.key])
                if extra is not None:
                    result["scope"]["contingency_available"] = 0 if result["overdrawn"] else extra
                if result["overdrawn"]:
                    result["scope"]["remaining"] = 0
            return result

    def reserve(self, amount: int) -> str:
        key = "model-" + uuid.uuid4().hex
        from gigaforge.economy import reserve, current_scope
        scope = current_scope.get()
        if scope is not None and scope.budget != self:
            raise BudgetExceeded("energy scope identity mismatch")
        with self._open() as env:
            reserve(env.db, env.cap, key, amount, scope.key if scope else None)
        return key

    def delegate(self, amounts: list[int], *, maxima: list[int] | None = None,
                 contingency: int = 0, live: list[bool] | None = None):
        from gigaforge.economy import allocate, Scope, current_scope
        if current_scope.get() is not None:
            raise BudgetExceeded("nested energy delegation is unsupported")
        with self._open() as env:
            return [Scope(self, k) for k in allocate(env.db, env.cap, amounts, maxima, contingency=contingency, live=live)]

    def seal(self, scopes) -> list[dict]:
        from gigaforge.economy import close
        if any(s.budget != self for s in scopes):
            raise BudgetExceeded("energy scope identity mismatch")
        with self._open() as env:
            return close(env.db, [s.key for s in scopes])

    def seal_and_redistribute(self, source, recipients):
        """Coordinator-only atomic completion and bounded same-batch transfer."""
        from gigaforge.economy import close_and_redistribute, current_scope
        if current_scope.get() is not None:
            raise BudgetExceeded("energy redistribution requires an unscoped coordinator")
        recipients = list(recipients)
        if source.budget != self or any(s.budget != self for s in recipients):
            raise BudgetExceeded("energy scope identity mismatch")
        with self._open() as env:
            return close_and_redistribute(env.db, env.cap, source.key, [s.key for s in recipients])

    def settle(self, key: str, actual: int | None) -> None:
        with self._open() as env:
            env.settle(key, actual)


def allocation_units(payload: Mapping[str, Any]) -> int:
    ceiling = payload.get("max_tokens")
    if type(ceiling) is not int or ceiling <= 0:
        raise BudgetExceeded("energy admission requires an explicit positive max_tokens")
    try:
        size = len(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                              separators=(",", ":"), allow_nan=False).encode("utf-8"))
        return _units(size + ceiling + OVERHEAD, positive=True)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise BudgetExceeded("cannot estimate energy allocation for request") from exc


@dataclass
class Attempt:
    actual: int | None = None

    def observe(self, usage: Any, *, estimated: bool = False) -> None:
        if estimated or not isinstance(usage, Mapping):
            return
        total = usage.get("total_tokens")
        parts = (usage.get("prompt_tokens"), usage.get("completion_tokens"))
        values = [total] if type(total) is int and 0 <= total < 2**63 else []
        if all(type(n) is int and 0 <= n < 2**63 for n in parts) and sum(parts) < 2**63:
            values.append(sum(parts))
        if values:
            self.actual = max(self.actual or 0, *values)


@contextmanager
def model_attempt(budget: EnergyBudget | None, payload: Mapping[str, Any]):
    if EnergyBudget.from_env() != budget:
        raise BudgetExceeded("energy configuration changed after client construction; rebuild client")
    from gigaforge.economy import current_scope
    scope = current_scope.get()
    if scope is not None and scope.budget != budget:
        raise BudgetExceeded("energy scope identity mismatch")
    receipt = Attempt()
    if budget is None:
        yield receipt
        return
    key = budget.reserve(allocation_units(payload))
    # No SQLite transaction or connection held over network await. A hard
    # crash leaves pending, cancellation/timeout settles unknown unless usage
    # was already reported. Settlement failures propagate (never retry blindly).
    try:
        yield receipt
    finally:
        budget.settle(key, receipt.actual)


def resource_frame() -> dict[str, Any] | None:
    budget = EnergyBudget.from_env()
    if budget is None:
        from gigaforge.economy import current_scope
        return {"units": "local_allocation_not_billing", "status": "unavailable"} if current_scope.get() else None
    try:
        return {"units": "local_allocation_not_billing", **budget.summary()}
    except BudgetExceeded:
        return {"units": "local_allocation_not_billing", "status": "unavailable"}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("path", type=Path)
    init.add_argument("--cap", type=int, required=True)
    inspect = sub.add_parser("inspect")
    inspect.add_argument("path", type=Path)
    inspect.add_argument("--id", required=True)
    args = parser.parse_args(argv)
    if args.command == "init":
        budget = EnergyBudget.initialize(args.path, args.cap)
        print(json.dumps({PATH_ENV: str(budget.path), ID_ENV: budget.identity, **budget.summary()}, indent=2))
    else:
        budget = EnergyBudget(args.path.absolute(), args.id)
        print(json.dumps(budget.summary(), indent=2))


if __name__ == "__main__":
    main()
