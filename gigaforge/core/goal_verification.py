"""Workspace verification and result models for long-lived goals."""

from __future__ import annotations

import ast
import importlib.util
import os
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Optional, Protocol, Sequence
from urllib.parse import quote, unquote, urlsplit


_SENSITIVE_OUTPUT = re.compile(
    r"(?i)\b(token|secret|password|api[_-]?key|authorization)\b\s*[:=]\s*[^\s,;]+"
)


@dataclass
class VerificationCheck:
    """One deterministic check and the evidence it returned."""

    name: str
    status: str  # passed | failed | unavailable | skipped
    summary: str = ""
    elapsed_s: float = 0.0
    required: bool = True

    @property
    def passed(self) -> bool:
        return self.status == "passed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "summary": self.summary,
            "elapsed_s": round(self.elapsed_s, 3),
            "required": self.required,
        }


@dataclass
class VerificationReport:
    """Combined result of every required check for one implementation cycle."""

    checks: list[VerificationCheck] = field(default_factory=list)

    @property
    def available(self) -> bool:
        return all(
            check.status != "unavailable"
            for check in self.checks
            if check.required
        )

    @property
    def passed(self) -> Optional[bool]:
        required = [check for check in self.checks if check.required]
        if any(check.status == "failed" for check in required):
            return False
        if any(check.status == "unavailable" for check in required):
            return None
        return all(check.status in {"passed", "skipped"} for check in required)

    def feedback(self, *, limit: int = 3500) -> str:
        lines = [
            f"- {check.name}: {check.status} — {check.summary}"
            for check in self.checks
            if check.required and check.status in {"failed", "unavailable"}
        ]
        return "\n".join(lines)[:limit]

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "passed": self.passed,
            "checks": [check.to_dict() for check in self.checks],
        }


class Verifier(Protocol):
    def verify(self, root: Path, changed_files: Sequence[str], goal: str) -> VerificationReport: ...


