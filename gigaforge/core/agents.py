"""Sub-agents with context and filesystem isolation (M4–M5).

Two kinds of isolation, because they solve different problems:

**Context isolation.**  Each sub-agent gets its own :class:`TaskState`: a fresh
scratchpad, its own plan, its own history.  The parent's reasoning does not leak
in, so a sub-agent cannot inherit a wrong assumption and — more importantly —
cannot pollute the parent by writing into a shared buffer.  What crosses the
boundary is a *goal* on the way in and a *result* on the way out, nothing else.

**Filesystem isolation.**  Each sub-agent works in its own ``git worktree`` on its
own branch.  Two sub-agents editing the same repository concurrently would
otherwise interleave their writes and produce a diff neither of them authored.
A worktree gives each one a real checkout, so its diff means what it says.

Aggregation is *always* in spawn order, never completion order.  Completion order
is nondeterministic, and a run whose output depends on which thread happened to
finish first cannot be reproduced or tested.
"""
from __future__ import annotations

import concurrent.futures as futures
import hashlib
import itertools
import logging
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Sequence

from .config import CoreConfig, SubAgentConfig
from .contracts import (
    Clock,
    RunContext,
    SubAgentResult,
    SubAgentSpec,
    SystemClock,
)
from .errors import WorktreeError

SubAgentFn = Callable[[SubAgentSpec, RunContext], Any]
log = logging.getLogger(__name__)


# ── worktrees ────────────────────────────────────────────────────────────────
@dataclass
class Worktree:
    """A checked-out worktree on its own branch."""

    name: str
    path: str
    branch: str
    base: str = ""
    created: bool = False
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "path": self.path,
            "branch": self.branch,
            "base": self.base,
            "created": self.created,
            "error": self.error,
        }


