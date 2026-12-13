"""Durable, conservative resource admission for independent workers.

Reservations survive crashes. A report is not a provider receipt: unverified
usage never releases a reservation, and reported overruns increase the charge.
Only a trusted caller with authoritative usage may reclaim unused capacity.
This is an allocation bound, not a guarantee of upstream provider billing.
"""
from __future__ import annotations

import sqlite3
from collections.abc import Mapping
from pathlib import Path


class AdmissionDenied(RuntimeError):
    pass


def _units(value: int, *, positive: bool = False) -> int:
    if type(value) is not int or not int(positive) <= value <= 2**63 - 1:
        raise ValueError("invalid resource units")
    return value


class ResourceEnvelope:
    def __init__(self, path: str | Path, cap: int):
        self.cap = _units(cap, positive=True)
        self.db = sqlite3.connect(path, timeout=10)
        try:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS envelope_v1 (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS claims_v1 (
                    key TEXT PRIMARY KEY, reserved INTEGER NOT NULL, charged INTEGER NOT NULL,
                    actual INTEGER, status TEXT NOT NULL CHECK(status IN ('pending','unknown','reported','verified')));
            """)
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                self.db.execute("INSERT OR IGNORE INTO envelope_v1 VALUES (1,?)", (self.cap,))
                if self.db.execute("SELECT cap FROM envelope_v1 WHERE id=1").fetchone()[0] != self.cap:
                    raise ValueError("resource envelope cap is immutable")
        except BaseException:
            self.db.close()
            raise

    def reserve_batch(self, claims: Mapping[str, int]) -> None:
        batch = list(claims.items())
        if not batch or any(not isinstance(key, str) or not key.strip() for key, _ in batch):
            raise ValueError("nonempty claim keys required")
        total = sum(_units(value, positive=True) for _, value in batch)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            charged = sum(row[0] for row in self.db.execute("SELECT charged FROM claims_v1"))
            if charged + total > self.cap:
                raise AdmissionDenied(f"resource envelope exhausted: {charged} + {total} > {self.cap}")
            self.db.executemany("INSERT INTO claims_v1 VALUES (?,?,?,NULL,'pending')",
                                [(key, amount, amount) for key, amount in batch])

    def settle(self, key: str, actual: int | None, *, authoritative: bool = False) -> None:
        if actual is not None:
            _units(actual)
        if authoritative and actual is None:
            raise ValueError("authoritative settlement requires actual usage")
        status = "verified" if authoritative else "unknown" if actual is None else "reported"
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT reserved,actual,status FROM claims_v1 WHERE key=?", (key,)).fetchone()
            if row is None:
                raise KeyError(key)
            reserved, previous, prior_status = row
            if prior_status != "pending":
                if (previous, prior_status) == (actual, status):
                    return
                raise AdmissionDenied("claim already settled with different evidence")
            charged = actual if authoritative else max(reserved, actual or 0)
            self.db.execute("UPDATE claims_v1 SET actual=?,status=?,charged=? WHERE key=?",
                            (actual, status, charged, key))

    def snapshot(self) -> dict:
        rows = [dict(zip(('key','reserved','charged','actual','status'), row)) for row in
                self.db.execute("SELECT key,reserved,charged,actual,status FROM claims_v1 ORDER BY key")]
        charged = sum(row['charged'] for row in rows)
        return {'cap': self.cap, 'charged': charged, 'remaining': max(0, self.cap-charged),
                'overdrawn': max(0, charged-self.cap), 'claims': rows}

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