class _HtmlAudit(HTMLParser):
    """Collect simple structural signals without pretending to be a browser."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_count = 0
        self.body_count = 0
        self.ids: set[str] = set()
        self.internal_targets: set[str] = set()
        self.duplicate_ids: set[str] = set()
        self.script_srcs: list[str] = []
        self.duplicate_scripts: set[str] = set()
        self.errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        name = tag.lower()
        if name == "html":
            self.html_count += 1
        elif name == "body":
            self.body_count += 1
        values = {key.lower(): value or "" for key, value in attrs}
        element_id = values.get("id", "")
        if element_id:
            if element_id in self.ids:
                self.duplicate_ids.add(element_id)
            self.ids.add(element_id)
        href = values.get("href", "").strip()
        if href.startswith("#") and len(href) > 1:
            self.internal_targets.add(unquote(href[1:]))
        if name == "script" and values.get("src"):
            source = values["src"].strip()
            if source in self.script_srcs:
                self.duplicate_scripts.add(source)
            self.script_srcs.append(source)


class WorkspaceVerifier:
    """Run built-in syntax, test-suite, HTML and optional browser smoke checks."""

    def __init__(self, *, timeout_s: int = 120, require_browser: bool = True) -> None:
        self.timeout_s = max(1, int(timeout_s))
        self.require_browser = bool(require_browser)

    def verify(self, root: Path, changed_files: Sequence[str], goal: str) -> VerificationReport:
        root = Path(root).resolve()
        checks: list[VerificationCheck] = []
        from gigaforge.runtime_dependencies import ensure_goal_support_packages

        ensure_goal_support_packages(auto_install=True)
        paths = self._changed_paths(root, changed_files)
        python_files = [path for path in paths if path.suffix.lower() == ".py" and path.is_file()]
        javascript_files = [
            path for path in paths if path.suffix.lower() in {".js", ".mjs", ".cjs"}
            and path.is_file()
        ]
        html_files = [path for path in paths if path.suffix.lower() in {".html", ".htm"} and path.is_file()]

        if not paths or not (python_files or javascript_files or html_files):
            checks.append(VerificationCheck(
                "executable scope", "passed",
                "no executable source files changed; runtime checks are not applicable",
            ))
            return VerificationReport(checks)

        if python_files:
            checks.append(self._command_check(
                "Python syntax", [sys.executable, "-m", "py_compile", *map(str, python_files)], root
            ))
            api_check = self._python_api_check(python_files, goal)
            if api_check is not None:
                checks.append(api_check)
            if self._has_python_tests(root):
                if importlib.util.find_spec("pytest") is None:
                    checks.append(VerificationCheck(
                        "Python test suite", "unavailable",
                        "pytest could not be provisioned automatically",
                    ))
                else:
                    checks.append(self._command_check(
                        "Python test suite",
                        [sys.executable, "-m", "pytest", "-q", "--tb=short"], root,
                    ))

        node = self._find_command("node")
        if javascript_files:
            if node:
                for path in javascript_files:
                    checks.append(self._command_check(
                        f"JavaScript syntax: {path.relative_to(root).as_posix()}",
                        [node, "--check", str(path)], root,
                    ))
            else:
                checks.extend(
                    self._tree_sitter_javascript_check(root, path) for path in javascript_files
                )

        if html_files:
            for path in html_files:
                checks.append(self._audit_html(root, path))
            if self.require_browser:
                entry = next(
                    (path for path in html_files if path.name.lower() == "index.html"),
                    html_files[0],
                )
                checks.append(self._browser_smoke(root, entry, goal))
            else:
                checks.append(VerificationCheck(
                    "browser smoke", "skipped",
                    "static-only verification was explicitly selected", required=False,
                ))

        return VerificationReport(checks)

    @staticmethod
    def _python_api_check(
        python_files: Sequence[Path], goal: str
    ) -> VerificationCheck | None:
        """Check explicitly requested public functions and duplicate definitions."""
        started = time.monotonic()
        required = list(dict.fromkeys(re.findall(
            r"\b(?:public\s+)?(?:function|method)\s+([A-Za-z_]\w*)\s*\(",
            goal,
            re.I,
        )))
        modules: dict[Path, tuple[str, list[str], dict[str, Any]]] = {}
        issues: list[str] = []
        for path in python_files:
            try:
                source = path.read_text(encoding="utf-8")
                tree = ast.parse(source, filename=str(path))
            except (OSError, UnicodeError, SyntaxError) as exc:
                issues.append(
                    f"{path.name}: Python API could not be inspected ({type(exc).__name__})"
                )
                continue
            definitions = [
                node for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            names = [node.name for node in definitions]
            modules[path] = (
                source,
                names,
                {node.name: node for node in definitions},
            )
            for name in sorted(set(names)):
                if not name.startswith("_") and names.count(name) > 1:
                    issues.append(
                        f"{path.name}: public function {name!r} is defined more than once"
                    )

        def tokens(name: str) -> set[str]:
            return {
                part.lower()
                for part in re.split(r"[^A-Za-z0-9]+|_", name)
                if part and part.lower() not in {"to", "from", "and"}
            }

        for name in required:
            present = {
                path: values[2][name]
                for path, values in modules.items()
                if name in values[2]
            }
            requested_tokens = tokens(name)
            scores: list[tuple[float, Path]] = []
            for path, (_source, names, _by_name) in modules.items():
                score = max(
                    (
                        len(requested_tokens & tokens(existing))
                        / max(1, len(requested_tokens | tokens(existing)))
                        for existing in names
                        if existing != name and not existing.startswith("_")
                    ),
                    default=0.0,
                )
                if score > 0:
                    scores.append((score, path))
            scores.sort(key=lambda item: (-item[0], item[1].as_posix()))
            owner = None
            if scores and scores[0][0] >= 0.5 and (
                len(scores) == 1 or scores[0][0] > scores[1][0]
            ):
                owner = scores[0][1]

            if owner is not None:
                if owner not in present:
                    issues.append(f"{owner.name}: requested function {name!r} is missing")
                misplaced = sorted(path.name for path in present if path != owner)
                if misplaced:
                    issues.append(
                        f"{name!r} belongs with the related API in {owner.name}, "
                        f"not {', '.join(misplaced)}"
                    )
            elif len(present) != 1:
                issues.append(
                    f"expected exactly one definition of requested function {name!r} "
                    f"across changed Python files, found {len(present)}"
                )

            strict_hms = name == "hms_to_seconds" and bool(re.search(
                r"\bstrict\b[\s\S]{0,40}\bHH:MM:SS\b|\bHH:MM:SS\b[\s\S]{0,40}\bstrict\b",
                goal,
                re.I,
            ))
            if strict_hms and present:
                source = modules[next(iter(present))][0]
                body = ast.get_source_segment(source, next(iter(present.values()))) or ""
                fixed_width = bool(
                    re.search(r"(?:\\d|\[0-9\])\{2\}", body)
                    or re.search(r"len\(\s*hms\s*\)\s*(?:!=|==)\s*8", body)
                    or re.search(r"len\(\s*part\s*\)\s*(?:!=|==)\s*2", body)
                )
                if not fixed_width:
                    issues.append(
                        "hms_to_seconds does not enforce two-digit HH:MM:SS fields"
                    )

        if not required and not any("defined more than once" in issue for issue in issues):
            return None
        return VerificationCheck(
            "Python API contract",
            "failed" if issues else "passed",
            "; ".join(issues) if issues else "requested public functions are present and unique",
            time.monotonic() - started,
        )

    @staticmethod
    def _changed_paths(root: Path, changed_files: Sequence[str]) -> list[Path]:
        paths: list[Path] = []
        for raw in changed_files:
            candidate = (root / str(raw)).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                continue
            paths.append(candidate)
        return paths

    def _command_check(self, name: str, argv: list[str], root: Path) -> VerificationCheck:
        started = time.monotonic()
        try:
            completed = subprocess.run(
                argv,
                cwd=root,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_s,
                check=False,
                shell=False,
            )
        except FileNotFoundError as exc:
            return VerificationCheck(name, "unavailable", _safe_excerpt(str(exc)), time.monotonic() - started)
        except subprocess.TimeoutExpired as exc:
            stdout = exc.stdout or ""
            stderr = exc.stderr or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode("utf-8", errors="replace")
            if isinstance(stderr, bytes):
                stderr = stderr.decode("utf-8", errors="replace")
            excerpt = _safe_excerpt(stdout + "\n" + stderr)
            return VerificationCheck(
                name, "failed", f"timed out after {self.timeout_s}s. {excerpt}".strip(),
                time.monotonic() - started,
            )
        except OSError as exc:
            return VerificationCheck(name, "unavailable", _safe_excerpt(str(exc)), time.monotonic() - started)

        elapsed = time.monotonic() - started
        if completed.returncode == 0:
            return VerificationCheck(name, "passed", "command exited with code 0", elapsed)
        if completed.returncode == 5 and "pytest" in argv:
            return VerificationCheck(name, "passed", "pytest found no tests to collect", elapsed)
        output = _safe_excerpt((completed.stdout or "") + "\n" + (completed.stderr or ""))
        return VerificationCheck(
            name, "failed", f"exit code {completed.returncode}: {output}".strip(), elapsed
        )

    def _audit_html(self, root: Path, path: Path) -> VerificationCheck:
        started = time.monotonic()
        try:
            parser = _HtmlAudit()
            parser.feed(path.read_text(encoding="utf-8", errors="replace"))
            parser.close()
        except Exception as exc:  # noqa: BLE001 - malformed HTML is an actionable check failure
            return VerificationCheck(
                f"HTML structure: {path.relative_to(root).as_posix()}", "failed",
                f"{type(exc).__name__}: {exc}", time.monotonic() - started,
            )

        issues: list[str] = []
        if parser.html_count > 1:
            issues.append(f"multiple <html> roots ({parser.html_count})")
        if parser.body_count > 1:
            issues.append(f"multiple <body> elements ({parser.body_count})")
        if parser.duplicate_ids:
            issues.append("duplicate id values: " + ", ".join(sorted(parser.duplicate_ids)[:8]))
        missing_targets = parser.internal_targets - parser.ids
        if missing_targets:
            issues.append(
                "internal links target missing ids: "
                + ", ".join(f"#{target}" for target in sorted(missing_targets)[:8])
            )
        if parser.duplicate_scripts:
            issues.append("scripts loaded more than once: " + ", ".join(sorted(parser.duplicate_scripts)[:5]))
        # Structural defects a browser shows but the tag counters above cannot
        # see: a stylesheet printed as prose in <body>, and a block emitted
        # twice.  Measured live: a page with 1956 characters of CSS in its body
        # and a doubled <section>/<footer> passed every check above.
        try:
            from gigaforge.harness.html_structure import audit_html_structure

            structure = audit_html_structure(path.read_text(encoding="utf-8", errors="replace"))
            issues.extend(structure.issues())
        except Exception as exc:  # noqa: BLE001 - a broken audit must not pass silently
            issues.append(f"structural audit could not run: {type(exc).__name__}: {exc}")
        missing: list[str] = []
        for source in parser.script_srcs:
            parts = urlsplit(source)
            if parts.scheme or source.startswith("//") or not parts.path:
                continue
            target = (
                root / parts.path.lstrip("/")
                if parts.path.startswith("/")
                else path.parent / parts.path
            ).resolve()
            try:
                target.relative_to(root)
            except ValueError:
                missing.append(f"{source} (outside project root)")
                continue
            if not target.is_file():
                missing.append(source)
        if missing:
            issues.append("missing local scripts: " + ", ".join(missing[:8]))
        name = f"HTML structure: {path.relative_to(root).as_posix()}"
        if issues:
            return VerificationCheck(name, "failed", "; ".join(issues), time.monotonic() - started)
        return VerificationCheck(
            name, "passed",
            f"{len(parser.ids)} unique ids; {len(parser.script_srcs)} local/external script references",
            time.monotonic() - started,
        )

    def _browser_smoke(self, root: Path, html_path: Path, goal: str = "") -> VerificationCheck:
        started = time.monotonic()
        from gigaforge.runtime_dependencies import ensure_browser_runtime

        runtime = ensure_browser_runtime(auto_install=True)
        if not runtime.available:
            return VerificationCheck(
                "browser runtime", "unavailable",
                "automatic Playwright/Chromium setup failed: " + runtime.detail,
                time.monotonic() - started,
            )
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            return VerificationCheck(
                "browser runtime", "unavailable",
                "Playwright is unavailable after automatic setup; restart the app to retry",
                time.monotonic() - started,
            )

        class QuietHandler(SimpleHTTPRequestHandler):
            def log_message(self, _format: str, *_args: Any) -> None:
                return

        server: Optional[ThreadingHTTPServer] = None
        browser: Any = None
        page_errors: list[str] = []
        console_errors: list[str] = []
        try:
            handler = lambda *args, **kwargs: QuietHandler(  # noqa: E731
                *args, directory=str(root), **kwargs
            )
            server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
            server.daemon_threads = True
            threading.Thread(target=server.serve_forever, daemon=True).start()
            relative = html_path.relative_to(root).as_posix()
            url = f"http://127.0.0.1:{server.server_port}/{quote(relative)}"
            with sync_playwright() as playwright:
                try:
                    browser = playwright.chromium.launch(headless=True)
                except Exception as exc:
                    return VerificationCheck(
                        "browser runtime", "unavailable",
                        "Chromium could not launch after automatic setup: "
                        + _safe_excerpt(str(exc), limit=350), time.monotonic() - started,
                    )
                page = browser.new_page()
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error" else None,
                )
                is_tetris = bool(re.search(r"\b(?:tetris|тетрис)\b", str(goal), re.I))
                if is_tetris:
                    page.add_init_script("""
                        window.__gigaforgeTimerTicks = 0;
                        const originalTimeout = window.setTimeout.bind(window);
                        window.setTimeout = (callback, delay, ...args) => originalTimeout(
                            (...inner) => {
                                if (Number(delay) >= 300) window.__gigaforgeTimerTicks++;
                                return callback(...inner);
                            }, delay, ...args
                        );
                        const originalInterval = window.setInterval.bind(window);
                        window.setInterval = (callback, delay, ...args) => originalInterval(
                            (...inner) => {
                                if (Number(delay) >= 300) window.__gigaforgeTimerTicks++;
                                return callback(...inner);
                            }, delay, ...args
                        );
                    """)
                response = page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_s * 1000)
                if response is None or response.status >= 400:
                    code = response.status if response is not None else "no response"
                    return VerificationCheck(
                        "browser runtime", "failed", f"page load returned {code}",
                        time.monotonic() - started,
                    )
                if is_tetris:
                    return self._tetris_browser_smoke(
                        page, html_path, relative, started, page_errors, console_errors
                    )
                # Start controls where available, then exercise common game/app
                # keys. This catches event-handler errors without assuming a DOM API.
                try:
                    page.get_by_role("button", name=re.compile(r"start|play|начать", re.I)).first.click(
                        timeout=500
                    )
                except Exception:  # no matching control is a normal page shape
                    pass
                for key in ("w", "a", "s", "d", "ArrowLeft", "ArrowRight", "Space", "Enter"):
                    try:
                        page.keyboard.press(key)
                    except Exception:
                        break
                page.wait_for_timeout(250)
                if page_errors or console_errors:
                    errors = [*_unique(page_errors), *_unique(console_errors)]
                    detail = " | ".join(_safe_excerpt(error, limit=350) for error in errors[:6])
                    return VerificationCheck(
                        "browser runtime", "failed", f"JavaScript runtime errors: {detail}",
                        time.monotonic() - started,
                    )
                return VerificationCheck(
                    "browser runtime", "passed",
                    f"loaded {relative} and exercised keyboard input; no page or console errors",
                    time.monotonic() - started,
                )
        except Exception as exc:  # noqa: BLE001 - surfaced as a failed runtime check
            return VerificationCheck(
                "browser runtime", "failed",
                f"{type(exc).__name__}: {_safe_excerpt(str(exc), limit=500)}",
                time.monotonic() - started,
            )
        finally:
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
            if server is not None:
                server.shutdown()
                server.server_close()

    def _tetris_browser_smoke(
        self,
        page: Any,
        html_path: Path,
        relative: str,
        started: float,
        page_errors: list[str],
        console_errors: list[str],
    ) -> VerificationCheck:
        """Exercise the requested Tetris contract instead of accepting page load alone."""
        issues: list[str] = []
        source = html_path.read_text(encoding="utf-8", errors="replace")
        scripts = "\n".join(page.locator("script").all_text_contents())
        handler_match = re.search(
            r"(?:addEventListener\s*\(\s*['\"]keydown['\"]|onkeydown\s*=)[\s\S]{0,1800}",
            scripts,
            re.I,
        )
        key_handler = handler_match.group(0).lower() if handler_match else ""
        if not key_handler:
            issues.append("no keyboard control handler is registered")
        key_patterns = {
            "A/left": r"(?:case\s*['\"]a['\"]|(?:key|code)\s*={2,3}\s*['\"](?:a|keya)['\"])",
            "D/right": r"(?:case\s*['\"]d['\"]|(?:key|code)\s*={2,3}\s*['\"](?:d|keyd)['\"])",
            "S/soft drop": r"(?:case\s*['\"]s['\"]|(?:key|code)\s*={2,3}\s*['\"](?:s|keys)['\"])",
            "W/rotate": r"(?:case\s*['\"]w['\"]|(?:key|code)\s*={2,3}\s*['\"](?:w|keyw)['\"])",
            "Space/hard drop": r"(?:case\s*['\"](?:space| )['\"]|code\s*={2,3}\s*['\"]space['\"])",
            "P/pause": r"(?:case\s*['\"]p['\"]|key\s*={2,3}\s*['\"]p['\"])",
            "R/restart": r"(?:case\s*['\"]r['\"]|key\s*={2,3}\s*['\"]r['\"])",
        }
        for label, pattern in key_patterns.items():
            if not re.search(pattern, key_handler, re.I):
                issues.append(f"keyboard map is missing {label}")

        has_viewport = page.locator('meta[name="viewport"]').count() > 0
        if not has_viewport:
            issues.append("mobile viewport metadata is missing")
        body_text = page.locator("body").inner_text(timeout=3000).lower()
        for label, pattern in (
            ("score", r"score|очки"),
            ("level", r"level|уровень"),
            ("next piece", r"next|следующ"),
            ("hold piece", r"hold|запасн|удерж"),
            ("best score", r"best|лучший"),
        ):
            if not re.search(pattern, body_text, re.I):
                issues.append(f"visible {label} indicator is missing")

        board_candidates = (
            "canvas", "[role='grid']", "#gameContainer", "#game-grid",
            "[data-testid*='board']", "[class*='board']",
        )
        board_selector = next(
            (selector for selector in board_candidates if page.locator(selector).count()), ""
        )
        if not board_selector:
            issues.append("playfield is missing")
        else:
            board = page.locator(board_selector).first
            board_metrics = board.evaluate("""element => ({
                width: Math.round(element.getBoundingClientRect().width),
                height: Math.round(element.getBoundingClientRect().height),
                cells: element.querySelectorAll('[role=gridcell], .grid-cell, .block').length,
                canvas: element.tagName.toLowerCase() === 'canvas'
            })""")
            if not board_metrics["canvas"] and board_metrics["cells"] < 200:
                issues.append(f"playfield exposes only {board_metrics['cells']} of 200 cells")
            if board_metrics["height"] > page.viewport_size["height"] * 1.25:
                issues.append("playfield is taller than the viewport and forces excessive scrolling")

        source_lower = source.lower()
        if not re.search(r"touch|data-control|aria-label", source_lower):
            issues.append("touch-friendly controls or accessible control labels are missing")
        if not re.search(r"localstorage", source_lower):
            issues.append("best score is not persisted in local storage")

        game_over_dialogs: list[str] = []

        def _accept_dialog(dialog: Any) -> None:
            game_over_dialogs.append(dialog.message)
            dialog.accept()

        page.on("dialog", _accept_dialog)
        try:
            visible_width = page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if not visible_width:
                issues.append("page has horizontal overflow at desktop width")
            page.set_viewport_size({"width": 390, "height": 844})
            page.wait_for_timeout(80)
            if not page.evaluate("document.documentElement.scrollWidth <= innerWidth"):
                issues.append("page has horizontal overflow at mobile width")
            page.set_viewport_size({"width": 1280, "height": 800})
            page.locator("body").click(position={"x": 8, "y": 8}, force=True)
            snapshot = lambda: page.evaluate("""selector => {
                const element = document.querySelector(selector);
                if (!element) return '';
                return element.tagName.toLowerCase() === 'canvas'
                    ? element.toDataURL() : element.outerHTML;
            }""", board_selector) if board_selector else ""
            for key in ("a", "d", "s"):
                before = snapshot()
                page.keyboard.press(key)
                page.wait_for_timeout(70)
                if snapshot() == before:
                    issues.append(f"{key.upper()} key produced no visible playfield change")
            if board_selector:
                before = snapshot()
                page.keyboard.press("Space")
                page.wait_for_timeout(90)
                if snapshot() == before:
                    issues.append("Space did not visibly hard-drop or lock the piece")
                for _ in range(36):
                    page.keyboard.press("Space")
                    page.wait_for_timeout(45)
                    game_text = page.locator("body").inner_text(timeout=1000).lower()
                    if game_over_dialogs or re.search(
                        r"game\s*over|игра\s+окончена|конец\s+игры", game_text, re.I
                    ):
                        break
                else:
                    issues.append("repeated hard drops never reached a visible game-over state")
                if page.get_by_role(
                    "button", name=re.compile(r"restart|new game|новая игра|перезапуск", re.I)
                ).count() == 0:
                    issues.append("restart control is missing after game over")
        except Exception as exc:  # noqa: BLE001 - browser action issues become verifier feedback
            issues.append("interactive browser check failed: " + _safe_excerpt(str(exc), limit=300))

        if page_errors or console_errors:
            errors = [*_unique(page_errors), *_unique(console_errors)]
            issues.append(
                "JavaScript errors: "
                + " | ".join(_safe_excerpt(error, limit=250) for error in errors[:4])
            )
        if issues:
            return VerificationCheck(
                "browser runtime", "failed",
                "Tetris acceptance checks failed: " + "; ".join(issues[:12]),
                time.monotonic() - started,
            )
        return VerificationCheck(
            "browser runtime", "passed",
            f"loaded {relative}; board, keyboard, score, mobile layout and touch controls passed",
            time.monotonic() - started,
        )

    @staticmethod
    def _find_command(name: str) -> Optional[str]:
        from shutil import which

        return which(name)

    @staticmethod
    def _tree_sitter_javascript_check(root: Path, path: Path) -> VerificationCheck:
        """Parse JavaScript without requiring a separate Node.js installation."""
        name = f"JavaScript syntax: {path.relative_to(root).as_posix()}"
        try:
            import tree_sitter_javascript
            from tree_sitter import Language, Parser

            parser = Parser(Language(tree_sitter_javascript.language()))
            tree = parser.parse(path.read_bytes())
        except ImportError as exc:
            return VerificationCheck(
                name, "unavailable",
                f"JavaScript parser is unavailable: {_safe_excerpt(str(exc), limit=250)}",
            )
        except Exception as exc:  # noqa: BLE001 - parser errors are surfaced as verifier results
            return VerificationCheck(
                name, "failed", f"{type(exc).__name__}: {_safe_excerpt(str(exc), limit=300)}",
            )
        if not tree.root_node.has_error:
            return VerificationCheck(name, "passed", "parsed with the bundled Tree-sitter grammar")
        nodes = [tree.root_node]
        while nodes:
            current = nodes.pop()
            if current.is_error or current.is_missing:
                return VerificationCheck(
                    name, "failed", f"syntax error at line {current.start_point.row + 1}"
                )
            nodes.extend(reversed(current.children))
        return VerificationCheck(name, "failed", "Tree-sitter reported a JavaScript syntax error")

    @staticmethod
    def _has_python_tests(root: Path) -> bool:
        for _current, dirs, files in os.walk(root):
            dirs[:] = [name for name in dirs if name not in _PRUNE_DIRS]
            if any(name in {"test", "tests"} for name in dirs):
                return True
            if any(name.startswith("test_") and name.endswith(".py") for name in files):
                return True
            if any(name.endswith("_test.py") for name in files):
                return True
        return False


def _safe_excerpt(value: str, *, limit: int = 900) -> str:
    text = str(value or "").replace("\x00", " ").strip()
    text = _SENSITIVE_OUTPUT.sub(r"\1=<redacted>", text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return " | ".join(lines[-8:])[:limit]


def _unique(values: Sequence[str]) -> list[str]:
    return list(dict.fromkeys(value.strip() for value in values if value.strip()))
