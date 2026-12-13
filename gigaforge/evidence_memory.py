"""Evidence-addressed repair memory (Wave 8).

An exact-scope hint, never a proof or a source of executable check commands.
Only the portfolio verifier supplies outcomes. Revalidate remembered code in a
fresh clone under the *current* caller's checks before accepting it. The DB is
local, trusted, sensitive storage, not a sandbox or signed evidence ledger.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import stat
import time
from typing import Sequence

MAX_PATCH = 2 * 1024 * 1024
MAX_RECORDS = 256
MAX_PAYLOAD = 32 * 1024 * 1024
MAX_RECALL = 3
SCHEMA = 'gf-evidence-memory-v1'


def digest(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(',', ':')).encode()).hexdigest()


def _hex(value: str, lengths: tuple[int, ...] = (64,)) -> bool:
    return (isinstance(value, str) and len(value) in lengths
            and all(c in '0123456789abcdef' for c in value))


def scope_key(*, repository: str, base: str, task: str, context: str,
              allowed: Sequence[str], checks: Sequence[dict], timeout: int) -> str:
    """Strict equivalence; no fuzzy matching or automatic transfer to another base.

    Context is a caller-maintained identity of the external verification
    environment (dependencies, platform, fixtures). Reverification is still
    mandatory even with an equal identity.
    """
    if (not _hex(base, (40, 64)) or not isinstance(context, str)
            or not context.strip() or len(context) > 512
            or not isinstance(repository, str) or not repository
            or not isinstance(task, str) or not task.strip()
            or type(timeout) is not int or timeout <= 0):
        raise ValueError('invalid memory scope')
    return digest(dict(schema=SCHEMA, repository=repository, base=base, task=task,
                       context=context, allowed=sorted(set(allowed)), checks=list(checks), timeout=timeout))


@dataclass(frozen=True)
class Hint:
    tree: str
    patch_sha256: str
    receipt_sha256: str
    patch: bytes


class EvidenceMemory:
    def __init__(self, path: Path | str):
        path = Path(path).expanduser().absolute()
        if not path.parent.is_dir():
            raise ValueError('memory DB parent must exist')
        if os.name == 'posix':
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            except FileExistsError:
                pass
            else:
                os.close(fd)
            for name in (str(path), *(str(path) + suffix for suffix in ('-wal', '-shm', '-journal'))):
                try:
                    info = Path(name).lstat()
                except FileNotFoundError:
                    if name == str(path):
                        raise
                    continue
                if (not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077
                        or info.st_uid != os.getuid() or info.st_nlink != 1):
                    raise ValueError('memory DB and sidecars must be private owned regular files')
        elif path.is_symlink():
            raise ValueError('memory DB must not be a symlink')
        self.db = sqlite3.connect(path, timeout=5)
        try:
            self.db.execute('PRAGMA trusted_schema=OFF')
            self.db.execute('PRAGMA journal_mode=WAL')
            self.db.execute('PRAGMA synchronous=FULL')
            self.db.execute('''CREATE TABLE IF NOT EXISTS evidence_memory_v1 (
                scope TEXT NOT NULL, tree TEXT NOT NULL, positive TEXT, negative TEXT,
                patch_sha TEXT, patch BLOB, last_seen INTEGER NOT NULL,
                PRIMARY KEY(scope, tree))''')
        except BaseException:
            self.db.close()
            raise

    def remember(self, scope: str, tree: str, *, verified: bool, receipt: str,
                 patch: bytes | None = None) -> None:
        """Store positive or definite negative evidence, not unknown outcomes.

        Conflicting evidence permanently quarantines the tree until explicit
        deletion/eviction. Duplicate receipts do not count as extra evidence.
        Negative entries never contain code and do not suppress fresh testing.
        """
        if not _hex(scope) or not _hex(tree, (40, 64)) or not _hex(receipt) or type(verified) is not bool:
            raise ValueError('invalid evidence identity')
        if verified:
            if not isinstance(patch, bytes) or not 1 <= len(patch) <= MAX_PATCH:
                raise ValueError('verified evidence requires bounded patch bytes')
        elif patch is not None:
            raise ValueError('negative evidence is metadata only')
        patch_sha = sha256(patch).hexdigest() if patch is not None else None
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            self.db.execute('''INSERT INTO evidence_memory_v1 VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(scope,tree) DO UPDATE SET
                  positive=COALESCE(excluded.positive,positive),
                  negative=COALESCE(excluded.negative,negative),
                  patch_sha=CASE WHEN COALESCE(excluded.negative,negative) IS NULL
                      THEN COALESCE(excluded.patch_sha,patch_sha) ELSE NULL END,
                  patch=CASE WHEN COALESCE(excluded.negative,negative) IS NULL
                      THEN COALESCE(excluded.patch,patch) ELSE NULL END,
                  last_seen=excluded.last_seen''',
                (scope, tree, receipt if verified else None, None if verified else receipt,
                 patch_sha, patch, time.time_ns()))
            # Keep conflict markers if possible; enforce both logical bounds
            # atomically. SQLite allocated pages need not shrink on eviction.
            rows = self.db.execute('''SELECT scope,tree,COALESCE(length(patch),0)
                FROM evidence_memory_v1 ORDER BY (positive IS NOT NULL AND negative IS NOT NULL) DESC,
                last_seen DESC,scope,tree''').fetchall()
            used = 0
            for i, (s, t, size) in enumerate(rows):
                if i >= MAX_RECORDS or used + size > MAX_PAYLOAD:
                    self.db.execute('DELETE FROM evidence_memory_v1 WHERE scope=? AND tree=?', (s, t))
                else:
                    used += size

    def recall(self, scope: str) -> list[Hint]:
        if not _hex(scope):
            raise ValueError('invalid scope key')
        rows = self.db.execute('''SELECT tree,patch_sha,positive,patch FROM evidence_memory_v1
            WHERE scope=? AND positive IS NOT NULL AND negative IS NULL
              AND length(patch) BETWEEN 1 AND ?
            ORDER BY length(patch),tree LIMIT ?''', (scope, MAX_PATCH, MAX_RECALL)).fetchall()
        hints = []
        for tree, checksum, receipt, patch in rows:
            if (not _hex(tree, (40, 64)) or not _hex(checksum) or not _hex(receipt)
                    or not isinstance(patch, bytes) or sha256(patch).hexdigest() != checksum):
                raise ValueError('remembered patch integrity failure')
            hints.append(Hint(tree, checksum, receipt, patch))
        return hints

    def summary(self, scope: str | None = None) -> dict:
        if scope is not None and not _hex(scope):
            raise ValueError('invalid scope key')
        query = '''SELECT COUNT(*), COALESCE(SUM(positive IS NOT NULL AND negative IS NULL),0),
            COALESCE(SUM(negative IS NOT NULL AND positive IS NULL),0),
            COALESCE(SUM(positive IS NOT NULL AND negative IS NOT NULL),0),
            COALESCE(SUM(length(patch)),0) FROM evidence_memory_v1'''
        values = self.db.execute(query + (' WHERE scope=?' if scope is not None else ''),
                                 (scope,) if scope is not None else ()).fetchone()
        return dict(zip(('records', 'positive', 'negative', 'conflicted', 'patch_bytes'), values))

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path, help='local trusted memory database')
    args = parser.parse_args(argv)
    if not args.database.is_file():
        parser.error('database does not exist')
    with EvidenceMemory(args.database) as memory:
        print(json.dumps(memory.summary(), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
