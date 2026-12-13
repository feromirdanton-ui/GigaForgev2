"""ForgeEconomy and ForgeEquilibrium: durable delegation of local units.

All helpers operate on the existing EnergyBudget SQLite transaction. Open or
frozen grants hold their unused capacity; actual model claims are counted once.
Unused capacity of a normally closed grant can be released or atomically
redirected to an unstarted grant in the same explicitly elastic batch. This is
not a provider billing bound or an isolation boundary for untrusted Python code.
"""
from __future__ import annotations

from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Mapping
import uuid

from gigaforge.resource_envelope import AdmissionDenied, _units


@dataclass(frozen=True)
class Scope:
    budget: Any
    key: str


current_scope: ContextVar[Scope | None] = ContextVar('energy_scope', default=None)


@contextmanager
def scoped(scope: Scope | None):
    if scope is None:
        yield
        return
    if current_scope.get() is not None:
        raise AdmissionDenied('nested energy delegation is unsupported')
    token = current_scope.set(scope)
    try:
        yield
    finally:
        current_scope.reset(token)


def submit_scoped(pool, fn, *args, **kwargs):
    """Propagate only the host energy scope, not unrelated context state."""
    scope = current_scope.get()
    if scope is None:
        return pool.submit(fn, *args, **kwargs)

    def invoke():
        with scoped(scope):
            return fn(*args, **kwargs)
    return pool.submit(invoke)


def energy_units(item: Any) -> int:
    value = item.get('energy_units', 0) if isinstance(item, Mapping) else getattr(item, 'energy_units', 0)
    return _units(value)


def energy_max_units(item: Any) -> int:
    """Zero means fixed; an elastic maximum is separate from the initial hold."""
    value = item.get('energy_max_units', 0) if isinstance(item, Mapping) else getattr(item, 'energy_max_units', 0)
    maximum = _units(value)
    initial = energy_units(item)
    if maximum and (not initial or maximum < initial):
        raise ValueError('energy maximum requires a positive initial quota no larger than the maximum')
    return maximum


def energy_contingency_units(item: Any) -> int:
    """Contribution to a shared batch reserve, not another actor quota."""
    value = item.get('energy_contingency_units', 0) if isinstance(item, Mapping) else getattr(item, 'energy_contingency_units', 0)
    return _units(value)


def energy_live(item: Any) -> bool:
    value = item.get('energy_live', False) if isinstance(item, Mapping) else getattr(item, 'energy_live', False)
    if type(value) is not bool:
        raise ValueError('energy_live must be boolean')
    return value


def contingency_schema(db, *, create=False) -> bool:
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('energy_contingencies_v1','energy_live_grants_v1','energy_draws_v1')")}
    if names and len(names) != 3:
        raise AdmissionDenied('incomplete energy contingency schema')
    if names:
        if not redistribution_schema(db):
            raise AdmissionDenied('missing contingency batch limits')
        return True
    if not create:
        return False
    db.execute("CREATE TABLE energy_contingencies_v1 (batch_key TEXT PRIMARY KEY, initial INTEGER NOT NULL, remaining INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('open','closed')))")
    db.execute("CREATE TABLE energy_live_grants_v1 (grant_key TEXT PRIMARY KEY REFERENCES energy_grants_v1(key))")
    db.execute("CREATE TABLE energy_draws_v1 (claim TEXT PRIMARY KEY REFERENCES claims_v1(key), grant_key TEXT NOT NULL, batch_key TEXT NOT NULL, units INTEGER NOT NULL, prior_cap INTEGER NOT NULL, new_cap INTEGER NOT NULL)")
    return True


def contingency_held(db) -> int:
    if not contingency_schema(db):
        return 0
    held = 0
    for initial, remaining, status in db.execute('SELECT initial,remaining,status FROM energy_contingencies_v1'):
        if _units(remaining) > _units(initial, positive=True) or (status == 'closed' and remaining):
            raise AdmissionDenied('energy contingency integrity mismatch')
        held += remaining
    return held


