"""Support functions used by the task pipeline orchestration."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from .contracts import RunContext, ValidateResult
from .fixloop import FixIteration, FixLoopResult
from ..harness.diff_parse import normalise_path, split_diff


def _allocate_subagent_budget(
    budget_tokens: int, tokens_used: int, child_count: int
) -> int:
    """Split a finite remaining task allowance evenly among active children.

    ``0`` preserves the existing convention that no explicit token cap is set.
    """
    budget_tokens = max(0, int(budget_tokens))
    child_count = max(0, int(child_count))
    if budget_tokens == 0 or child_count == 0:
        return 0
    remaining = max(0, budget_tokens - max(0, int(tokens_used)))
    return remaining // child_count


def _child_usage_payload(result: Any) -> dict[str, Any]:
    """Normalize typed child ledger data without manufacturing a known zero.

    This is trusted runtime telemetry, not a model response. Missing or invalid
    totals mark the report incomplete; valid nonnegative values are retained.
    """
    get = result.get if isinstance(result, Mapping) else lambda k, d=None: getattr(result, k, d)
    totals = {k: get(k) for k in ("tokens", "calls", "cost_micros")}
    valid = all(type(v) is int and v >= 0 for v in totals.values())
    def natural(v):
        return v if type(v) is int and v >= 0 else 0
    phases = get("phase_usages", {})
    costs = get("phase_cost_micros", {})
    phase_usages = {}
    if isinstance(phases, Mapping):
        for phase, usage in phases.items():
            if isinstance(phase, str) and isinstance(usage, Mapping):
                phase_usages[phase] = {k: natural(usage.get(k)) for k in
                    ("prompt_tokens", "completion_tokens", "total_tokens", "calls")}
                if any(type(usage.get(k)) is not int or usage.get(k) < 0 for k in
                       ("prompt_tokens", "completion_tokens", "total_tokens", "calls")):
                    valid = False
            else:
                valid = False
    else:
        valid = False
    phase_costs = {}
    if isinstance(costs, Mapping):
        for phase, cost in costs.items():
            if isinstance(phase, str) and type(cost) is int and cost >= 0:
                phase_costs[phase] = cost
            else:
                valid = False
    else:
        valid = False
    # Phase totals may be more complete than a top-level report; never lose them.
    clean = {k: natural(v) for k,v in totals.items()}
    derived = {"tokens": sum(v["total_tokens"] for v in phase_usages.values()),
               "calls": sum(v["calls"] for v in phase_usages.values()),
               "cost_micros": sum(phase_costs.values())}
    if any(clean[k] < derived[k] for k in derived):
        valid = False
    clean = {k: max(clean[k], derived[k]) for k in clean}
    return {**clean, "phase_usages": phase_usages, "phase_cost_micros": phase_costs,
            "usage_reported": valid and get("usage_reported", False) is True}


def _account_child_usage(state: Any, result: Any) -> dict[str, Any]:
    """Merge reported child usage exactly once per caller-supplied result.

    Missing phase detail falls into a subagents bucket, not a second total.
    The caller owns fan-out identity/idempotency and budget admission.
    """
    report = _child_usage_payload(result)
    keys = ("prompt_tokens", "completion_tokens", "total_tokens", "calls")
    for phase, usage in report["phase_usages"].items():
        bucket = state.phase_usages.setdefault(phase, {k: 0 for k in keys})
        for key in keys:
            bucket[key] = int(bucket.get(key, 0) or 0) + usage[key]
    used = sum(u["total_tokens"] for u in report["phase_usages"].values())
    calls = sum(u["calls"] for u in report["phase_usages"].values())
    if report["tokens"] > used or report["calls"] > calls:
        bucket = state.phase_usages.setdefault("subagents", {k: 0 for k in keys})
        bucket["total_tokens"] += report["tokens"] - used
        bucket["calls"] += report["calls"] - calls
    for phase, cost in report["phase_cost_micros"].items():
        state.phase_cost_micros[phase] = int(state.phase_cost_micros.get(phase, 0)) + cost
        if phase in state.phase_usages:
            bucket = state.phase_usages[phase]
            bucket["cost_micros"] = int(bucket.get("cost_micros", 0)) + cost
    missing_cost = report["cost_micros"] - sum(report["phase_cost_micros"].values())
    if missing_cost:
        state.phase_cost_micros["subagents"] = int(state.phase_cost_micros.get("subagents", 0)) + missing_cost
        if "subagents" in state.phase_usages:
            bucket = state.phase_usages["subagents"]
            bucket["cost_micros"] = int(bucket.get("cost_micros", 0)) + missing_cost
    state.cost_micros += report["cost_micros"]
    return report


def _scoped_goal(goal: str, owns_paths: Sequence[str], all_paths: Sequence[str]) -> str:
    """The parent goal with every *other* path removed from the text.

    A child handed the full goal re-derives every file name in it.  Measured:
    a child told "only touch ``a.html``" still created ``index.html`` and
    ``b.html``, because ``_ensure_creations`` reads the paths out of the goal
    text and the goal text named all three.  Three children then rewrote each
    other's files and the run oscillated.

    Removing the other names is the deterministic half of the fix; the other
    half is ``apply_allow_paths`` on the child's firewall, which refuses the
    write even if the model invents the name anyway.
    """
    text = str(goal or "")
    mine = {str(p).replace("\\", "/") for p in owns_paths}
    for other in all_paths:
        rel = str(other).replace("\\", "/")
        if not rel or rel in mine:
            continue
        # Replace the path with a neutral token rather than deleting it: the
        # sentence around it still has to read as a goal.
        text = text.replace(rel, "(another file, not yours)")
        name = rel.rsplit("/", 1)[-1]
        if name and name != rel:
            text = text.replace(name, "(another file, not yours)")
    owned = ", ".join(f"`{p}`" for p in owns_paths)
    return (
        f"{text}\n\n"
        f"Your assignment covers ONLY {owned}. "
        "Do not create, edit or delete any other file: writes outside this set "
        "are refused by the guard and the work will be rejected."
    )


def _added_function_definitions(diff_text: str) -> list[tuple[str, str]]:
    """Extract added top-level function declarations from a unified diff."""
    path = ""
    found: list[tuple[str, str]] = []
    for line in str(diff_text or "").splitlines():
        if line.startswith("+++ b/"):
            path = line[6:].replace("\\", "/")
        elif path and line.startswith("+") and not line.startswith("+++"):
            match = re.match(r"\+\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(", line)
            if match:
                found.append((path, match.group(1)))
    return found


def _workspace_relative_path(raw: str, root: Path) -> str:
    """Map an absolute or relative path to this workspace, rejecting escapes."""
    value = str(raw or "").strip()
    if not value:
        return ""
    candidate = Path(value)
    if not candidate.is_absolute():
        if re.match(r"^[A-Za-z]:[\\/]", value):
            return ""
        candidate = Path(value.replace("\\", "/"))
    try:
        base = root.resolve()
        resolved = (candidate if candidate.is_absolute() else base / candidate).resolve()
        return resolved.relative_to(base).as_posix()
    except (OSError, ValueError):
        return ""


def _parse_plan(text: str) -> list[str]:
    """Extract numbered / bulleted steps from a plan answer."""
    if not text:
        return []
    steps: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        stripped = line
        for marker in (". ", ") "):
            index = line.find(marker)
            if 0 < index <= 3 and line[:index].isdigit():
                stripped = line[index + len(marker):].strip()
                break
        else:
            for prefix in ("- ", "* ", "\u2022 "):
                if stripped.startswith(prefix):
                    stripped = stripped[len(prefix):].strip()
                    break
        if stripped:
            steps.append(stripped)
    return steps[:24]


def _document_creation_diff(path: str, text: str) -> str:
    """A ``git``-style creation diff for a document the harness wrote.

    The body is emitted line by line rather than as one escaped line: a single
    ``+`` line containing literal ``\\n`` is what the coder produced, and it
    wrote a file whose entire content was one line of backslash-n.
    """
    lines = (text or "").rstrip("\n").split("\n")
    body = "".join(f"+{line}\n" for line in lines)
    return (
        f"diff --git a/{path} b/{path}\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        f"+++ b/{path}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
        f"{body}"
    )


def _task_kind_for(owner: Any, ctx: RunContext) -> Any:
    """The goal's task kind, tolerating a caller that predates ``_task_kind``.

    Node functions are called directly by tests with a lightweight stand-in for
    the pipeline, and those stand-ins have no ``_task_kind``.  Falling back to a
    fresh classification keeps them working without weakening the product path,
    which uses the cached verdict.
    """
    fn = getattr(owner, "_task_kind", None)
    if callable(fn):
        return fn(ctx)
    from gigaforge.harness.task_kind import classify_task

    root_fn = getattr(owner, "_repo_root", None)
    root = root_fn() if callable(root_fn) else None
    return classify_task(_original_goal(ctx.state.goal), root)


def _citations_from(result: Any) -> list[str]:
    """The URLs a search-backed answer actually saw.

    Read from the episode's own observations, not from the reply text: a model
    can write a plausible URL it never visited, and the acceptance gate must be
    able to tell "cited what it read" from "invented a source".  Only URLs that
    appear in a ``web_search`` observation count.
    """
    urls: list[str] = []
    for step in getattr(result, "steps", None) or []:
        if str(step.get("action") or "") != "web_search":
            continue
        observation = str(step.get("observation") or "")
        for match in re.finditer(r"https?://[^\s<>\"')\]]+", observation):
            url = match.group(0).rstrip(".,;:")
            if url not in urls:
                urls.append(url)
    return urls


def _broken_anchors(html: str) -> list[str]:
    """In-page links whose target id does not exist.

    **Measured live** on the cyberpunk landing page, agent mode: the footer
    linked ``#about``, ``#contact`` and ``#terms`` while the page defined only
    ``id="top"``.  Clicking any of them does nothing — a defect a browser shows
    and no tag-level check sees.  The run was accepted, because ``run`` does not
    attach a verifier at all and the structural audit did not look at anchors.

    ``href="#"`` is not a broken anchor: it is the conventional "top of page"
    link and has no target by design.  A link to another document
    (``page.html#x``) is out of scope here — this checks one file.
    """
    import re as _re

    ids = set(_re.findall(r"""\bid\s*=\s*["']([^"']+)["']""", html, _re.I))
    broken: list[str] = []
    for href in _re.findall(r"""\bhref\s*=\s*["']#([^"']+)["']""", html, _re.I):
        target = href.strip()
        if target and target not in ids and target not in broken:
            broken.append(target)
    if not broken:
        return []
    return ["internal links target missing ids: " + ", ".join(f"#{b}" for b in broken[:8])]


def _drop_hunks_for(diff: str, paths: set[str]) -> str:
    """Remove every file block that touches one of *paths*.

    Used for files the harness wrote itself: the assembled page is authoritative,
    and a model diff for the same path would edit a file the harness just built.

    **Both header forms are recognised**, because the harness produces both: the
    canonical ``diff --git a/X b/X`` and the bare ``--- a/X`` / ``+++ b/X`` pair
    that ``firewall.validator._add_hinted_file_headers`` emits.  The first
    version of this function matched only ``diff --git``, so the normalised diff
    the fix loop actually returns was never dropped: ``final_diff`` described a
    model edit that was not in the tree, and the report said "restored" while
    the diff still carried the edit.  See :mod:`gigaforge.harness.diff_parse`.
    """
    if not diff or not paths:
        return diff
    wanted = {normalise_path(p) for p in paths}
    return "".join(
        block.text for block in split_diff(diff) if block.path not in wanted
    )


def _keep_hunks_for(diff: str, paths: set[str]) -> str:
    """The complement of :func:`_drop_hunks_for`: only the blocks for *paths*."""
    if not diff or not paths:
        return ""
    wanted = {normalise_path(p) for p in paths}
    return "".join(
        block.text for block in split_diff(diff) if block.path in wanted
    )


def _merge_repaired_diff(original: str, repaired: str) -> str:
    """Replace the per-file blocks of *original* with the ones in *repaired*.

    The repair node recomputes a diff for the files it rewrote.  Those files
    must come from the recomputed diff — it is the only one that matches the
    tree — while every other file keeps the block the run already produced.

    A file is identified by its path, parsed from either header form.  When the
    original has no block for a file (the repair created it), the recomputed
    block is appended.
    """
    if not repaired:
        return original
    if not original:
        return repaired

    merged: dict[str, str] = {}
    for block in split_diff(original):
        merged[block.path] = block.text
    for block in split_diff(repaired):
        merged[block.path] = block.text
    return "".join(merged.values())


def _original_goal(goal: str) -> str:
    """The user's goal, with the goal-loop's own feedback block removed.

    ``GoalRunner`` appends a "LONG-LIVED GOAL MODE — CONTINUE THE EXISTING TASK"
    block to every cycle after the first.  Planning the artifact from that text
    made the section plan drift between cycles: measured live, cycle 1 planned
    ``hero, features, footer`` and cycles 2-3 planned ``hero, features, how,
    footer`` — the feedback prose mentioned "workflow", which the catalogue reads
    as a "how it works" section.  The plan must come from what the user asked
    for, not from the harness's own repair notes.
    """
    marker = "\n\nLONG-LIVED GOAL MODE"
    head, sep, _tail = (goal or "").partition(marker)
    return head.strip() if sep else (goal or "").strip()


def _diff_path_hint(ctx: RunContext) -> str:
    """Return a path only when the harness can identify one unambiguously."""
    for key in ("harness_owned_paths", "focus_paths"):
        paths = list(dict.fromkeys(
            str(path).strip() for path in (ctx.extras.get(key) or ()) if str(path).strip()
        ))
        if len(paths) == 1:
            return paths[0]

    task_kind = ctx.extras.get("task_kind") or {}
    if isinstance(task_kind, Mapping):
        paths = [
            str(path).strip()
            for key in ("artifact_paths", "edit_paths", "code_paths")
            for path in (task_kind.get(key) or ())
            if str(path).strip()
        ]
        paths = list(dict.fromkeys(paths))
        if len(paths) == 1:
            return paths[0]
    return ""


def _merge_focused_creation(
    result: FixLoopResult,
    diff: str,
    validation: ValidateResult,
    requested_paths: Sequence[str],
) -> dict[str, Any]:
    previous_accepted = result.accepted
    previous_diff = result.diff
    previous_files = list(result.changed_files)
    created_files = list(validation.changed_files)
    all_files = list(dict.fromkeys([*previous_files, *created_files]))
    requested = set(requested_paths)

    if validation.accepted:
        missing = sorted(requested.difference(all_files))
        result.diff = "\n".join(
            item for item in (previous_diff if previous_accepted else "", diff) if item
        )
        result.changed_files = all_files
        result.accepted = (previous_accepted or bool(created_files)) and not missing
        result.reason = "focused creation accepted" if result.accepted else "focused creation was partial"
        result.iterations.append(FixIteration(
            index=result.proposals + 1,
            kind="repair",
            diff=diff,
            accepted=True,
            reason=validation.reason or "accepted",
            validate=validation,
        ))
        return {"accepted": result.accepted, "files": created_files, "missing": missing}

    if not previous_accepted:
        result.diff = diff
        result.iterations.append(FixIteration(
            index=result.proposals + 1,
            kind="repair",
            diff=diff,
            accepted=False,
            reason=validation.reason or "rejected",
            validate=validation,
        ))
    result.accepted = False
    result.reason = validation.reason or "focused creation was rejected"
    missing = sorted(requested.difference(all_files)) or ["focused file creation was rejected"]
    return {"accepted": False, "files": created_files, "missing": missing}




def _fallback_summary(accepted: bool, diff: str) -> str:
    if not diff:
        return "No change was produced."
    verb = "Proposed a change" if accepted else "Produced a change that could not be validated"
    return f"{verb} ({len(diff)} chars of unified diff)."


def _deterministic_summary(prompt: str, ctx: RunContext) -> str:
    """The L0 handler for ``summarize``: describe the diff the harness holds.

    **Why this is not a model call.**  The summary of an accepted diff is a
    statement about data the harness already has — which files changed and how
    much.  Asking a model to write it is asking it to *guess at a computation*,
    which is exactly what the ladder exists to stop.  Measured: this phase cost
    a call on every run, and its output was a paraphrase of
    ``_fallback_summary``.

    **What it must not do.**  An answer goal's summary *is* the answer, so this
    handler declines those (``can_serve`` returns ``False``) and the model is
    asked.  A rejected diff is also declined: describing a change that failed
    validation buys a paragraph that contradicts the run's own verdict, and the
    pipeline already has a deterministic string for that case.
    """
    diff = str(ctx.extras.get("final_diff") or "")
    accepted = bool(ctx.extras.get("accepted"))
    if not diff or not accepted:
        # Nothing to describe, or nothing worth describing.  Declining lets the
        # caller keep its own fallback, which is the same string — but the
        # decision stays with the code that knows the run's verdict.
        return _fallback_summary(accepted, diff)
    # Read the file names out of the diff itself rather than from a separate
    # ``changed_files`` key.  The diff is the artifact the summary describes, so
    # deriving from it cannot disagree with it — and it does not depend on a
    # caller remembering to publish a second fact.  Measured: the first version
    # read ``changed_files``, which the summarize node never sets, so the
    # handler silently degraded to the generic fallback on every run.
    files = _files_in_diff(diff)
    if not files:
        return _fallback_summary(accepted, diff)
    shown = ", ".join(files[:6])
    more = f" and {len(files) - 6} more" if len(files) > 6 else ""
    return (
        f"Changed {len(files)} file(s): {shown}{more}. "
        f"{len(diff)} chars of unified diff, validated and accepted."
    )


def _files_in_diff(diff: str) -> list[str]:
    """The paths a unified diff touches, in first-seen order.

    Reads ``+++ b/<path>`` and falls back to ``diff --git a/x b/x``.  ``/dev/null``
    is skipped: it is the *absence* of a file, not a file.
    """
    import re as _re

    seen: list[str] = []
    for line in diff.splitlines():
        path = ""
        if line.startswith("+++ "):
            path = line[4:].strip()
        elif line.startswith("diff --git "):
            parts = line.split(" b/")
            if len(parts) == 2:
                path = "b/" + parts[1].strip()
        if not path or path == "/dev/null":
            continue
        if path.startswith("b/"):
            path = path[2:]
        path = _re.sub(r"\t.*$", "", path).strip()
        if path and path not in seen:
            seen.append(path)
    return seen


def _summary_can_serve(prompt: str, ctx: RunContext) -> bool:
    """``summarize`` is deterministic only when the summary is not the product.

    An answer goal's summary is the reply the person asked for, so a computed
    string would replace the deliverable.  Everything else — a diff summary — is
    a description of harness state.
    """
    if str(ctx.extras.get("answer_text") or "").strip():
        return False
    kind = str((ctx.extras.get("task_kind") or {}).get("kind", "") or "")
    if kind in {"answer", "analysis", "document"}:
        return False
    return bool(str(ctx.extras.get("final_diff") or "").strip())


_deterministic_summary.can_serve = _summary_can_serve  # type: ignore[attr-defined]
