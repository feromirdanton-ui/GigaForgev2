"""Conservative native Goal recovery at a committed author -> verify boundary.

The caller attests the external runtime identity and quiescence. Local tree
hashes are not an OS snapshot, sandbox, signature or provider usage receipt.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from pathlib import Path

from gigaforge.native_runtime import (CheckpointJournal, END, NativeExecutionError, StateReducer,
                                     digest, workflow_identity)

WORKFLOW = "goal-v2-continuity"
MAX_BYTES = 128 * 1024 * 1024
MAX_ENTRIES = 20_000
STATE_LIMIT = 8 * 1024 * 1024


_AUTO_POLICY = object()


def environment_id(*, proposal_identity=_AUTO_POLICY) -> str:
    value = os.getenv("GIGAFORGE_CONTINUITY_ID", "").strip()
    if value and not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("GIGAFORGE_CONTINUITY_ID must be a SHA-256 identity (64 lowercase hex characters)")
    from gigaforge.intelligence import VERSION as intelligence_version, intelligence_mode
    mode = intelligence_mode(os.getenv("GIGAFORGE_INTELLIGENCE"))
    if value and mode != "off":
        value = digest({"runtime": value, "intelligence": mode, "version": intelligence_version})
    from gigaforge.navigation import VERSION as navigation_version, navigation_mode
    navigation = navigation_mode(os.getenv("GIGAFORGE_NAVIGATION"))
    if value and navigation != "off":
        value = digest({"runtime": value, "navigation": navigation, "version": navigation_version})
    from gigaforge.compass import VERSION as compass_version, compass_mode
    compass = compass_mode(os.getenv("GIGAFORGE_COMPASS"))
    if value and compass != "off":
        value = digest({"runtime": value, "compass": compass, "version": compass_version})
    from gigaforge.hypothesis import VERSION as hypothesis_version, hypothesis_mode
    hypothesis = hypothesis_mode(os.getenv("GIGAFORGE_HYPOTHESIS"))
    if value and hypothesis != "off":
        value = digest({"runtime": value, "hypothesis": hypothesis, "version": hypothesis_version})
    if value:
        from gigaforge.energetics import EnergyBudget
        energy = EnergyBudget.from_env()
        if energy is not None:
            energy.summary()  # refuse missing or replaced ledger before recovery
            value = digest({"runtime": value, "energy": energy.identity})
    if proposal_identity is _AUTO_POLICY:
        proposal_identity = None
        if os.getenv("GIGAFORGE_GOAL_PROPOSAL", "").strip():
            from gigaforge.core.goal_proposal import load_policy
            proposal = load_policy()
            proposal_identity = proposal.identity if proposal is not None else None
    if proposal_identity is not None:
        if not value:
            raise ValueError("proposal mode requires GIGAFORGE_CONTINUITY_ID")
        value = digest({"runtime": value, "proposal": proposal_identity})
    return value


def _regular_digest(path: Path, limit: int) -> tuple[str, int, int]:
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
        raise ValueError("unsupported file or snapshot byte limit")
    def key(s):
        identity = (s.st_dev, s.st_ino, s.st_mode, s.st_size, s.st_mtime_ns)
        # Windows path-stat and fd-stat expose different ctime semantics.
        return identity if os.name == "nt" else (*identity, s.st_ctime_ns)
    h = hashlib.sha256()
    count = 0
    with path.open("rb") as f:
        if key(os.fstat(f.fileno())) != key(before):
            raise ValueError("file changed while opening snapshot")
        while chunk := f.read(65536):
            count += len(chunk)
            if count > limit:
                raise ValueError("snapshot byte limit")
            h.update(chunk)
    after = path.lstat()
    # atime is not part of the identity; reading may update it.
    if key(before) != key(after) or count != before.st_size:
        raise ValueError("file changed while hashing snapshot")
    return h.hexdigest(), count, stat.S_IMODE(before.st_mode)


def tree_identity(root: Path) -> str:
    root = Path(root)
    if not root.is_dir() or root.is_symlink() or root.resolve() != root.absolute():
        raise ValueError("snapshot root must be a real canonical directory")
    entries = []
    remaining = MAX_BYTES
    stack = [root]
    while stack:
        current = stack.pop()
        with os.scandir(current) as listing:
            for entry in listing:
                # Only root metadata is excluded. External dependencies and Git
                # state belong to the separately attested environment identity.
                if current == root and entry.name in {".git", ".gigaforge"}:
                    continue
                if len(entries) >= MAX_ENTRIES:
                    raise ValueError("snapshot entry limit")
                path = Path(entry.path)
                relative = path.relative_to(root).as_posix()
                info = entry.stat(follow_symlinks=False)
                if stat.S_ISDIR(info.st_mode):
                    entries.append((relative, "dir", stat.S_IMODE(info.st_mode)))
                    stack.append(path)
                elif stat.S_ISREG(info.st_mode):
                    checksum, size, mode = _regular_digest(path, remaining)
                    remaining -= size
                    entries.append((relative, "file", mode, checksum))
                else:
                    raise ValueError("snapshot contains symlink or special file")
    return digest(sorted(entries))


def workspace_identity(workspace) -> str:
    if workspace is None:
        raise ValueError("continuity needs an isolated GoalWorkspace")
    root = Path(workspace.root)
    destination = Path(workspace.destination)
    manifest = Path(workspace.manifest_path)
    if manifest.resolve() != manifest.absolute():
        raise ValueError("workspace manifest path is not canonical")
    manifest_hash, _, _ = _regular_digest(manifest, MAX_BYTES)
    return digest({"workspace": str(root), "destination": str(destination),
                   "manifest": manifest_hash, "staged": tree_identity(root),
                   "destination_tree": tree_identity(destination)})


def inspect_cursor(path: Path, goal_id: str):
    """Validate the journal's initial payload and full committed cursor chain."""
    from gigaforge.core.langgraph_goal import GOAL_NODES, GoalState
    if not path.is_file() or path.resolve() != path.absolute():
        raise NativeExecutionError("continuity reconciliation: missing private journal")
    with CheckpointJournal(path, max_state_bytes=STATE_LIMIT, retain_initial=True, read_only=True) as journal:
        initial = journal.read_initial(goal_id)
        if (initial.get("goal_id") != goal_id or not isinstance(initial.get("continuity_id"), str)
                or not re.fullmatch(r"[0-9a-f]{64}", initial["continuity_id"])
                or type(initial.get("max_cycles")) is not int or not 1 <= initial["max_cycles"] <= 20
                or set(initial) - StateReducer(GoalState).fields):
            raise NativeExecutionError("continuity reconciliation: episode was not opted in")
        state, node, seq = journal.prepare(
            goal_id, workflow_identity(WORKFLOW, GOAL_NODES, GoalState), initial,
            "author", 2 * initial["max_cycles"] + 2, resume=True,
        )
    if (set(state) - StateReducer(GoalState).fields or node not in (*GOAL_NODES, END)
            or any(state.get(field) != initial.get(field) for field in
                   ("goal_id", "goal", "continuity_id", "budget_tokens", "max_cycles",
                    "require_approval", "conversation_context", "workspace_root", "started_at",
                    "max_fix_iterations", "use_subagents", "files", "symbols"))):
        raise NativeExecutionError("continuity reconciliation: immutable state mismatch")
    return initial, state, node, seq