def live_headroom(db, scope: str, row: dict) -> int | None:
    """Snapshot of possible additional units; not a promise or reservation."""
    if not contingency_schema(db):
        return None
    limit = db.execute("SELECT l.maximum,p.remaining,p.status FROM energy_live_grants_v1 g "
                       "JOIN energy_grant_limits_v1 l ON l.grant_key=g.grant_key "
                       "JOIN energy_contingencies_v1 p ON p.batch_key=l.batch_key WHERE g.grant_key=?", (scope,)).fetchone()
    if limit is None:
        return None
    maximum, remaining, status = limit
    if row['capacity'] > _units(maximum, positive=True):
        raise AdmissionDenied('energy live maximum integrity mismatch')
    if row['status'] != 'open' or status != 'open' or row['pending_attempts'] or row['unknown_attempts'] or row['overdrawn']:
        return 0
    return min(_units(remaining), maximum - row['capacity'])


def release_finished_contingencies(db):
    # An abandoned or frozen actor retains the pool hold. No automatic crash
    # reclamation. Closing every member normally releases only unused units.
    if contingency_schema(db):
        db.execute("UPDATE energy_contingencies_v1 SET remaining=0,status='closed' WHERE status='open' AND NOT EXISTS ("
                   "SELECT 1 FROM energy_grant_limits_v1 l JOIN energy_grants_v1 g ON g.key=l.grant_key "
                   "WHERE l.batch_key=energy_contingencies_v1.batch_key AND g.status!='closed')")


def schema(db, *, create=False) -> bool:
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('energy_grants_v1','energy_grant_claims_v1')")}
    if len(names) == 1:
        raise AdmissionDenied('incomplete energy delegation schema')
    if names:
        return True
    if not create:
        return False
    db.execute("CREATE TABLE energy_grants_v1 (key TEXT PRIMARY KEY, cap INTEGER NOT NULL, status TEXT NOT NULL CHECK(status IN ('open','closed','frozen')))")
    db.execute("CREATE TABLE energy_grant_claims_v1 (claim TEXT PRIMARY KEY, grant_key TEXT NOT NULL REFERENCES energy_grants_v1(key))")
    db.execute("CREATE INDEX energy_grant_claims_by_grant ON energy_grant_claims_v1(grant_key)")
    return True


def balances(db):
    """Snapshot in the caller's transaction; Python ints avoid SUM overflow."""
    grants = {key: {'capacity': _units(cap, positive=True), 'status': status, 'charged': 0, 'pending_attempts': 0, 'unknown_attempts': 0}
              for key, cap, status in db.execute('SELECT key,cap,status FROM energy_grants_v1')}
    for key, charged, status in db.execute('SELECT g.grant_key,c.charged,c.status FROM energy_grant_claims_v1 g LEFT JOIN claims_v1 c ON c.key=g.claim'):
        row = grants[key]
        row['charged'] += _units(charged)
        row['pending_attempts'] += int(status == 'pending')
        row['unknown_attempts'] += int(status == 'unknown')
    held = 0
    for row in grants.values():
        row['remaining'] = max(0, row['capacity'] - row['charged']) if row['status'] == 'open' else 0
        row['overdrawn'] = max(0, row['charged'] - row['capacity'])
        if row['status'] != 'closed':
            held += max(0, row['capacity'] - row['charged'])
    return grants, held + contingency_held(db)