class WorktreeManager:
    """Creates and removes ``git worktree`` checkouts for sub-agents.

    Falls back to a plain directory copy when the target is not a git repository
    or ``git`` is unavailable, so the sub-agent machinery keeps working in a
    packaged/tarball deployment.  The fallback is reported in
    :meth:`Worktree.to_dict` via ``branch == ""`` — the caller is never misled
    into thinking it has git-level isolation when it does not.
    """

    def __init__(
        self,
        repo_root: str = ".",
        *,
        config: Optional[SubAgentConfig] = None,
        git_bin: str = "git",
        timeout: float = 30.0,
    ) -> None:
        self.repo_root = str(Path(repo_root).resolve())
        self.config = config or SubAgentConfig()
        self.git_bin = git_bin
        self.timeout = timeout
        root = self.config.worktree_root or os.path.join(self.repo_root, ".gigaforge", "worktrees")
        self.root = str(Path(root).resolve())
        self._created: dict[str, Worktree] = {}
        self._lock = threading.RLock()
        #: Monotonic per-manager counter used to make branch names unique.
        self._branch_seq = itertools.count(1)

    # ── git plumbing ─────────────────────────────────────────────────────────
    def _run(self, *args: str, cwd: Optional[str] = None) -> str:
        try:
            proc = subprocess.run(
                [self.git_bin, *args],
                cwd=cwd or self.repo_root,
                capture_output=True, text=True, timeout=self.timeout,
            )
        except FileNotFoundError as exc:
            raise WorktreeError(
                f"git binary {self.git_bin!r} not found",
                detail={"hint": "set GF_CORE__subagents__use_worktrees=false"},
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise WorktreeError(
                f"git {' '.join(args)} timed out after {self.timeout}s"
            ) from exc
        if proc.returncode != 0:
            raise WorktreeError(
                f"git {' '.join(args)} failed ({proc.returncode})",
                detail={"stderr": (proc.stderr or "")[:800]},
            )
        return proc.stdout

    def is_repo(self) -> bool:
        try:
            out = self._run("rev-parse", "--is-inside-work-tree")
        except WorktreeError:
            return False
        return out.strip() == "true"

    def head(self) -> str:
        try:
            return self._run("rev-parse", "HEAD").strip()
        except WorktreeError:
            return ""

    def pin_clean_base(self) -> str:
        """For dependency plans, never silently substitute a later workspace."""
        root = Path(self._run("rev-parse", "--show-toplevel").strip()).resolve()
        if root != Path(self.repo_root):
            raise ValueError("dependent fan-out requires repository root")
        base = self._run("rev-parse", "--verify", "HEAD^{commit}").strip()
        if not base or self._run("status", "--porcelain=v1", "--untracked-files=all",
                                 "--ignore-submodules=none") or self.head() != base:
            raise ValueError("dependent fan-out requires a clean pinned Git checkout")
        return base

    def snapshot(self) -> str:
        """A commit object for the CURRENT working tree, without touching it.

        ``git stash create`` builds a commit from the index and the working tree
        and prints its SHA, leaving the index, the working tree and the stash
        list exactly as they were.  That is the primitive a worktree needs: a
        checkout of *what is on disk right now*.

        **Why this matters.**  ``create()`` based every worktree on ``HEAD``, and
        the pipeline never commits — it applies a diff to the working tree and
        moves on.  So a second cycle's sub-agents were handed the *original*
        files, re-derived the original bug, and their diffs were applied on top
        of the first cycle's accepted work.  Measured live: cycle 1 fixed both
        files and was accepted; cycles 2 and 3 each rewrote one file back to its
        broken state, and the run ended with the bug it started with.  The
        harness undid its own accepted work.

        Returns ``""`` when the tree is clean (nothing to snapshot) or when git
        cannot produce one; the caller then falls back to ``HEAD``, which is
        correct for a clean tree.
        """
        try:
            return self._run("stash", "create").strip()
        except WorktreeError:
            return ""

    def _sync_untracked(self, path: str) -> None:
        """Copy untracked files from the repo into a fresh worktree.

        ``git stash create`` covers tracked modifications only, so a file a
        previous cycle *created* would be missing from the worktree and the
        child would create it again from scratch.  Copying the untracked set is
        the deterministic completion of the snapshot.
        """
        try:
            listing = self._run("ls-files", "--others", "--exclude-standard")
        except WorktreeError:
            return
        for rel in listing.splitlines():
            rel = rel.strip()
            if not rel:
                continue
            source = Path(self.repo_root) / rel
            target = Path(path) / rel
            if not source.is_file():
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
            except OSError:
                # A file that cannot be copied is reported by the child's own
                # validation, not by a crash here.
                continue

    # ── lifecycle ────────────────────────────────────────────────────────────
    def create(self, name: str, *, base: str = "", branch: Optional[str] = None) -> Worktree:
        """Create a worktree named ``name``.

        Branch names are namespaced (``gigaforge/<name>``) so a run cannot
        clobber a branch the user cares about, and the path is always under
        ``worktree_root`` so cleanup is a bounded operation.
        """
        safe = _slug(name)
        # ``int(time.time())`` gave two children spawned in the same second the
        # same branch name, so ``git worktree add -b`` failed for the second one
        # with "branch already exists" — a flaky fan-out that passed or failed
        # depending on timing.  A per-call counter makes the name unique within
        # the process, and the pid keeps two processes apart.
        branch_name = branch or f"gigaforge/{safe}-{os.getpid()}-{next(self._branch_seq)}"
        path = os.path.join(self.root, safe)
        if not self.is_repo():
            if base:
                raise WorktreeError("cannot create a pinned worktree without its Git repository")
            return self._copy_fallback(name, path)

        with self._lock:
            Path(self.root).mkdir(parents=True, exist_ok=True)
            if os.path.lexists(path):
                raise WorktreeError(
                    f"worktree destination already exists: {path}",
                    detail={"hint": "choose a unique sub-agent name or remove its owned worktree"},
                )
            args = ["worktree", "add", "-b", branch_name, path]
            if base:
                args.append(base)
            else:
                # Base the worktree on the CURRENT tree, not on HEAD.  The
                # pipeline applies diffs to the working tree and never commits,
                # so HEAD is the state before the run started: a second cycle's
                # children were handed the original files, re-derived the
                # original bug, and their diffs were applied on top of the first
                # cycle's accepted work.  Measured live: cycle 1 fixed both
                # files and was accepted, cycles 2 and 3 rewrote one file each
                # back to its broken state, and the run ended with the bug it
                # started with.
                snapshot = self.snapshot()
                args.append(snapshot or self.head())
            self._run(*args)
            if not base:
                # ``stash create`` covers tracked modifications only; a file a
                # previous cycle created is untracked and would be missing.
                self._sync_untracked(path)
            worktree = Worktree(name=name, path=path, branch=branch_name,
                                base=base or self.head(), created=True)
            self._created[safe] = worktree
            return worktree

    def _copy_fallback(self, name: str, path: str) -> Worktree:
        safe = _slug(name)
        Path(self.root).mkdir(parents=True, exist_ok=True)
        if os.path.lexists(path):
            # A leftover from an interrupted run, not a live worktree: this
            # manager owns the whole ``worktree_root``, and ``create`` is the
            # only thing that puts anything there.  Raising here made the
            # fallback fail on the *second* run in a reused directory —
            # observed as a flaky ``shutil.copytree`` FileExistsError in the
            # integration suite, which is a test-order dependency, not a
            # property of the work.
            shutil.rmtree(path, ignore_errors=True)
        shutil.copytree(
            self.repo_root, path,
            ignore=shutil.ignore_patterns(
                ".git", "node_modules", ".venv", "__pycache__",
                ".gigaforge", ".pytest_cache",
                # A live SQLite database's journal is created and deleted by the
                # database itself while the copy walks the tree.  ``copytree``
                # stats it, then fails to open it, and the whole fan-out dies
                # with ``[Errno 2] No such file or directory:
                # 'core.sqlite3-journal'`` — measured as a flaky failure of
                # ``test_subagents_fan_out_on_the_default_engine`` that passed
                # five times in isolation and failed in the full suite.
                #
                # A journal is not data: it is a rollback log for a transaction
                # that is either committed (and in the .sqlite3 file) or not
                # (and irrelevant to a copy).  Copying it is never correct.
                "*.sqlite3-journal", "*.sqlite-journal", "*.db-journal",
                "*.sqlite3-wal", "*.sqlite3-shm",
            ),
        )
        worktree = Worktree(name=name, path=path, branch="", base="",
                            created=True, error="not a git repo: used a directory copy")
        with self._lock:
            self._created[safe] = worktree
        return worktree

    def remove(self, name: str) -> bool:
        """Remove a worktree, ignoring failures.

        Cleanup must never fail a run: a leaked directory is an annoyance, a
        raised exception at the end of successful work is a bug.
        """
        safe = _slug(name)
        with self._lock:
            worktree = self._created.pop(safe, None)
        if worktree is None:
            return False
        root = Path(self.root).resolve()
        path_obj = Path(worktree.path).resolve()
        try:
            relative = path_obj.relative_to(root)
        except ValueError:
            log.warning("refusing to remove worktree outside configured root: %s", path_obj)
            return False
        if not relative.parts:
            log.warning("refusing to remove worktree root itself: %s", path_obj)
            return False
        path = str(path_obj)
        removed = False
        if worktree and worktree.branch:
            try:
                self._run("worktree", "remove", "--force", path)
                removed = True
            except WorktreeError:
                pass
        if os.path.exists(path):
            shutil.rmtree(path, ignore_errors=True)
        if worktree and worktree.branch:
            try:
                self._run("branch", "-D", worktree.branch)
            except WorktreeError:
                pass
        return removed or not os.path.exists(path)

    def remove_all(self) -> int:
        with self._lock:
            names = list(self._created)
        return sum(1 for n in names if self.remove(n))

    def active(self) -> list[Worktree]:
        with self._lock:
            return list(self._created.values())

    def diff(self, name: str) -> str:
        """The sub-agent's changes as a unified diff against its base."""
        safe = _slug(name)
        with self._lock:
            worktree = self._created.get(safe)
        if worktree is None or not worktree.branch:
            return ""
        try:
            return self._run("diff", worktree.base or "HEAD", cwd=worktree.path)
        except WorktreeError:
            return ""


def _slug(name: str) -> str:
    original = str(name or "agent")
    keep = [c if (c.isalnum() or c in "-_") else "-" for c in original]
    out = "".join(keep).strip("-").lower()
    if not out:
        out = "agent"
    # Sanitizing punctuation can collapse distinct agent names into one folder
    # (for example, "review lead" and "review/lead"). Preserve readability and
    # append a stable suffix whenever normalization changed the identity.
    if original.strip().lower() != out:
        suffix = hashlib.sha256(original.encode("utf-8")).hexdigest()[:8]
        out = f"{out}-{suffix}"
    if out.casefold() in {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                          *(f"lpt{i}" for i in range(1, 10))}:
        out = f"agent-{out}"
    return out


# ── sub-agent runner ─────────────────────────────────────────────────────────
@dataclass
class SubAgentHandle:
    """Bookkeeping for one spawned sub-agent."""

    index: int
    spec: SubAgentSpec
    worktree: Optional[Worktree] = None
    result: Optional[SubAgentResult] = None
    collective: Any = None
    scheduled: bool = False
    evidence: tuple = ()
    evidence_requirements: tuple = ()
    energy_scope: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "name": self.spec.name,
            "goal": self.spec.goal,
            "phase": self.spec.phase,
            "worktree": self.worktree.to_dict() if self.worktree else None,
            "result": self.result.to_dict() if self.result else None,
        }


