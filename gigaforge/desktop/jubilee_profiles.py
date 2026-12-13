"""Bounded local I/O for the reference's portable visual-profile format."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

MAX_PROFILE_BYTES = 65536


def _profile(text: str) -> dict[str, Any]:
    if len(text.encode("utf-8")) > MAX_PROFILE_BYTES:
        raise ValueError("Visual profile exceeds 64 KiB")
    try:
        data = json.loads(text, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))
    except (RecursionError, ValueError) as exc:
        raise ValueError("Invalid visual profile JSON") from exc
    if (not isinstance(data, dict) or data.get("schema") != "gigaforge.visual-preset"
            or type(data.get("version")) is not int or data["version"] != 1
            or not isinstance(data.get("name"), str) or not data["name"].strip()
            or not isinstance(data.get("values"), dict)):
        raise ValueError("Unsupported visual profile schema")
    return {"schema": "gigaforge.visual-preset", "version": 1,
            "name": data["name"].strip()[:80], "values": data["values"]}


def _json_path(path: Path) -> Path:
    if path.suffix.lower() != ".json" or path.is_symlink():
        raise ValueError("Choose a local .json file (not a symbolic link)")
    return path


def read_profile(path: Path) -> str:
    path = _json_path(path)
    if not path.is_file():
        raise ValueError("Visual profile is not a regular file")
    with path.open("rb") as handle:
        raw = handle.read(MAX_PROFILE_BYTES + 1)
    if len(raw) > MAX_PROFILE_BYTES:
        raise ValueError("Visual profile exceeds 64 KiB")
    return json.dumps(_profile(raw.decode("utf-8-sig")), ensure_ascii=False, allow_nan=False)


def write_profile(path: Path, text: str) -> None:
    path = _json_path(path)
    payload = (json.dumps(_profile(text), ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")
    if len(payload) > MAX_PROFILE_BYTES:
        raise ValueError("Visual profile exceeds 64 KiB")
    # The native Save dialog confirms overwrites. Replace atomically to avoid
    # leaving a half-written profile if disk space or permissions fail.
    fd, temporary = tempfile.mkstemp(prefix=".jubilee-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