def reserve(db, cap: int, key: str, amount: int, scope: str | None):
    _units(amount, positive=True)
    with db:
        db.execute('BEGIN IMMEDIATE')
        enabled = schema(db)
        grants, held = balances(db) if enabled else ({}, 0)
        charged = sum(_units(r[0]) for r in db.execute('SELECT charged FROM claims_v1'))
        draw = None
        if scope is not None:
            row = grants.get(scope)
            if row is None or row['status'] != 'open':
                raise AdmissionDenied('delegated energy quota exhausted or closed')
            # This claim replaces part of an already held grant, so do not
            # charge the global commitment twice. Reported overruns can still
            # make the ledger insolvent and block even reserved branches.
            if charged + held > cap:
                raise AdmissionDenied('global energy commitments exceeded')
            shortage = max(0, amount - row['remaining'])
            if shortage:
                # No release/re-reserve window. Increasing the grant and
                # decreasing its pool cancel exactly before inserting the claim.
                extra = live_headroom(db, scope, row)
                if extra is None or shortage > extra:
                    raise AdmissionDenied('delegated energy quota exhausted or closed')
                batch, = db.execute('SELECT batch_key FROM energy_grant_limits_v1 WHERE grant_key=?', (scope,)).fetchone()
                old = row['capacity']
                db.execute('UPDATE energy_contingencies_v1 SET remaining=remaining-? WHERE batch_key=?', (shortage, batch))
                db.execute('UPDATE energy_grants_v1 SET cap=? WHERE key=?', (old + shortage, scope))
                draw = (key, scope, batch, shortage, old, old + shortage)
        elif charged + held + amount > cap:
            raise AdmissionDenied('resource envelope exhausted (including delegated energy)')
        db.execute("INSERT INTO claims_v1 VALUES (?,?,?,NULL,'pending')", (key, amount, amount))
        if scope is not None:
            db.execute('INSERT INTO energy_grant_claims_v1 VALUES (?,?)', (key, scope))
        if draw is not None:
            db.execute('INSERT INTO energy_draws_v1 VALUES (?,?,?,?,?,?)', draw)


def redistribution_schema(db, *, create=False) -> bool:
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('energy_grant_limits_v1','energy_transfers_v1')")}
    if len(names) == 1:
        raise AdmissionDenied('incomplete energy redistribution schema')
    if names:
        return True
    if not create:
        return False
    db.execute("CREATE TABLE energy_grant_limits_v1 (grant_key TEXT PRIMARY KEY REFERENCES energy_grants_v1(key), batch_key TEXT NOT NULL, maximum INTEGER NOT NULL)")
    db.execute("CREATE TABLE energy_transfers_v1 (source TEXT NOT NULL REFERENCES energy_grants_v1(key), recipient TEXT NOT NULL REFERENCES energy_grants_v1(key), units INTEGER NOT NULL, prior_cap INTEGER NOT NULL, new_cap INTEGER NOT NULL, PRIMARY KEY(source,recipient))")
    return True


def allocate(db, cap: int, amounts: list[int], maxima: list[int] | None = None,
             *, contingency: int = 0, live: list[bool] | None = None) -> list[str]:
    if not 1 <= len(amounts) <= 32:
        raise ValueError('energy delegation requires 1–32 allocations')
    total = sum(_units(a, positive=True) for a in amounts)
    ceilings = list(amounts) if maxima is None else list(maxima)
    if len(ceilings) != len(amounts) or any(_units(m, positive=True) < a for a, m in zip(amounts, ceilings)):
        raise ValueError('energy maxima must cover all initial allocations')
    contingency = _units(contingency)
    eligible = [False] * len(amounts) if live is None else list(live)
    if len(eligible) != len(amounts) or any(type(v) is not bool for v in eligible):
        raise ValueError('invalid energy live eligibility')
    if bool(contingency) != any(eligible) or any(v and m <= a for v, m, a in zip(eligible, ceilings, amounts)):
        raise ValueError('live energy needs a contingency pool and an elastic maximum')
    total += contingency
    elastic = ceilings != list(amounts)
    keys = ['grant-' + uuid.uuid4().hex for _ in amounts]
    with db:
        db.execute('BEGIN IMMEDIATE')
        schema(db, create=True)
        _, held = balances(db)
        charged = sum(_units(r[0]) for r in db.execute('SELECT charged FROM claims_v1'))
        if charged + held + total > cap:
            raise AdmissionDenied('insufficient global energy for delegation batch')
        db.executemany("INSERT INTO energy_grants_v1 VALUES (?,?,'open')", zip(keys, amounts))
        if elastic:
            redistribution_schema(db, create=True)
            batch = 'batch-' + uuid.uuid4().hex
            db.executemany('INSERT INTO energy_grant_limits_v1 VALUES (?,?,?)',
                           [(k, batch, m) for k, m in zip(keys, ceilings)])
            if contingency:
                contingency_schema(db, create=True)
                db.execute("INSERT INTO energy_contingencies_v1 VALUES (?,?,?,'open')", (batch, contingency, contingency))
                db.executemany('INSERT INTO energy_live_grants_v1 VALUES (?)', [(k,) for k,v in zip(keys, eligible) if v])
    return keys