def inspect_resume(store, goal_id: str, *, identity: str, goal: str = "",
                   conversation_context: str = "", additional_context: str = "",
                   checkpoint_path: str | Path | None = None):
    """Bind recovery to the original project and inputs, including terminal repair.

    The workspace copy may already have been deleted after publication. Compare
    the recorded absolute name, never recreate the copy or follow a path supplied
    by the checkpoint. A bare goal ID is not a cross-project session identity.
    Legacy cursors without that binding must be reconciled manually. As with the
    workspace, the host must quiesce other writers: inspection and atomic JSON
    replacement are not a cross-process compare-and-swap.
    """
    from gigaforge.core.goal_workspace import GoalWorkspace

    projection = store._path(goal_id)
    path = store.root / f"{goal_id}.native.sqlite3"
    if checkpoint_path is not None and Path(checkpoint_path).resolve() != path.resolve():
        raise ValueError("native Goal uses its canonical journal in GoalStore")
    original, state, node, seq = inspect_cursor(path, goal_id)
    if original.get("workspace_root") != str(GoalWorkspace(store.repo_root, goal_id).root):
        raise NativeExecutionError("continuity reconciliation: original project or workspace mismatch")
    if not identity or identity != original["continuity_id"]:
        raise NativeExecutionError("continuity reconciliation: external environment identity changed")
    if (goal and goal.strip() != original["goal"]) or additional_context or conversation_context:
        raise ValueError("continuity reconciliation: cannot change objective or conversation context on resume")

    # A missing or unreadable JSON projection can be rebuilt from a validated
    # cursor. A valid record identifying *another* run must not be overwritten.
    previous = None
    if projection.exists():
        if not projection.is_file():
            raise NativeExecutionError("continuity reconciliation: invalid projection path")
        try:
            previous = store.load(goal_id)
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
        except ValueError as exc:
            raise NativeExecutionError("continuity reconciliation: projection identity mismatch") from exc
    if previous is not None:
        fields = ("goal", "workspace_root", "conversation_context", "budget_tokens")
        if (previous.get("engine") != "native"
                or any(previous.get(k) != original.get(k) for k in fields)
                or (node != END and previous.get("status") != "running")):
            raise NativeExecutionError("continuity reconciliation: conflicting projection")
    return original, state, node, seq, previous


def admit(initial, state, node, seq, *, identity, workspace, require_approval):
    if node == END:
        return True  # historical terminal result; no external action
    if (node != "verify" or seq < 1 or state.get("status") != "running"
            or state.get("accepted") is not True or not state.get("continuity_snapshot")):
        raise NativeExecutionError("continuity reconciliation: only committed successful author -> verify is resumable")
    if state.get("continuity_usage_reported") is not True:
        raise NativeExecutionError("continuity reconciliation: missing or degraded usage report")
    if not identity or identity != initial.get("continuity_id"):
        raise NativeExecutionError("continuity reconciliation: external environment identity changed")
    if bool(initial.get("require_approval")) != bool(require_approval):
        raise NativeExecutionError("continuity reconciliation: approval policy changed")
    try:
        current = workspace_identity(workspace)
    except (OSError, ValueError) as exc:
        raise NativeExecutionError("continuity reconciliation: workspace unavailable or unsupported") from exc
    if current != state["continuity_snapshot"]:
        raise NativeExecutionError("continuity reconciliation: workspace or destination changed")
    return True
