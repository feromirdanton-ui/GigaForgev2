"""Shared policy for protecting local credentials inside project workspaces."""
from __future__ import annotations

import os
import stat
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

SENSITIVE_WORKSPACE_DIRECTORIES = frozenset({
    ".aws", ".azure", ".credentials", ".env.d", ".gnupg", ".ssh",
    ".secrets", ".tokens", "credentials", "secrets", "tokens",
})
SENSITIVE_WORKSPACE_NAMES = frozenset({
    ".env", ".envrc", ".netrc", "_netrc", ".npmrc", ".pypirc", ".git-credentials",
    "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "credentials",
    "credentials.json", "credentials.yaml", "credentials.yml", "credentials.toml",
    "service-account.json", "service_account.json",
    "token.json", "auth.json", "api-key.json", "api_key.json", "apikey.json",
})
SENSITIVE_WORKSPACE_SUFFIXES = (
    ".pem", ".key", ".p8", ".p12", ".pfx", ".jks", ".keystore", ".secret",
)


def is_sensitive_workspace_path(relative_path: str) -> bool:
    """Return whether a project-relative path points at local secrets or keys.

    ``.env.example`` is an intentionally shareable template. All other dotenv
    variants, credential stores, private-key formats, and known secret folders
    are protected consistently by editors, agent context selection, and diff
    application.
    """
    parts = tuple(part.casefold() for part in PurePosixPath(
        str(relative_path or "").replace("\\", "/")
    ).parts if part not in {"", "."})
    if not parts:
        return False
    name = parts[-1]
    if any(part in SENSITIVE_WORKSPACE_DIRECTORIES for part in parts):
        return True
    if name in SENSITIVE_WORKSPACE_NAMES or name.startswith("credentials"):
        return True
    if name.startswith(".env.") and name != ".env.example":
        return True
    if name.endswith(".env") or name.endswith(SENSITIVE_WORKSPACE_SUFFIXES):
        return True
    if name.endswith(".json") and name.startswith(("service-account", "service_account")):
        return True
    return False


def file_identity(s):
    identity = (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns)
    if os.name == "nt":
        # Windows exposes creation time as st_ctime; it can differ for path and handle stats.
        return identity
    return identity + (s.st_ctime_ns,)


def workspace_regular_file(root: Path, relative: str) -> Path:
    """One path policy for local attachments, previews, search and snapshots.

    This is local optimistic validation, not a sandbox against concurrent
    hostile directory replacement. Do not execute anything read from it.
    """
    root = Path(root).resolve(strict=True)
    if not isinstance(relative, str) or not relative or len(relative) > 1024:
        raise ValueError('Invalid workspace path')
    if ('\\' in relative or ':' in relative or
            any(ord(c) < 32 or ord(c) == 127 for c in relative) or
            any(p.casefold() in {'', '.', '..', '.git', '.gigaforge'} for p in relative.split('/')) or
            PurePosixPath(relative).is_absolute() or is_sensitive_workspace_path(relative) or
            is_sensitive_workspace_path(root.as_posix())):
        raise ValueError('Invalid or protected workspace path')
    path = root
    for part in relative.split('/'):
        path = path / part
        if path.is_symlink():
            raise ValueError('Workspace aliases are not supported')
    if path.resolve(strict=True) != path or not path.is_relative_to(root):
        raise ValueError('Workspace alias or outside project')
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError('Not a regular workspace file')
    return path


@contextmanager
def open_workspace_file(root: Path, relative: str):
    """Yield a verified read-only regular handle and its initial stat.

    Detect replacement/changes before and after the read; on POSIX avoid
    blocking on a leaf replaced by a FIFO. Parent races are not sandboxed.
    """
    path = workspace_regular_file(root, relative)
    before = path.lstat()
    flags = os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0)
    with os.fdopen(os.open(path, flags), 'rb') as handle:
        opened = os.fstat(handle.fileno())
        if not stat.S_ISREG(opened.st_mode) or file_identity(opened) != file_identity(before):
            raise ValueError('Workspace file changed; retry')
        yield handle, opened
        after = os.fstat(handle.fileno())
        current = workspace_regular_file(root, relative).lstat()
        if file_identity(opened) != file_identity(after) or file_identity(after) != file_identity(current):
            raise ValueError('Workspace file changed; retry')


def read_workspace_bytes(root: Path, relative: str, limit: int, *, prefix=False) -> tuple[bytes, tuple]:
    """Bound the read, returning a coherent snapshot and identity.

    Full reads reject oversize files. Prefix reads read at most limit bytes;
    identity[3] holds the full byte size, even for a truncated snapshot.
    """
    if type(limit) is not int or limit < 0:
        raise ValueError('Invalid read limit')
    with open_workspace_file(root, relative) as (handle, before):
        if not prefix and before.st_size > limit:
            raise ValueError('Workspace file exceeds byte limit')
        expected = min(before.st_size, limit) if prefix else before.st_size
        raw = handle.read(expected)
        if len(raw) != expected:
            raise ValueError('Workspace file changed during read')
    return raw, file_identity(before)


def sample_regular_text(root: Path, rel: str, limit: int, *, suffixes: set[str]) -> tuple[bytes, tuple]:
    if (not isinstance(rel, str) or len(rel) > 512 or
            PurePosixPath(rel).suffix.lower() not in suffixes):
        raise ValueError('unsupported artifact path')
    return read_workspace_bytes(root, rel, limit)