def close(db, keys: list[str]) -> list[dict]:
    """Seal grants against late requests; pending claims freeze unused capacity.

    Never release the charged part, even for unknown usage. No automatic crash
    reclamation: an abandoned open/frozen grant retains its remaining hold.
    """
    with db:
        db.execute('BEGIN IMMEDIATE')
        if not schema(db):
            raise AdmissionDenied('missing energy delegation schema')
        grants, _ = balances(db)
        if any(k not in grants for k in keys):
            raise AdmissionDenied('unknown energy grant')
        for k in keys:
            row = grants[k]
            if row['status'] == 'open':
                db.execute('UPDATE energy_grants_v1 SET status=? WHERE key=?',
                           ('frozen' if row['pending_attempts'] else 'closed', k))
        release_finished_contingencies(db)
        updated, _ = balances(db)
        return [updated[k] for k in keys]


def close_and_redistribute(db, cap: int, source: str, recipients: list[str]) -> tuple[dict, list[tuple[str, int]]]:
    """Seal a completed grant and redirect its *unused* hold in one transaction.

    This is a trusted coordinator primitive, not a way for a child to request
    more resources. Recipients are ordered by the coordinator, must be in the
    same predeclared elastic batch and have no recorded attempts. The source
    cannot be reused after sealing, including after a lost response/crash.
    No uncommitted global units or charged reservations are transferred.
    """
    if not 1 <= len(recipients) <= 31 or source in recipients or len(set(recipients)) != len(recipients):
        raise ValueError('redistribution requires 1–31 distinct other recipients')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if not schema(db) or not redistribution_schema(db):
            raise AdmissionDenied('missing elastic energy batch')
        grants, held = balances(db)
        limits = {k: (batch, _units(maximum, positive=True)) for k, batch, maximum in
                  db.execute('SELECT grant_key,batch_key,maximum FROM energy_grant_limits_v1')}
        if source not in grants or source not in limits or any(
            k not in grants or k not in limits or limits[k][0] != limits[source][0]
            for k in recipients
        ):
            raise AdmissionDenied('energy redistribution requires grants in the same elastic batch')
        donor = grants[source]
        if donor['status'] != 'open':
            return donor, []  # never replay a completed transfer
        if donor['capacity'] > limits[source][1] or any(grants[k]['capacity'] > limits[k][1] for k in recipients):
            raise AdmissionDenied('energy maximum integrity mismatch')
        charged = sum(_units(r[0]) for r in db.execute('SELECT charged FROM claims_v1'))
        moved = []
        if not (donor['pending_attempts'] or donor['unknown_attempts'] or donor['overdrawn']) and charged + held <= cap:
            for k in recipients:
                if grants[k]['status'] != 'open' or db.execute(
                    'SELECT 1 FROM energy_grant_claims_v1 WHERE grant_key=? LIMIT 1', (k,)
                ).fetchone():
                    raise AdmissionDenied('energy recipient must be open and unused')
            available = donor['remaining']
            for k in recipients:
                old = grants[k]['capacity']
                amount = min(available, limits[k][1] - old)
                if amount:
                    db.execute('UPDATE energy_grants_v1 SET cap=? WHERE key=?', (old + amount, k))
                    db.execute('INSERT INTO energy_transfers_v1 VALUES (?,?,?,?,?)',
                               (source, k, amount, old, old + amount))
                    moved.append((k, amount))
                    available -= amount
        db.execute('UPDATE energy_grants_v1 SET status=? WHERE key=?',
                   ('frozen' if donor['pending_attempts'] else 'closed', source))
        release_finished_contingencies(db)
        updated, _ = balances(db)
        return updated[source], moved