class SubAgentRunner:
    """Fan out sub-agents into isolated worktrees and aggregate in spawn order."""

    def __init__(
        self,
        run_fn: SubAgentFn,
        *,
        config: Optional[CoreConfig] = None,
        worktrees: Optional[WorktreeManager] = None,
        metrics: Any = None,
        trace: Any = None,
        clock: Optional[Clock] = None,
        max_workers: Optional[int] = None,
    ) -> None:
        self.run_fn = run_fn
        self.config = config or CoreConfig()
        self.settings: SubAgentConfig = self.config.subagents
        self.worktrees = worktrees if worktrees is not None else (
            WorktreeManager(self.config.repo_root, config=self.settings)
            if self.settings.use_worktrees else None
        )
        self.metrics = metrics
        self.trace = trace
        self.clock: Clock = clock or SystemClock()
        self.max_workers = max(1, int(max_workers or self.settings.max_parallel))

    # ── spawn ────────────────────────────────────────────────────────────────
    def spawn(
        self,
        specs: Sequence[SubAgentSpec],
        *,
        parent_ctx: Optional[RunContext] = None,
        cleanup: Optional[bool] = None,
        parallel: bool = True,
    ) -> list[SubAgentResult]:
        """Run every spec and return results **in spawn order**.

        ``results[i]`` always corresponds to ``specs[i]``, whatever order the
        workers actually finish in.
        """
        if not specs:
            return []
        from gigaforge.collective import Blackboard, MAX_ACTORS, collective_mode
        from gigaforge.conductor import compile_plan
        from gigaforge.economy import current_scope, energy_units, energy_max_units, energy_contingency_units, energy_live
        from gigaforge.energetics import EnergyBudget
        if current_scope.get() is not None:
            raise ValueError("nested fan-out inside delegated energy scope is unsupported")
        plan = compile_plan(specs, parent_ctx)
        if plan is not None and (self.worktrees is None or not self.settings.isolate_context
                or self.settings.inherit_state or not self.worktrees.is_repo()):
            raise ValueError("dependent fan-out requires isolated Git worktrees and contexts")
        base = self.worktrees.pin_clean_base() if plan is not None else ""
        mode = collective_mode(os.environ.get("GIGAFORGE_COLLECTIVE"))
        if plan is not None and any(plan.evidence) and mode != "active":
            raise ValueError("required evidence needs GIGAFORGE_COLLECTIVE=active")
        board = None
        if parent_ctx is not None:
            parent_ctx.collective = None  # never carry a previous batch into this fan-out
        if (mode != "off" and self.worktrees is not None and len(specs) <= MAX_ACTORS
                and self.settings.isolate_context and not self.settings.inherit_state):
            board = Blackboard(mode, (p for spec in specs for p in spec.focus_paths), len(specs),
                               budgets=[spec.budget_tokens for spec in specs],
                               predecessors=plan.ancestors if plan and plan.edges else None)
        started = self.clock.now()
        cleanup = self.settings.keep_worktrees is False if cleanup is None else cleanup
        handles = [SubAgentHandle(index=i, spec=spec, scheduled=plan is not None,
                                  evidence_requirements=plan.evidence[i] if plan else ())
                   for i, spec in enumerate(specs)]
        quotas = [energy_units(s) for s in specs]
        scopes = []
        budget = None
        if any(quotas):
            from gigaforge.backend_profile import backend_plan
            if backend_plan()["react"] != "native":
                raise ValueError("energy delegation requires native ReAct")
            budget = EnergyBudget.from_env()
            if budget is None:
                raise ValueError("energy delegation requires a configured ForgeEnergetics ledger")
            maxima = [energy_max_units(s) or q for s, q in zip(specs, quotas)]
            contingency = sum(energy_contingency_units(s) for s in specs)
            if contingency:
                scopes = budget.delegate(quotas, maxima=maxima, contingency=contingency,
                                         live=[energy_live(s) for s in specs])
            else:
                scopes = budget.delegate(quotas, maxima=maxima)
            for handle, scope in zip(handles, scopes):
                handle.energy_scope = scope
        try:
            self._emit("subagents.spawn", count=len(handles), parallel=parallel,
                       worktrees=self.worktrees is not None)
            if plan is not None:
                self._run_dependent(handles, parent_ctx, plan, board, base=base, parallel=parallel)
                self._emit("subagents.conductor", count=len(handles), edges=plan.edges, base=base,
                           allocated_tokens=plan.allocated_tokens, parent_remaining=plan.parent_remaining,
                           skipped=sum(h.result is not None and
                                       h.result.metrics.get("conductor_status") == "not_started" for h in handles))
            else:
                for handle in handles:
                    self._prepare_handle(handle, board)
                if parallel and len(handles) > 1:
                    self._run_parallel(handles, parent_ctx)
                else:
                    for handle in handles:
                        handle.result = self._run_one(handle, parent_ctx)

            results: list[SubAgentResult] = []
            for handle in handles:
                if handle.result is None:
                    handle.result = SubAgentResult(
                        name=handle.spec.name, spawn_index=handle.index, ok=False,
                        error="sub-agent produced no result",
                    )
                results.append(handle.result)

            if board is not None:
                for handle in handles:
                    board.finish(handle.index, handle.result.ok if handle.result else False, usage=handle.result)
                if parent_ctx is not None:
                    parent_ctx.collective = board.endpoint(None)
                self._emit("subagents.collective", mode=mode, count=len(handles),
                           **{k:v for k,v in board.snapshot(None, self.config.repo_root).items() if k != "hints"})
        finally:
            try:
                if scopes:
                    budget.seal(scopes)
            finally:
                if cleanup and self.worktrees is not None:
                    for handle in handles:
                        # Never remove a pre-existing worktree after a failed create.
                        if handle.worktree is not None and handle.worktree.created:
                            self.worktrees.remove(handle.spec.name)

        self._emit("subagents.finish", count=len(results),
                   ok=sum(1 for r in results if r.ok),
                   duration_ms=round((self.clock.now() - started) * 1000.0, 3))
        return results

    def _prepare_handle(self, handle: SubAgentHandle, board: Any, *, base: str = "") -> None:
        if self.worktrees is not None:
            try:
                handle.worktree = (self.worktrees.create(handle.spec.name, base=base) if base else
                                   self.worktrees.create(handle.spec.name))
            except WorktreeError as exc:
                handle.worktree = Worktree(name=handle.spec.name, path="", branch="", created=False,
                                           error=str(exc))
        wt = handle.worktree
        if board is not None and wt is not None and wt.created and wt.branch:
            handle.collective = board.endpoint(handle.index)

    @staticmethod
    def _not_started(handle: SubAgentHandle, reason: str) -> SubAgentResult:
        # Zero is known only because the child callback was never invoked.
        return SubAgentResult(name=handle.spec.name, spawn_index=handle.index, ok=False,
                              error=reason, usage_reported=True,
                              metrics={"conductor_status": "not_started"})

    @staticmethod
    def _stopped(parent_ctx: Optional[RunContext]) -> bool:
        return parent_ctx is not None and (parent_ctx.cancellation.cancelled or parent_ctx.expired())

    def _run_dependent(self, handles: list[SubAgentHandle], parent_ctx: Optional[RunContext],
                       plan: Any, board: Any, *, base: str, parallel: bool) -> None:
        """Work-conserving ready queue: no global topological wave barrier.

        Only this coordinator writes scheduling state. Each child owns its
        worktree; a success signal cannot merge its patch or grant write access.
        """
        pending = set(range(len(handles)))
        running: dict[Any, int] = {}
        limit = min(len(handles), self.max_workers) if parallel else 1
        admission_closed = False
        from gigaforge.economy import energy_max_units
        # Number of remaining dependency edges on the longest path. This is
        # a structural priority, not an estimate of actual task duration.
        depth = [0] * len(handles)
        for _ in handles:
            for j, prereqs in enumerate(plan.prerequisites):
                for i in prereqs:
                    depth[i] = max(depth[i], depth[j] + 1)

        def complete(i: int, result: SubAgentResult) -> None:
            nonlocal admission_closed
            from .pipeline_helpers import _child_usage_payload
            report = _child_usage_payload(result)
            scope = handles[i].energy_scope
            if scope is not None:
                # Seal before any descendant is admitted. A timed-out inner
                # worker may still be alive, but cannot reserve after sealing.
                recipients = [j for j in pending if i in plan.prerequisites[j]
                              and energy_max_units(handles[j].spec) > handles[j].spec.energy_units
                              and all(handles[k].result is None or handles[k].result.ok is True
                                      for k in plan.prerequisites[j])]
                recipients.sort(key=lambda j: (-depth[j], j))
                if (recipients and result.ok is True and report["usage_reported"]
                        and report["tokens"] <= handles[i].spec.budget_tokens
                        and not admission_closed and not self._stopped(parent_ctx)):
                    quota, moved = scope.budget.seal_and_redistribute(
                        scope, [handles[j].energy_scope for j in recipients])
                    names = {handles[j].energy_scope.key: handles[j].spec.name for j in recipients}
                    result.metrics["energy_redistributed"] = [
                        {"recipient": names[key], "units": units} for key, units in moved]
                else:
                    quota = scope.budget.seal([scope])[0]
                result.metrics["energy_quota"] = quota
                if quota["pending_attempts"] or quota["unknown_attempts"] or quota["overdrawn"]:
                    result.ok = False
                    result.error = result.error or "delegated energy usage uncertain or excessive"
            # A finite parent allocation cannot safely admit additional work
            # after an unknown or over-limit report, even in unrelated branches.
            # In-flight callbacks remain cooperative; no charged claim is recycled.
            if plan.parent_remaining is not None and (not report["usage_reported"] or
                    report["tokens"] > handles[i].spec.budget_tokens):
                admission_closed = True
            handles[i].result = result
            if board is not None:
                board.finish(i, result.ok, usage=result)

        with futures.ThreadPoolExecutor(max_workers=limit, thread_name_prefix="subagent-dag") as pool:
            while pending or running:
                # Propagate failed prerequisites and cancellation even if all
                # worker slots are occupied. No worktree for blocked branches.
                while True:
                    removed = False
                    for i in sorted(pending):
                        bad = [j for j in sorted(plan.prerequisites[i])
                               if handles[j].result is not None and handles[j].result.ok is not True]
                        reason = ("parent cancelled or expired" if self._stopped(parent_ctx) else
                                  "parent resource admission closed: uncertain or excessive child usage" if admission_closed else
                                  "prerequisite failed: " + ", ".join(handles[j].spec.name for j in bad)
                                  if bad else "")
                        if reason:
                            pending.remove(i)
                            complete(i, self._not_started(handles[i], reason))
                            removed = True
                    if not removed:
                        break
                for i in sorted(pending):
                    if len(running) >= limit or self._stopped(parent_ctx):
                        break
                    if all(handles[j].result is not None and handles[j].result.ok is True
                           for j in plan.prerequisites[i]):
                        pending.remove(i)
                        handle = handles[i]
                        if handle.evidence_requirements:
                            refs = board.required_ranges(i, handle.evidence_requirements)
                            if refs is None:
                                complete(i, self._not_started(handle, "required predecessor evidence missing or conflicting"))
                                continue
                            handle.evidence = refs
                        self._prepare_handle(handle, board, base=base)
                        running[pool.submit(self._run_one, handles[i], parent_ctx)] = i
                if running:
                    done, _ = futures.wait(running, return_when=futures.FIRST_COMPLETED)
                    for future in sorted(done, key=running.__getitem__):
                        i = running.pop(future)
                        try:
                            result = future.result()
                        except BaseException as exc:
                            result = SubAgentResult(name=handles[i].spec.name, spawn_index=i, ok=False,
                                                    error=f"{type(exc).__name__}: {exc}"[:1000])
                        complete(i, result)
                elif pending and not self._stopped(parent_ctx):
                    # A required-evidence refusal can unblock failure propagation
                    # without submitting a worker in this iteration.
                    if any(handles[j].result is not None and handles[j].result.ok is not True
                           for i in pending for j in plan.prerequisites[i]):
                        continue
                    raise RuntimeError("validated subagent dependency graph made no progress")

    def spawn_one(
        self,
        spec: SubAgentSpec,
        *,
        parent_ctx: Optional[RunContext] = None,
        index: int = 0,
        cleanup: bool = True,
    ) -> SubAgentResult:
        """Run exactly one spec in its own worktree.

        This is the single-spec form of :meth:`spawn`, and it exists so the
        LangGraph fan-out can dispatch one graph branch per spec while still
        using *this* runner's isolation rules.  The graph previously drove the
        A2A runner (``agents/subagents.py``), which takes ``SubAgentSpawn`` — a
        type the product never builds.  Measured: with the default
        ``GIGAFORGE_SUBAGENT_ENGINE=langgraph`` every fan-out raised
        ``'SubAgentSpec' object has no attribute 'payload'``, the exception was
        swallowed by ``_subagent_diff``'s ``except Exception``, and
        ``--subagents`` silently ran with no sub-agents at all.

        Worktree creation and cleanup live here rather than in the graph: the
        runner owns them, and a graph node that created its own worktree would
        be a second, divergent implementation of the isolation rules.
        """
        from gigaforge.conductor import has_dependencies
        from gigaforge.economy import current_scope
        if current_scope.get() is not None:
            raise ValueError("nested fan-out inside delegated energy scope is unsupported")
        if has_dependencies(spec):
            raise ValueError("completion dependencies require a complete native fan-out")
        worktree: Optional[Worktree] = None
        if self.worktrees is not None:
            try:
                worktree = self.worktrees.create(spec.name)
            except WorktreeError as exc:
                worktree = Worktree(name=spec.name, path="", branch="", created=False,
                                    error=str(exc))
        handle = SubAgentHandle(index=index, spec=spec, worktree=worktree)
        try:
            handle.result = self._run_one(handle, parent_ctx)
        finally:
            if cleanup and self.worktrees is not None and worktree is not None and worktree.created:
                self.worktrees.remove(spec.name)
        return handle.result or SubAgentResult(
            name=spec.name, spawn_index=index, ok=False,
            error="sub-agent produced no result",
        )

    def _run_parallel(
        self, handles: list[SubAgentHandle], parent_ctx: Optional[RunContext]
    ) -> None:
        with futures.ThreadPoolExecutor(max_workers=self.max_workers,
                                        thread_name_prefix="subagent") as pool:
            future_map = {
                pool.submit(self._run_one, handle, parent_ctx): handle
                for handle in handles
            }
            for future in futures.as_completed(future_map):
                handle = future_map[future]
                try:
                    handle.result = future.result()
                except BaseException as exc:  # noqa: BLE001 - recorded per handle
                    handle.result = SubAgentResult(
                        name=handle.spec.name, spawn_index=handle.index, ok=False,
                        error=f"{type(exc).__name__}: {exc}"[:1000],
                    )

    def _run_one(
        self, handle: SubAgentHandle, parent_ctx: Optional[RunContext]
    ) -> SubAgentResult:
        endpoint = handle.collective
        if endpoint is None:
            return self._execute_one(handle, parent_ctx)
        endpoint.board.start(handle.index)
        result = None
        try:
            result = self._execute_one(handle, parent_ctx)
            return result
        finally:
            # Delegated outcomes are finalized by the coordinator only after
            # the durable quota has been sealed and checked.
            if handle.energy_scope is None:
                endpoint.board.finish(handle.index, result.ok if result else False, usage=result)

    def _execute_one(
        self, handle: SubAgentHandle, parent_ctx: Optional[RunContext]
    ) -> SubAgentResult:
        spec = handle.spec
        started = self.clock.now()
        worktree = handle.worktree
        if handle.scheduled:
            if self._stopped(parent_ctx):
                return self._not_started(handle, "parent cancelled or expired")
            if worktree is None or not worktree.created or not worktree.branch:
                return self._not_started(handle, "isolated Git worktree unavailable: " +
                                         (worktree.error if worktree else "missing"))
        if handle.evidence_requirements:
            # A predecessor may have observed modified bytes. No predecessor
            # patch is applied; the actual recipient must contain the witness.
            if (handle.collective is None or not handle.collective.board.confirm_required(
                    handle.index, handle.evidence_requirements, handle.evidence, worktree.path)):
                return self._not_started(handle, "required predecessor evidence stale or unavailable in recipient")
        if self.trace is not None:
            self.trace.event("subagent.start", name=spec.name, spawn_index=handle.index,
                             phase=spec.phase)

        if worktree is not None and not worktree.created:
            self._emit("subagents.no_worktree", name=spec.name, error=worktree.error)
            if self.trace is not None:
                self.trace.event("subagent.finish", name=spec.name, spawn_index=handle.index,
                                 ok=False, error=worktree.error,
                                 duration_ms=round((self.clock.now() - started) * 1000.0, 3))
            return SubAgentResult(
                name=spec.name, spawn_index=handle.index, ok=False,
                error=f"worktree unavailable: {worktree.error}",
                worktree="", branch="",
            )

        # Context isolation: a fresh RunContext with its own artifacts bag and a
        # child TaskState.  The parent's extras never cross.
        ctx = self._isolated_context(handle, parent_ctx, worktree)
        try:
            from gigaforge.economy import scoped
            with scoped(handle.energy_scope):
                produced = self.run_fn(spec, ctx)
        except BaseException as exc:  # noqa: BLE001 - recorded, not raised
            error = f"{type(exc).__name__}: {exc}"[:1000]
            if self.trace is not None:
                self.trace.event("subagent.finish", name=spec.name, spawn_index=handle.index,
                                 ok=False, error=error,
                                 duration_ms=round((self.clock.now() - started) * 1000.0, 3))
            return SubAgentResult(
                name=spec.name, spawn_index=handle.index, ok=False,
                error=error,
                worktree=worktree.path if worktree else "",
                branch=worktree.branch if worktree else "",
                metrics={"duration_ms": (self.clock.now() - started) * 1000.0},
            )

        result = self._normalise_result(handle, produced, worktree)
        if handle.scheduled:
            from .pipeline_helpers import _child_usage_payload
            explicit_ok = (produced.get("ok") if isinstance(produced, Mapping) else
                           produced.ok if isinstance(produced, SubAgentResult) else None)
            report = _child_usage_payload(result)
            for key, value in report.items():
                setattr(result, key, value)
            wrong_name = result.name != spec.name
            result.name = spec.name
            if (explicit_ok is not True or wrong_name or not report["usage_reported"] or
                    report["tokens"] > spec.budget_tokens):
                result.ok = False
                reason = ("child identity mismatch" if wrong_name else
                          "child reported failure" if explicit_ok is False else
                          "missing explicit success report" if explicit_ok is not True else
                          "unconfirmed child usage" if not report["usage_reported"] else
                          "child token allocation exceeded")
                result.error = result.error or reason
        # This field is reserved for host admission evidence, not child claims.
        result.metrics.pop("conductor_evidence", None)
        result.metrics.pop("energy_quota", None)
        result.metrics.pop("energy_redistributed", None)
        if handle.evidence_requirements:
            result.metrics["conductor_evidence"] = [
                {"producer_slot": slot, "path": ref.path, "start": ref.start,
                 "end": ref.end, "sha256": ref.sha256} for slot, ref in handle.evidence
            ]
        result.metrics.setdefault("duration_ms", (self.clock.now() - started) * 1000.0)

        if self.metrics is not None:
            self.metrics.incr("core.subagent.runs", 1,
                              {"name": spec.name, "ok": str(result.ok)})
            self.metrics.observe("core.subagent.duration_ms",
                                 result.metrics["duration_ms"], {"name": spec.name})
        if self.trace is not None:
            self.trace.event("subagent.finish", name=spec.name, spawn_index=handle.index,
                             ok=result.ok, worktree=result.worktree,
                             duration_ms=round(result.metrics["duration_ms"], 3))
        return result

    def _isolated_context(
        self,
        handle: SubAgentHandle,
        parent_ctx: Optional[RunContext],
        worktree: Optional[Worktree],
    ) -> RunContext:
        spec = handle.spec
        if parent_ctx is None:
            ctx = RunContext(run_id=f"subagent-{handle.index}", phase=spec.phase,
                             node=spec.name, clock=self.clock, metrics=self.metrics,
                             trace=self.trace, collective=handle.collective)
            if worktree is not None and worktree.path:
                ctx.extras["worktree"] = worktree.path
                ctx.extras["worktree_branch"] = worktree.branch
            if self.settings.isolate_context:
                ctx.state = _isolated_state(None, spec)
            return ctx
        ctx = parent_ctx.child(
            phase=spec.phase,
            node=spec.name,
            artifacts={},
            # The extras bag is where an "isolation leak" would hide, so it is
            # deliberately emptied for the sub-agent.
            extras={"spawn_index": handle.index, "subagent": spec.name},
            collective=handle.collective,
        )
        if worktree is not None and worktree.path:
            ctx.extras["worktree"] = worktree.path
            ctx.extras["worktree_branch"] = worktree.branch
        if self.settings.isolate_context and not self.settings.inherit_state:
            ctx.state = _isolated_state(parent_ctx, spec)
        return ctx

    def _normalise_result(
        self, handle: SubAgentHandle, produced: Any, worktree: Optional[Worktree]
    ) -> SubAgentResult:
        spec = handle.spec
        base = SubAgentResult(
            name=spec.name, spawn_index=handle.index, ok=False,
            worktree=worktree.path if worktree else "",
            branch=worktree.branch if worktree else "",
        )
        if produced is None:
            base.error = "sub-agent returned nothing"
            return base
        if isinstance(produced, SubAgentResult):
            produced.spawn_index = handle.index
            produced.name = produced.name or spec.name
            if worktree is not None:
                produced.worktree = produced.worktree or worktree.path
                produced.branch = produced.branch or worktree.branch
            return produced
        if isinstance(produced, str):
            base.summary = produced[:4000]
            base.ok = True
            return base
        if isinstance(produced, Mapping):
            base.ok = bool(produced.get("ok", True))
            base.diff = str(produced.get("diff", ""))
            base.summary = str(produced.get("summary", ""))[:4000]
            base.usage = produced.get("usage")
            from .pipeline_helpers import _child_usage_payload
            for key, value in _child_usage_payload(produced).items():
                setattr(base, key, value)
            base.error = str(produced.get("error", ""))
            base.validate = produced.get("validate")
            extra = produced.get("metrics")
            if isinstance(extra, Mapping):
                base.metrics.update(extra)
            return base
        base.summary = str(produced)[:4000]
        base.ok = True
        return base

    # ── aggregation ──────────────────────────────────────────────────────────
    @staticmethod
    def aggregate(
        results: Sequence[SubAgentResult],
        *,
        owns_paths: Mapping[str, Sequence[str]] | None = None,
        root: Path | str = ".",
        config: Any = None,
    ) -> dict[str, Any]:
        """Merge sub-agent results **in spawn order**, through the acceptance gate.

        This method had no caller in the product: the pipeline concatenated the
        diffs itself with ``"\\n".join(...)``, which is how two children creating
        the same file merged to ``ok: True`` with one child's work silently gone.
        It now delegates to :func:`gigaforge.core.acceptance.merge_diffs`, so the
        merge has exactly one implementation and this method is the reporting
        view of it rather than a second, divergent one.

        ``owns_paths`` maps a child's name to the paths it was assigned; a child
        that wrote outside them is rejected with a reason instead of merged.
        """
        from .acceptance import merge_diffs

        ordered = sorted(results, key=lambda r: r.spawn_index)
        entries = [
            {
                "name": r.name,
                "diff": r.diff,
                "owns_paths": tuple((owns_paths or {}).get(r.name, ())),
            }
            for r in ordered
            if r.ok and r.diff
        ]
        report = merge_diffs(entries, root=root, config=config)
        return {
            "count": len(ordered),
            "ok": sum(1 for r in ordered if r.ok),
            "failed": [r.name for r in ordered if not r.ok],
            "order": [r.name for r in ordered],
            "summaries": {r.name: r.summary for r in ordered if r.summary},
            "diff": report.diff,
            "accepted": list(report.accepted),
            "rejected": list(report.rejected),
            "conflicts": list(report.conflicts),
            "errors": {r.name: r.error for r in ordered if r.error},
            "usage": _merge_usage([r.usage for r in ordered if r.usage]),
            "results": [r.to_dict() for r in ordered],
        }

    def _emit(self, kind: str, **payload: Any) -> None:
        if self.metrics is not None:
            self.metrics.incr(f"core.{kind}", 1)
        if self.trace is not None:
            self.trace.event(kind, **payload)


