"""The task brief — facts the harness computes so the model does not guess.

**Why this module exists.**  Every live run paid tokens for the model to work
out things the harness already knew or could measure in microseconds:

* whether the file the goal names exists, and how big it is;
* what language the repository is written in, and how many files it has;
* which test command this project uses;
* whether the goal forbids changes ("do not change any files");
* which paths the goal names at all.

The model guessed at these, and a guess about the tree is the most expensive
kind: a wrong "the file exists" produces an edit to a file that is not there, a
wrong "there are tests" produces a `run_tests` call that fails, and a wrong
"this is a page goal" produces a landing page for a database fix.  The
classifier already answers the last one; the rest are a `stat` and a `glob`.

**What a brief is.**  A short, structured block of *measured* facts, rendered
into the system prefix.  It is not advice and it is not a plan: every line is
something the harness observed, and a fact it could not observe is absent
rather than guessed.  That distinction is the whole point — a brief that says
"3 files, Python, pytest" is useful; one that says "probably a Python project"
is a guess wearing a fact's clothes.

**Why it is cheap.**  The brief is built once per run, from the same
filesystem walk the classifier already does, and it is bounded: at most
``max_paths`` named paths and ``max_files`` repository files are listed.  A
brief that grows with the repository would be a second repo map, and the repo
map already exists.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

__all__ = ["TaskBrief", "build_brief", "render_brief"]

#: Extensions that identify a language, for the one-line summary.
_LANGUAGES: dict[str, str] = {
    ".py": "Python", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
    ".jsx": "JavaScript", ".go": "Go", ".rs": "Rust", ".java": "Java",
    ".kt": "Kotlin", ".rb": "Ruby", ".php": "PHP", ".cs": "C#", ".c": "C",
    ".h": "C", ".cpp": "C++", ".swift": "Swift", ".scala": "Scala",
}

#: Test-runner markers, checked in order.  The first match wins, because a
#: repository with both a `pyproject.toml` and a `Makefile` is a Python project
#: whose Makefile happens to exist.
_TEST_MARKERS: tuple[tuple[str, str], ...] = (
    ("pyproject.toml", "pytest"),
    ("pytest.ini", "pytest"),
    ("tox.ini", "pytest"),
    ("setup.cfg", "pytest"),
    ("package.json", "npm test"),
    ("Cargo.toml", "cargo test"),
    ("go.mod", "go test ./..."),
    ("pom.xml", "mvn test"),
    ("build.gradle", "gradle test"),
    ("Makefile", "make test"),
)

#: Phrases that forbid a change.  Duplicated from the classifier on purpose:
#: the classifier uses them to *route*, the brief uses them to *state a
#: constraint to the model*, and a shared constant would couple two decisions
#: that must be able to diverge.
_NO_CHANGE = (
    "do not change", "don't change", "do not edit", "don't edit",
    "do not modify", "don't modify", "do not touch", "don't touch",
    "no file changes", "no changes", "without changing", "read-only",
    "read only", "answer in chat", "just answer", "only answer",
)

_PATH_RE = re.compile(r"[A-Za-z0-9_][\w./\\-]*\.[A-Za-z0-9]{1,8}\b")

#: A bare word that could be a directory name.  ``_PATH_RE`` requires an
#: extension, so "look at src" named no path at all and the brief said nothing
#: about a directory the goal was pointing at.  A bare token is only treated as
#: a path when it actually exists as a directory in the tree — otherwise every
#: English word would become a "missing path".
_BARE_RE = re.compile(r"\b[A-Za-z_][\w-]{1,40}\b")


@dataclass(frozen=True)
class NamedPath:
    """One path the goal names, and what the filesystem says about it."""

    path: str
    exists: bool
    is_dir: bool = False
    size_bytes: int = 0
    lines: int = 0
    language: str = ""

    def describe(self) -> str:
        if not self.exists:
            return f"`{self.path}` — does not exist (the run must create it)"
        if self.is_dir:
            return f"`{self.path}` — directory"
        bits = [f"{self.size_bytes} bytes"]
        if self.lines:
            bits.append(f"{self.lines} lines")
        if self.language:
            bits.append(self.language)
        return f"`{self.path}` — exists, " + ", ".join(bits)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "exists": self.exists,
            "is_dir": self.is_dir,
            "size_bytes": self.size_bytes,
            "lines": self.lines,
            "language": self.language,
        }


@dataclass(frozen=True)
class TaskBrief:
    """Measured facts about the task and the tree it will run against."""

    #: The classifier's verdict and the evidence behind it.
    task_kind: str = ""
    task_evidence: str = ""
    #: Paths the goal names, resolved against the tree.
    named_paths: tuple[NamedPath, ...] = ()
    #: Repository shape: how many files, which languages, how big.
    file_count: int = 0
    languages: tuple[tuple[str, int], ...] = ()
    #: The test command this project uses, or empty when none was found.
    test_command: str = ""
    #: True when the goal explicitly forbids changing files.
    read_only: bool = False
    #: True when the goal asks for a reply rather than a change.
    wants_answer: bool = False
    #: Real source the goal refers to, quoted verbatim by the harness.
    #:
    #: Measured live: a goal said "write a design note explaining the GigaForge
    #: decision ladder: the four levels, when a step escalates, and why L0
    #: exists".  The model wrote a confident, well-structured document that
    #: described L0 as "Initial Assessment", L1 as "Detailed Analysis" and L3 as
    #: "Final Approval" — none of which is what the ladder does.  It never read
    #: the module; it invented a plausible ladder from the words in the goal.
    #:
    #: The harness can prevent that deterministically: when the goal names a
    #: module that exists, the module's own text is quoted into the brief.  A
    #: model that has the source in front of it cannot invent a different one,
    #: and the tokens spent quoting it are fewer than the tokens spent writing a
    #: wrong document and then a right one.
    grounding: tuple[tuple[str, str], ...] = ()
    #: Anything the harness measured that does not fit the fields above.
    notes: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not (
            self.task_kind
            or self.named_paths
            or self.file_count
            or self.test_command
            or self.read_only
            or self.wants_answer
            or self.grounding
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_kind": self.task_kind,
            "task_evidence": self.task_evidence,
            "named_paths": [p.to_dict() for p in self.named_paths],
            "file_count": self.file_count,
            "languages": [list(pair) for pair in self.languages],
            "test_command": self.test_command,
            "read_only": self.read_only,
            "wants_answer": self.wants_answer,
            "grounding": [path for path, _ in self.grounding],
            "notes": list(self.notes),
        }


def _language_of(path: Path) -> str:
    return _LANGUAGES.get(path.suffix.lower(), "")


def _count_lines(path: Path, *, limit: int = 2_000_000) -> int:
    """Line count, bounded so a huge file cannot stall the brief."""
    try:
        if path.stat().st_size > limit:
            return 0
        with path.open("rb") as handle:
            return sum(1 for _ in handle)
    except OSError:
        return 0


def _named_paths(goal: str, *, root: Path | None = None) -> list[str]:
    """Path-like tokens in the goal, de-duplicated, order preserved.

    Two tiers, because a goal names paths in two ways:

    * a token with an extension (``db.py``, ``docs/design.md``) is a path
      whether or not it exists — that is exactly the case the brief must
      report as "does not exist, the run must create it";
    * a bare token (``src``) is a path only when it exists as a directory.
      Without that check every English word would become a missing path, and a
      brief full of "``the`` — does not exist" is noise the model learns to
      ignore.
    """
    seen: dict[str, None] = {}
    for match in _PATH_RE.finditer(goal or ""):
        token = match.group(0).replace("\\", "/").lstrip("./")
        if token and token not in seen:
            seen[token] = None
    if root is not None:
        for match in _BARE_RE.finditer(goal or ""):
            token = match.group(0)
            if token in seen:
                continue
            try:
                if (root / token).is_dir():
                    seen[token] = None
            except OSError:
                continue
    return list(seen)


def _walk(root: Path, *, max_files: int) -> tuple[int, dict[str, int]]:
    """Count files and languages, skipping the directories that are not source.

    The skip test is applied to the path **relative to the root**, not to the
    absolute path.  Measured live: a goal run works in an isolated copy at
    ``<repo>/.gigaforge/workspaces/<id>/project``, and the absolute path of
    every file in it contains ``.gigaforge`` — so the whole copy was skipped and
    the brief reported ``files: 0`` on a 400-file repository.  A skip list is
    about the tree being measured, not about where that tree happens to live.
    """
    skip = {
        ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
        ".ruff_cache", ".mypy_cache", "dist", "build", ".gigaforge", ".tox",
        "site-packages", ".idea", ".vscode",
    }
    count = 0
    languages: dict[str, int] = {}
    for path in root.rglob("*"):
        if count >= max_files:
            break
        try:
            if not path.is_file():
                continue
            relative = path.relative_to(root)
        except (OSError, ValueError):
            continue
        if any(part in skip for part in relative.parts):
            continue
        count += 1
        language = _language_of(path)
        if language:
            languages[language] = languages.get(language, 0) + 1
    return count, languages


def _test_command(root: Path) -> str:
    for marker, command in _TEST_MARKERS:
        try:
            if (root / marker).is_file():
                return command
        except OSError:
            continue
    return ""


#: Suffixes that are almost always the run's OUTPUT rather than its subject.
#: A goal that names ``docs/design.md`` is asking for that file to be written;
#: quoting it as "the source" is quoting the answer instead of the question.
_OUTPUT_SUFFIXES = frozenset(
    {".md", ".markdown", ".mdx", ".rst", ".txt", ".adoc", ".html", ".htm"}
)

#: Words that appear in every goal and therefore rank every file equally.
#: Kept deliberately small: a word that is merely common in prose ("write",
#: "document") still carries subject information when it is rare in the tree,
#: and the ranking already discounts a word that matches everything.
_STOPWORDS = frozenset(
    {
        "about", "after", "also", "and", "any", "are", "because", "been",
        "before", "being", "both", "but", "can", "could", "describe", "did",
        "does", "each", "explain", "for", "from", "have", "here", "how",
        "into", "its", "just", "like", "make", "more", "most", "must", "need",
        "not", "now", "only", "other", "our", "out", "over", "please", "same",
        "should", "some", "such", "than", "that", "the", "their", "them",
        "then", "there", "these", "they", "this", "those", "through", "under",
        "use", "used", "using", "very", "was", "were", "what", "when", "where",
        "which", "while", "who", "why", "will", "with", "would", "write",
        "your",
    }
)


def _grounding(
    goal: str, root: Path | None, *, max_files: int = 2, max_chars: int = 6000
) -> tuple[tuple[str, str], ...]:
    """Real source the goal refers to, quoted verbatim.

    A goal that names a module (``the decision ladder``, ``ladder.py``,
    ``core/ladder``) is asking about code that exists.  The harness can find it
    and quote it, which is cheaper and more reliable than hoping the model
    reads it: measured live, a document goal invented a completely different
    ladder from the words in the goal and never opened the module.

    Selection is deterministic and narrow:

    * a path the goal names explicitly, if it exists;
    * otherwise a file whose stem appears in the goal's words;
    * otherwise nothing — a guess at "the relevant file" is how a brief starts
      quoting the wrong module.

    The quote is capped: a brief is context, not a repository dump.
    """
    if root is None or not root.is_dir():
        return ()
    words = {w.lower() for w in re.findall(r"[A-Za-z0-9_]{3,}", goal or "")}
    if not words:
        return ()

    # Candidate pool: every file whose stem the goal names, plus every path the
    # goal names.  The pool is then RANKED by how much of the goal's own
    # vocabulary the file actually contains.
    #
    # Why ranking and not "first stem match wins": measured live, the goal
    # "write a document describing the decision ladder … in the GigaForge agent
    # harness" matched the stem ``harness`` and quoted ``bench/harness.py``
    # first — a file that defines no level at all — while ``core/ladder.py``,
    # the module the document was about, was quoted second and lost in the
    # noise.  The model then described L0 as "Initial Assessment".  A stem match
    # is a guess about a filename; the file's own text is evidence about its
    # subject, and the harness can read it.
    pool: list[Path] = []
    try:
        for path in sorted(root.rglob("*.py")):
            try:
                relative = path.relative_to(root)
            except ValueError:
                continue
            # Relative parts, not absolute: a goal run's copy lives under
            # ``.gigaforge/workspaces/…``, so an absolute-path test skipped the
            # entire tree and the brief quoted nothing.
            if any(part in {".git", ".venv", "node_modules", "tests"}
                   for part in relative.parts):
                continue
            if path.stem.lower() in words:
                pool.append(path)
    except OSError:
        return ()

    # A path the goal names, if it exists and is not the output being written.
    # A path that does not exist is not source; it is the output.
    for rel in _named_paths(goal, root=root):
        target = root / rel
        try:
            if target.is_file() and target.suffix.lower() not in _OUTPUT_SUFFIXES:
                pool.append(target)
        except OSError:
            continue

    if not pool:
        return ()

    # Distinct goal words worth matching: short function words ("the", "and",
    # "what") match every file and therefore rank nothing.
    subject_words = {w for w in words if len(w) >= 4 and w not in _STOPWORDS}

    def _score(path: Path) -> tuple[int, int]:
        """(content hits, stem hit) — content first, filename as a tiebreak."""
        try:
            head = path.read_text(encoding="utf-8", errors="replace")[:40_000].lower()
        except OSError:
            return (0, 0)
        hits = 0
        for word in subject_words:
            # Prefix match so "escalates" in the goal finds "escalation" in the
            # source: the goal is prose, the module is code, and they rarely
            # share an inflection.
            if word in head or (len(word) >= 5 and word[:5] in head):
                hits += 1
        return (hits, 1 if path.stem.lower() in words else 0)

    ranked = sorted(pool, key=lambda p: (_score(p), -len(str(p))), reverse=True)
    # A file that shares no vocabulary with the goal AND whose name the goal
    # does not use is not its subject; quoting it would be the same guess the
    # ranking exists to avoid.  A stem match with no content hits is kept: the
    # goal naming the file is evidence, just weaker evidence than the file
    # talking about the goal's subject.
    candidates = [p for p in ranked if _score(p)[0] > 0 or _score(p)[1] > 0][:max_files]
    if not candidates:
        return ()

    quoted: list[tuple[str, str]] = []
    for path in candidates:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if len(text) > max_chars:
            text = text[:max_chars] + "\n# … (truncated)"
        try:
            rel = path.relative_to(root).as_posix()
        except ValueError:
            rel = str(path)
        quoted.append((rel, text))
    return tuple(quoted)


def build_brief(
    goal: str,
    *,
    repo_root: Path | str | None = None,
    task_kind: str = "",
    task_evidence: str = "",
    max_paths: int = 8,
    max_files: int = 5_000,
) -> TaskBrief:
    """Measure the task and the tree, and return the facts.

    ``task_kind``/``task_evidence`` are passed in rather than recomputed: the
    classifier already ran, and running it twice would be two answers to one
    question.  Everything else is measured here.
    """
    text = goal or ""
    low = text.lower()
    root = Path(repo_root) if repo_root is not None else None

    named: list[NamedPath] = []
    for rel in _named_paths(text, root=root)[:max_paths]:
        if root is None:
            named.append(NamedPath(path=rel, exists=False))
            continue
        target = root / rel
        try:
            if target.is_dir():
                named.append(NamedPath(path=rel, exists=True, is_dir=True))
            elif target.is_file():
                named.append(
                    NamedPath(
                        path=rel,
                        exists=True,
                        size_bytes=target.stat().st_size,
                        lines=_count_lines(target),
                        language=_language_of(target),
                    )
                )
            else:
                named.append(NamedPath(path=rel, exists=False))
        except OSError:
            named.append(NamedPath(path=rel, exists=False))

    file_count = 0
    languages: tuple[tuple[str, int], ...] = ()
    test_command = ""
    if root is not None and root.is_dir():
        file_count, language_counts = _walk(root, max_files=max_files)
        languages = tuple(
            sorted(language_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:4]
        )
        test_command = _test_command(root)

    read_only = any(phrase in low for phrase in _NO_CHANGE)
    wants_answer = task_kind == "answer"

    grounding = _grounding(text, root)

    notes: list[str] = []
    if read_only:
        notes.append(
            "the goal forbids changing files: produce a reply, not a diff"
        )
    if wants_answer:
        notes.append("the goal asks for a reply: the run's output is text")
    if grounding:
        notes.append(
            "the source the goal refers to is quoted below: describe what it "
            "actually does, not what its name suggests"
        )

    return TaskBrief(
        task_kind=task_kind,
        task_evidence=task_evidence,
        named_paths=tuple(named),
        file_count=file_count,
        languages=languages,
        test_command=test_command,
        read_only=read_only,
        wants_answer=wants_answer,
        grounding=grounding,
        notes=tuple(notes),
    )


def render_brief(brief: TaskBrief) -> str:
    """Render the brief as a prompt block, or ``""`` when there is nothing to say.

    Every line is a measurement.  A brief with no facts renders to nothing
    rather than to a heading with an empty body — an empty section in a system
    prompt is tokens spent to say nothing.
    """
    if brief.is_empty:
        return ""

    lines: list[str] = ["## Task brief (measured, not guessed)"]

    if brief.task_kind:
        line = f"- Task class: **{brief.task_kind}**"
        if brief.task_evidence:
            line += f" — {brief.task_evidence}"
        lines.append(line)

    if brief.named_paths:
        lines.append("- Paths the goal names:")
        for named in brief.named_paths:
            lines.append(f"  - {named.describe()}")

    if brief.file_count:
        shape = f"- Repository: {brief.file_count} files"
        if brief.languages:
            shape += " (" + ", ".join(f"{name} {count}" for name, count in brief.languages) + ")"
        lines.append(shape)

    if brief.test_command:
        lines.append(f"- Test command: `{brief.test_command}`")

    for note in brief.notes:
        lines.append(f"- {note}")

    for path, source in brief.grounding:
        lines.append(f"\n### Source: `{path}` (quoted by the harness)")
        lines.append("```")
        lines.append(source.rstrip())
        lines.append("```")

    return "\n".join(lines)
