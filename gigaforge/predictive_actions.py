"""ForgePredict v1: bounded, optimistic contracts for local text mutations.

This is not filesystem CAS, sandboxing, or proof of program correctness. The
caller must enforce existing tool permissions first. No automatic retry/rollback.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from gigaforge.workspace_paths import file_identity

MAX_BYTES = 2 * 1024 * 1024
ABSENT = 'absent'


def predict_mode(value: str | None = None) -> str:
    mode = (value if value is not None else os.environ.get('GIGAFORGE_PREDICT', 'off')).strip().lower()
    if mode not in {'off', 'shadow', 'active'}:
        raise ValueError('GIGAFORGE_PREDICT must be off, shadow or active')
    return mode


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Snapshot:
    identity: str | None
    data: bytes | None = None


def snapshot(path: Path) -> Snapshot:
    """Bounded regular-file read; detect common changes during the read.

    None means unknown, not absent. No following of a final symlink on POSIX
    where O_NOFOLLOW is supported. Ancestor races remain out of scope.
    """
    fd = None
    try:
        initial = path.lstat()
        if not stat.S_ISREG(initial.st_mode) or initial.st_size > MAX_BYTES:
            return Snapshot(None)
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_BINARY', 0))
        start = os.fstat(fd)
        if not stat.S_ISREG(start.st_mode) or start.st_size > MAX_BYTES:
            return Snapshot(None)
        with os.fdopen(fd, 'rb') as stream:
            fd = None
            data = stream.read(MAX_BYTES + 1)
            end = os.fstat(stream.fileno())
        final = path.lstat()
        if (len(data) > MAX_BYTES or len(data) != start.st_size or
                not file_identity(initial) == file_identity(start) == file_identity(end) == file_identity(final)):
            return Snapshot(None)
        return Snapshot(digest(data), data)
    except FileNotFoundError:
        # If it vanished after lstat, the observation is uncertain.
        return Snapshot(ABSENT if 'initial' not in locals() else None)
    except (OSError, ValueError, OverflowError):
        return Snapshot(None)
    finally:
        if fd is not None:
            os.close(fd)


def text_view(data: bytes) -> str:
    return data.decode('utf-8').replace('\r\n', '\n').replace('\r', '\n')


def visible_read_identity(path: Path, text: str) -> str | None:
    observed = snapshot(path)
    try:
        if observed.data is not None and text_view(observed.data) == text:
            return observed.identity
    except UnicodeError:
        pass
    return None


def mutation_contract(*, path: Path, content: str, mode: str, action: str,
                      explicit: object = None, explicit_present: bool = False,
                      prior_read: str | None = None, prior_text: str | None = None,
                      existed: bool = True,
                      edit_source: str | None = None,
                      edit_source_identity: str | None = None,
                      writer: Callable[[], None]) -> tuple[str | None, dict | None]:
    """Run the existing writer once, with optional pre/post byte checks.

    Explicit expected_sha256 is enforced even with telemetry off. Shadow
    reports implicit precondition failures but preserves legacy writes.
    """
    if mode == 'off' and not explicit_present:
        writer()
        return None, None
    enforce = mode == 'active' or explicit_present
    if explicit_present and (not isinstance(explicit, str) or
                             (explicit != ABSENT and not re.fullmatch(r'[0-9a-f]{64}', explicit))):
        return 'ERROR: ForgePredict expected_sha256 must be a lowercase SHA-256 or absent', {
            'action': action, 'status': 'blocked', 'precondition': 'invalid_expected_identity'}
    before = snapshot(path)
    # Match the existing text writer's platform newline conversion.
    try:
        payload = content.replace('\n', os.linesep).encode('utf-8')
        expected = digest(payload) if len(payload) <= MAX_BYTES else None
    except UnicodeError:
        expected = None
    reason = 'matched'
    if before.identity is None or expected is None:
        reason = 'unavailable'
    elif explicit_present and before.identity != explicit:
        reason = 'explicit_identity_mismatch'
    elif action == 'write_file' and existed:
        if mode == 'off':
            # Explicit guard in off mode still needs current full-read text.
            # The separately checked explicit identity binds the raw bytes.
            try:
                if before.data is None or digest(text_view(before.data).encode('utf-8')) != prior_text:
                    reason = 'stale_or_unverified_read'
            except UnicodeError:
                reason = 'unavailable'
        elif before.identity == ABSENT or before.identity != prior_read:
            reason = 'stale_or_unverified_read'
    elif action == 'write_file' and not existed and before.identity != ABSENT:
        reason = 'creation_target_changed'
    elif action == 'edit_file':
        try:
            if (before.data is None or text_view(before.data) != edit_source or
                    (edit_source_identity is not None and before.identity != edit_source_identity)):
                reason = 'edit_source_changed'
        except UnicodeError:
            reason = 'unavailable'
    receipt = {'action': action, 'precondition': reason, 'before_sha256': before.identity,
               'expected_sha256': expected, 'actual_sha256': None}
    # An explicit contract does not waive the existing full-read requirement.
    if enforce and reason != 'matched':
        receipt['status'] = 'blocked'
        return f'ERROR: ForgePredict precondition {reason}; reread and reassess before changing the file', receipt
    try:
        writer()
    except (OSError, UnicodeError) as exc:
        receipt['status'] = 'write_outcome_unknown'
        return f'ERROR: {action} failed: {exc}; file may have changed, inspect before retrying', receipt
    after = snapshot(path)
    receipt['actual_sha256'] = after.identity
    status = ('unavailable' if expected is None or after.identity is None else
              'matched' if after.identity == expected else 'mismatch')
    receipt['status'] = status
    if enforce and status != 'matched':
        return f'ERROR: ForgePredict postcondition {status}; write may have occurred, inspect current file; do not blindly retry', receipt
    return None, receipt


def feedback(receipt: dict | None, mode: str) -> str:
    if receipt is None or mode != 'active':
        return ''
    return ('\n[GF_PREDICT: precondition=' + receipt['precondition'] +
            '; postcondition=' + receipt['status'] + '; byte comparison, not code correctness]')