def _isolated_state(parent_ctx: RunContext, spec: SubAgentSpec) -> Any:
    """A fresh TaskState for a sub-agent, sharing only the immutable prefix.

    The prefix is shared on purpose: it is the stable, cacheable part, and
    re-deriving it per sub-agent would defeat prefix caching for no benefit.  The
    scratchpad, plan, history and counters are all new.
    """
    from .state import TaskState

    parent_state = getattr(parent_ctx, "state", None)
    state = TaskState(
        run_id=f"{getattr(parent_ctx, 'run_id', '') or 'root'}:{spec.name}",
        goal=spec.goal,
        prefix=getattr(parent_state, "prefix", None),
        slice_hash=getattr(parent_state, "slice_hash", ""),
        git_sha=getattr(parent_state, "git_sha", ""),
    )
    return state


def _merge_usage(usages: Sequence[Any]) -> dict[str, int]:
    merged = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0, "calls": 0}
    for usage in usages:
        if isinstance(usage, Mapping):
            data = usage
        elif hasattr(usage, "to_dict"):
            data = usage.to_dict()
        else:
            continue
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            merged[key] += int(data.get(key, 0) or 0)
        merged["calls"] += 1
    return merged


__all__ = [
    "WorktreeManager",
    "Worktree",
    "SubAgentRunner",
    "SubAgentHandle",
    "SubAgentSpec",
    "SubAgentResult",
    "SubAgentFn",
]
