"""Shared local store transactions for the desktop workspace.

Schema validation stays with each owner. Atomic replacement allows readers to
see either complete revision; an advisory OS lock serializes cooperating writers
across app processes. This is not a distributed/network-filesystem lock.
"""
from __future__ import annotations

from contextlib import contextmanager
import errno
import os
from pathlib import Path
import stat
import tempfile
import time


@contextmanager
def store_transaction(path: Path, *, timeout: float = .6):
    """Lock a stable sidecar, never the replaced JSON inode. Fail rather than wait forever."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = path.with_suffix(path.suffix + '.lock')
    if lock.is_symlink():
        raise ValueError('Invalid workspace lock file')
    flags = os.O_RDWR | os.O_CREAT | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
    fd = os.open(lock, flags, 0o600)
    locked = False
    try:
        opened = os.fstat(fd)
        current = lock.lstat()
        if (not stat.S_ISREG(opened.st_mode) or not stat.S_ISREG(current.st_mode)
                or (opened.st_dev, opened.st_ino) != (current.st_dev, current.st_ino)):
            raise ValueError('Invalid workspace lock file')
        if os.name == 'nt':
            import msvcrt
            # Windows byte-range locks require a stable offset. All writers use
            # byte 0; locking beyond EOF is supported without a sentinel write.
            def acquire():
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            def release():
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            def release():
                fcntl.flock(fd, fcntl.LOCK_UN)
        deadline = time.monotonic() + timeout
        while True:
            try:
                acquire()
                locked = True
                break
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                if time.monotonic() >= deadline:
                    raise ValueError('Workspace store busy in another process; retry') from exc
                time.sleep(.025)
        yield
    finally:
        try:
            if locked:
                release()
        finally:
            os.close(fd)


def atomic_store_write(path: Path, raw: bytes, *, limit: int, label: str):
    """Write complete UTF-8 data and replace on the same filesystem.

    Call under store_transaction for read-modify-write. On a failed replace,
    previous content survives. Directory fsync is best effort on POSIX.
    """
    if len(raw) > limit:
        raise ValueError(f'{label} storage limit exceeded')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temporary = tempfile.mkstemp(prefix='.' + label.lower() + '-', suffix='.tmp', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
        if os.name != 'nt':
            try:
                directory = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            except OSError:
                pass  # Replacement already committed; do not report false failure.
    finally:
        Path(temporary).unlink(missing_ok=True)
