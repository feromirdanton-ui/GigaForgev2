"""Qt/QML bridge types and desktop font setup."""
from __future__ import annotations

import codecs
import difflib
import hashlib
import json
import logging
import os
import re
import stat
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .chat_history import RecentChatHistory
from .qml_support import (
    _MAX_ATTACHMENTS,
    _classify_workspace_intent,
    _compose_agent_profile_prompt,
    _compose_attachment_prompt,
    _consume_goal_command,
    _search_project_files,
    _write_chat_title,
)
from gigaforge.workspace_paths import (
    SENSITIVE_WORKSPACE_DIRECTORIES,
    is_sensitive_workspace_path,
)

log = logging.getLogger("gigaforge.desktop.qml")
_WINDOWS_ICON_FONT_AVAILABLE = False


def _memory_timestamp(value: Any) -> str:
    """Format stored UTC timestamps compactly in the user's local time zone."""
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone().strftime("%Y-%m-%d %H:%M")
    except (ValueError, OverflowError):
        return raw[:16].replace("T", " ")


def _load_windows_fonts(qt: tuple[Any, Any, Any, Any, Any, Any]) -> None:
    """Register installed Windows UI fonts for Qt Quick's private font database."""
    global _WINDOWS_ICON_FONT_AVAILABLE
    if os.name != "nt":
        return
    QGuiApplication = qt[5][0]
    if QGuiApplication.__module__.startswith("PySide6"):
        from PySide6.QtGui import QFontDatabase
    else:
        from PyQt6.QtGui import QFontDatabase
    font_root = Path(os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows") / "Fonts"
    for filename in ("segoeui.ttf", "consola.ttf", "segmdl2.ttf"):
        path = font_root / filename
        if path.is_file():
            font_id = QFontDatabase.addApplicationFont(str(path))
            if font_id < 0:
                log.warning("Qt Quick could not load installed font %s", path)
            elif filename == "segmdl2.ttf":
                _WINDOWS_ICON_FONT_AVAILABLE = True


def _make_bridge_types(qt: tuple[Any, Any, Any, Any, Any, Any]) -> type:
    QObject, Property, _QUrl, Signal, Slot, _apps = qt
    if QObject.__module__.startswith("PySide6"):
        from PySide6.QtCore import QProcess, QProcessEnvironment, QSettings, QTimer
        from PySide6.QtCore import QRegularExpression
        from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
        from PySide6.QtQuick import QQuickTextDocument
    else:
        from PyQt6.QtCore import QProcess, QProcessEnvironment, QSettings, QTimer
        from PyQt6.QtCore import QRegularExpression
        from PyQt6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat
        from PyQt6.QtQuick import QQuickTextDocument

    class WorkspaceSyntaxHighlighter(QSyntaxHighlighter):
        """Lightweight, native syntax colours for the project editor."""

        _KEYWORDS = {
            "python": "and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield match case",
            "javascript": "async await break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof var void while with yield",
            "typescript": "abstract any as async await boolean break case catch class const constructor continue debugger default delete do else enum export extends false finally for from function if implements import in infer instanceof interface is keyof let namespace never new null number object of package private protected public readonly return static string super switch symbol this throw true try type typeof undefined unique unknown var void while with yield",
            "qml": "alias as bool break case catch char class component continue default do else enum false finally for function if import in int is list namespace null on property readonly real required return signal string switch this throw true try typeof var void while",
            "rust": "as async await break const continue crate dyn else enum extern false fn for if impl in let loop match mod move mut pub ref return self Self static struct super trait true type unsafe use where while",
            "json": "false null true",
            "css": "important inherit initial revert unset",
            "html": "",
            "shell": "case do done elif else esac fi for function if in select then time until while",
            "yaml": "false no null true yes",
            "markdown": "",
        }
        _EXTENSIONS = {
            ".py": "python", ".pyw": "python", ".js": "javascript", ".jsx": "javascript",
            ".mjs": "javascript", ".cjs": "javascript", ".ts": "typescript", ".tsx": "typescript",
            ".qml": "qml", ".rs": "rust", ".json": "json", ".jsonc": "javascript",
            ".css": "css", ".scss": "css", ".html": "html", ".htm": "html", ".xml": "html",
            ".sh": "shell", ".bash": "shell", ".yml": "yaml", ".yaml": "yaml", ".md": "markdown",
        }
        _PALETTES = {
            "pearl": {"keyword": "#3868C8", "type": "#087D78", "function": "#8053B7", "number": "#BA641E", "string": "#27834E", "comment": "#82939D", "decorator": "#A04D8C", "property": "#2274A4"},
            "graphite": {"keyword": "#78AFFF", "type": "#5ADCC5", "function": "#D2A5FF", "number": "#FFC27A", "string": "#91DDA6", "comment": "#8295A5", "decorator": "#F19CDA", "property": "#83D4F4"},
            "verdant": {"keyword": "#73B7FF", "type": "#71E2C0", "function": "#D0AAFF", "number": "#F6C27E", "string": "#98DCA4", "comment": "#8BA99D", "decorator": "#E6A8D8", "property": "#8AD9ED"},
            "jubilee": {"keyword": "#75A5FF", "type": "#33F2D2", "function": "#A68BFF", "number": "#F1BD67", "string": "#72E8A5", "comment": "#7896A5", "decorator": "#C5B5FF", "property": "#92ADBC"},
        }

        def __init__(self, document: Any) -> None:
            super().__init__(document)
            self._language = ""
            self._theme = "pearl"
            self._formats: dict[str, QTextCharFormat] = {}
            self._rules: list[tuple[QRegularExpression, str, int]] = []
            self.set_style("", "pearl")

        def set_style(self, path: str, theme: str) -> None:
            language = self._EXTENSIONS.get(Path(str(path or "")).suffix.lower(), "")
            normalized_theme = theme if theme in self._PALETTES else "pearl"
            if language == self._language and normalized_theme == self._theme:
                return
            self._language = language
            self._theme = normalized_theme
            palette = self._PALETTES[normalized_theme]
            self._formats = {}
            for name, color in palette.items():
                char_format = QTextCharFormat()
                char_format.setForeground(QColor(color))
                if name in {"keyword", "function", "decorator"}:
                    char_format.setFontWeight(QFont.Weight.DemiBold)
                if name == "comment":
                    char_format.setFontItalic(True)
                self._formats[name] = char_format

            self._rules = []
            if language:
                keywords = self._KEYWORDS.get(language, "")
                if keywords:
                    self._rules.append((QRegularExpression(r"\b(?:" + "|".join(keywords.split()) + r")\b"), "keyword", 0))
                if language == "css":
                    self._rules.append((QRegularExpression(r"(?<=\{)\s*[A-Za-z_-][\w-]*(?=\s*:)"), "property", 0))
                if language == "html":
                    self._rules.append((QRegularExpression(r"</?([A-Za-z][\w:.-]*)"), "type", 0))
                    self._rules.append((QRegularExpression(r"\b([\w:-]+)(?=\s*=)"), "property", 0))
                self._rules.append((QRegularExpression(r"\b(?:def|class|function|fn|struct|enum|trait|interface|type)\s+([A-Za-z_$][\w$]*)"), "function", 1))
                self._rules.append((QRegularExpression(r"\b[A-Z][A-Za-z0-9_]*\b"), "type", 0))
                self._rules.append((QRegularExpression(r"\b(?:0[xX][0-9A-Fa-f_]+|\d[\d_]*(?:\.[\d_]*)?(?:[eE][+-]?\d+)?)\b"), "number", 0))
                self._rules.append((QRegularExpression(r"^\s*@[\w.]+"), "decorator", 0))
            self.rehighlight()

        def _apply_rule(self, text: str, expression: QRegularExpression, name: str, capture: int = 0) -> None:
            match = expression.globalMatch(text)
            while match.hasNext():
                item = match.next()
                start = item.capturedStart(capture)
                length = item.capturedLength(capture)
                if start >= 0 and length > 0:
                    self.setFormat(start, length, self._formats[name])

        def _qt_offset(self, text: str, index: int) -> int:
            # QTextDocument positions are UTF-16 code units, while Python indexes
            # Unicode code points. Keep comments/strings aligned after emoji too.
            return len(text[:index].encode("utf-16-le")) // 2

        def highlightBlock(self, text: str) -> None:  # noqa: N802 - Qt override
            if not self._language:
                return
            for expression, name, capture in self._rules:
                self._apply_rule(text, expression, name, capture)

            quote_format = self._formats["string"]
            comment_format = self._formats["comment"]
            python = self._language == "python"
            hash_comments = self._language in {"python", "shell", "yaml"}
            slash_comments = self._language in {"javascript", "typescript", "qml", "rust", "css", "html"}
            index = 0
            previous_state = self.previousBlockState()
            active_marker = {1: ("'''", quote_format), 2: ('"""', quote_format), 3: ("*/", comment_format)}.get(previous_state)
            if active_marker:
                marker, active_format = active_marker
                closing = text.find(marker)
                if closing < 0:
                    self.setFormat(0, self._qt_offset(text, len(text)), active_format)
                    self.setCurrentBlockState(previous_state)
                    return
                end = closing + len(marker)
                self.setFormat(0, self._qt_offset(text, end), active_format)
                index = end
            self.setCurrentBlockState(0)

            while index < len(text):
                if python and text.startswith("'''", index):
                    marker, state = "'''", 1
                    active_format = quote_format
                elif python and text.startswith('"""', index):
                    marker, state = '"""', 2
                    active_format = quote_format
                elif slash_comments and text.startswith("/*", index):
                    marker, state = "/*", 3
                    active_format = comment_format
                else:
                    marker = ""
                    state = 0
                    active_format = quote_format

                if marker:
                    closing_marker = marker if state in {1, 2} else "*/"
                    closing = text.find(closing_marker, index + len(marker))
                    if closing < 0:
                        self.setFormat(self._qt_offset(text, index), self._qt_offset(text, len(text)) - self._qt_offset(text, index), active_format)
                        self.setCurrentBlockState(state)
                        return
                    end = closing + len(closing_marker)
                    self.setFormat(self._qt_offset(text, index), self._qt_offset(text, end) - self._qt_offset(text, index), active_format)
                    index = end
                    continue

                if hash_comments and text[index] == "#":
                    self.setFormat(self._qt_offset(text, index), self._qt_offset(text, len(text)) - self._qt_offset(text, index), comment_format)
                    return
                if slash_comments and text.startswith("//", index):
                    self.setFormat(self._qt_offset(text, index), self._qt_offset(text, len(text)) - self._qt_offset(text, index), comment_format)
                    return
                if text[index] in {"'", '"', "`"}:
                    quote = text[index]
                    end = index + 1
                    while end < len(text):
                        if text[end] == "\\":
                            end += 2
                            continue
                        if text[end] == quote:
                            end += 1
                            break
                        end += 1
                    end = min(end, len(text))
                    start_qt = self._qt_offset(text, index)
                    self.setFormat(start_qt, self._qt_offset(text, end) - start_qt, quote_format)
                    index = end
                    continue
                index += 1

    class DashboardBridge(QObject):
        """Typed, thread-safe QML boundary around :class:`AppContext`."""

        stateChanged = Signal()
        runProgressChanged = Signal()
        agentNetworkPanelPositionChanged = Signal()
        agentNetworkPanelVisibilityChanged = Signal()
        eventsChanged = Signal()
        agentsChanged = Signal()
        chatSessionsChanged = Signal()
        filesChanged = Signal()
        editorChanged = Signal()
        exploreSearchFinished = Signal(int, object)
        terminalChanged = Signal()
        eventReceived = Signal(object)
        runFinished = Signal(object)
        approvalRequested = Signal(str)
        credentialSaved = Signal(object)
        credentialSaveFinished = Signal(object)
        goalRuntimeSetupFinished = Signal(bool, str)
        researchSearchFinished = Signal(str, object)
        modelCatalogFinished = Signal(object)

        def __init__(self, ctx: Any, *, startup_message: str = "", view: str | None = None,
                     offline: bool = False) -> None:
            super().__init__()
            self.ctx = ctx
            self._startup_message = startup_message
            self._start_page = self._page_name(view)
            self._force_offline = bool(offline)
            self._mode = "chat"
            self._events: list[dict[str, Any]] = []
            self._engines: dict[str, Any] = {}
            self._session_id = ""
            self._running = False
            self._closed = False
            self._status = "Готово к работе"
            self._goal_runtime_running = False
            self._goal_runtime_ready = bool(offline)
            self._language = str(QSettings().value("ui/language", "ru") or "ru")
            self._goal_runtime_status = (
                "Offline preview · установка runtime отключена"
                if offline else "Среда Goal ещё не проверена"
            )
            self._goal_runtime_thread: threading.Thread | None = None
            self._last_goal_id = ""
            self._last_goal_status = ""
            self._last_goal_prompt = ""
            self._last_goal_prompt_is_stored = False
            self._pending_goal_resume_id = ""
            self._goal_history: list[dict[str, Any]] = []
            self._approval_event: threading.Event | None = None
            self._approval_answer: bool | None = None
            self._lock = threading.RLock()
            self._memory_search_generation = 0
            self._memory_search_query = ""
            self._memory_search_status = "ready"
            self._memory_search_results: list[dict[str, Any]] = []
            self._memory_record_count = -1
            self._credential_status = ""
            self._credential_busy = False
            self._last_event: dict[str, Any] = {}
            self._agent_activity: dict[str, dict[str, str]] = {}
            self._agents: list[dict[str, Any]] = []
            self._files: list[dict[str, str]] = []
            self._attached_files: list[str] = []
            self._explore_query = ""
            self._explore_results: list[dict[str, Any]] = []
            self._explore_busy = False
            self._explore_generation = 0
            self._chat_sessions: list[dict[str, Any]] = []
            self._recent_chats = RecentChatHistory()
            self._recent_projects: list[str] = []
            self._research_topics: list[dict[str, Any]] = []
            self._research_library: list[dict[str, Any]] = []
            self.exploreSearchFinished.connect(self._accept_explore_results)
            self.researchSearchFinished.connect(self._accept_research_results)
            self._open_tabs: list[str] = []
            self._open_path = ""
            self._editor_contents = ""
            self._saved_editor_contents = ""
            self._original_editor_contents = ""
            self._editor_syntax_highlighter: Any = None
            self._opened_file_fingerprint = ""
            self._editor_has_utf8_bom = False
            self._terminal_output = ""
            self._terminal_decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
            self._terminal_marker = f"__GIGAFORGE_PROMPT_{uuid.uuid4().hex}__"
            self._terminal_prompt_buffer = ""
            self._terminal_ready = False
            self._terminal_busy = False
            self._terminal_pending_commands: list[str] = []
            self._terminal_shell_name = ""
            self._settings = QSettings()
            self._live_model_choices: list[str] = []
            self._cached_model_choices: list[str] = []
            self._model_catalog_source = "configured"
            self._model_catalog_error = ""
            self._model_catalog_busy = False
            self._model_catalog_generation = 0
            self._model_catalog_thread: threading.Thread | None = None
            self._saved_model_choice = ""
            self._load_initial_model_catalog()
            saved_model = str(self._settings.value("model/selected", "") or "").strip()
            if saved_model and self.activeProvider == "giga":
                try:
                    self.ctx.set_model(saved_model)
                    self._saved_model_choice = saved_model
                except Exception as exc:  # noqa: BLE001 - expose the active model when a saved choice is stale
                    log.warning("saved model %s could not be restored: %s", saved_model, exc)
                    self._settings.remove("model/selected")
            self._remember_project(self.projectPath)
            self._refresh_agents()
            self._refresh_chat_sessions()
            self._load_research_board()
            self._process = QProcess(self)
            self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
            self._process.started.connect(self._terminal_process_started)
            self._process.readyReadStandardOutput.connect(self._read_process_output)
            self._process.finished.connect(self._process_finished)
            self._process.errorOccurred.connect(self._process_error)
            # A full shell transition may change telemetry too. The reverse
            # isn't true: individual tool events shouldn't rebuild preference,
            # history, navigation and provider controls on the GUI thread.
            self.stateChanged.connect(self.runProgressChanged)
            self.eventReceived.connect(self._accept_event)
            self.runFinished.connect(self._finish_run)
            self.goalRuntimeSetupFinished.connect(self._finish_goal_runtime_setup)
            self.credentialSaveFinished.connect(self._finish_credentials)
            self.modelCatalogFinished.connect(self._finish_model_catalog)
            self._reload_transcript()
            self._restore_last_goal()

        @staticmethod
        def _page_name(view: str | None) -> str:
            aliases = {"forge": "forge", "chat": "forge", "workspace": "forge",
                       "explore": "explore", "orchestrate": "orchestrate", "files": "files",
                       "agents": "agents", "monitoring": "monitoring", "settings": "settings"}
            normalized = str(view or "").strip().lower()
            if not normalized:
                return "forge"
            return aliases.get(normalized, "overview")

        @Property(str, notify=stateChanged)
        def projectName(self) -> str:
            try:
                return Path(str(self.ctx.core_config.repo_root or ".")).resolve().name or "Проект"
            except Exception:  # noqa: BLE001
                return "Проект"

        @Property(str, notify=stateChanged)
        def projectPath(self) -> str:
            try:
                return str(Path(str(self.ctx.core_config.repo_root or ".")).resolve())
            except Exception:  # noqa: BLE001
                return "."

        @Property(str, notify=stateChanged)
        def startupMessage(self) -> str:
            return self._startup_message

        @Property(str, notify=stateChanged)
        def startPage(self) -> str:
            return self._start_page

        @Property(str, notify=stateChanged)
        def mode(self) -> str:
            return self._mode

        @Property(list, constant=True)
        def providerOptions(self) -> list[dict]:
            from .provider_setup import provider_options

            return provider_options()

        @Property(bool, constant=True)
        def offlinePreview(self) -> bool:
            return self._force_offline

        @Property(str, notify=stateChanged)
        def activeProvider(self) -> str:
            profile = getattr(self.ctx.runtime, "provider_profile", None)
            return str(getattr(profile, "provider", "giga"))

        @Property(str, notify=stateChanged)
        def providerLabel(self) -> str:
            profile = getattr(self.ctx.runtime, "provider_profile", None)
            if self.activeProvider == "custom":
                return "Custom" if self._language == "en" else "Свой сервер"
            return str(getattr(profile, "label", "GigaChat"))

        @Property(str, notify=stateChanged)
        def providerBaseUrl(self) -> str:
            if self.activeProvider == "giga":
                return self.credentialBaseUrl
            return str(getattr(self.ctx.runtime.provider_profile, "base_url", ""))

        @Slot(str, str, str, result=str)
        def providerIssue(self, provider: str, url: str, model: str) -> str:
            from .provider_setup import provider_issue

            return provider_issue(provider, url.strip(), model.strip())

        @Slot(str, str, str, result=str)
        def applyProvider(self, provider: str, url: str, model: str) -> str:
            """Explicit session-only switch. Never send a prompt or probe a URL."""
            if self._closed or self._running or self._credential_busy or self._model_catalog_busy:
                return "busy"
            issue = self.providerIssue(provider, url, model)
            if issue:
                return issue
            different_server = provider != self.activeProvider or (
                provider == "custom" and url.strip() != self.providerBaseUrl
            )
            if different_server and self._attached_files:
                return "draft"
            runtime = self.ctx.runtime
            if not callable(getattr(runtime, "configure_provider", None)):
                return "unavailable"
            if getattr(runtime, "has_active_work", False):
                return "busy"
            try:
                if provider == "giga":
                    self.ctx.configure_provider(provider)
                else:
                    # An HTTP loopback is always explicitly unauthenticated.
                    # HTTPS resolves the provider's own variable at the runtime
                    # boundary; the QML form cannot name an arbitrary secret.
                    self.ctx.configure_provider(
                        provider,
                        base_url=url.strip(),
                        model=model.strip(),
                        api_key="" if url.strip().lower().startswith("http://") else None,
                    )
            except Exception:
                # Validation/transport errors can contain private user input.
                return "failed"

            # Chat engines retain a client. Reusing the session ID would also
            # restore its messages into the next prompt on an unrelated server.
            if different_server:
                self._detach_transcript()
            else:
                self._engines.clear()
            self._model_catalog_generation += 1
            self._saved_model_choice = ""
            self._live_model_choices = []
            self._cached_model_choices = []
            self._model_catalog_source = "configured"
            self._model_catalog_error = ""
            self._credential_status = ""
            self._status = (
                "Новый чат · предыдущая история не передана" if different_server
                else "Провайдер выбран для сеанса · без проверки API"
            )
            self.stateChanged.emit()
            return ""

        @Property(str, notify=stateChanged)
        def modelName(self) -> str:
            if self.activeProvider != "giga":
                return str(getattr(self.ctx.runtime.provider_profile, "model", "") or "")
            try:
                return str(self.ctx.model or self.ctx.core_config.strong_model or "GigaChat")
            except Exception:  # noqa: BLE001
                return "GigaChat"

        @Property(list, notify=stateChanged)
        def modelChoices(self) -> list[str]:
            if self.activeProvider != "giga":
                return [self.modelName] if self.modelName else []
            choices: list[str] = []
            source = self._live_model_choices or self._cached_model_choices
            for value in source:
                name = str(value or "").strip()
                if name and name not in choices:
                    choices.append(name)
            config = getattr(self.ctx, "core_config", None)
            for key in ("default_model", "strong_model", "cheap_model"):
                name = str(getattr(config, key, "") or "").strip()
                if name and name not in choices:
                    choices.append(name)
            current = self.modelName
            if current and current not in choices:
                choices.insert(0, current)
            return choices

        @Property(bool, notify=stateChanged)
        def modelCatalogBusy(self) -> bool:
            return self._model_catalog_busy

        @Property(str, notify=stateChanged)
        def modelCatalogSource(self) -> str:
            return self._model_catalog_source

        @Property(str, notify=stateChanged)
        def modelCatalogError(self) -> str:
            return self._model_catalog_error

        @Property(list, notify=stateChanged)
        def attachments(self) -> list[dict[str, str]]:
            return [
                {"path": path, "name": Path(path).name}
                for path in self._attached_files
            ]

        def _agent_profiles(self) -> list[dict[str, Any]]:
            raw = self._settings.value("agents/profiles", "[]")
            try:
                profiles = json.loads(str(raw or "[]"))
            except (TypeError, ValueError):
                log.warning("saved agent profiles are invalid JSON")
                return []
            if not isinstance(profiles, list):
                log.warning("saved agent profiles must be a list")
                return []
            valid: list[dict[str, Any]] = []
            for profile in profiles:
                if not isinstance(profile, dict):
                    continue
                profile_id = str(profile.get("id") or "").strip()
                name = str(profile.get("name") or "").strip()
                if not profile_id or not name:
                    continue
                valid.append({
                    "id": profile_id,
                    "name": name,
                    "instructions": str(profile.get("instructions") or ""),
                    "useSubagents": bool(profile.get("useSubagents", False)),
                })
            return valid

        def _selected_agent_profile(self) -> dict[str, Any] | None:
            profile_id = str(self._settings.value("agents/activeProfile", "") or "")
            return next(
                (profile for profile in self._agent_profiles() if profile["id"] == profile_id),
                None,
            )

        def _save_agent_profiles(self, profiles: list[dict[str, Any]]) -> None:
            self._settings.setValue("agents/profiles", json.dumps(profiles, ensure_ascii=False))
            self._settings.sync()

        @Property(list, notify=stateChanged)
        def agentProfiles(self) -> list[dict[str, Any]]:
            return self._agent_profiles()

        @Property(str, notify=stateChanged)
        def activeAgentProfileId(self) -> str:
            profile = self._selected_agent_profile()
            return str(profile["id"]) if profile else ""

        @Slot(str)
        def setActiveAgentProfile(self, profile_id: str) -> None:
            if self._running:
                self._status = "Нельзя менять профиль во время выполнения задачи"
                self.stateChanged.emit()
                return
            normalized = str(profile_id or "").strip()
            if normalized and not any(
                profile["id"] == normalized for profile in self._agent_profiles()
            ):
                self._status = "Выбранный профиль агента не найден"
                self.stateChanged.emit()
                return
            self._settings.setValue("agents/activeProfile", normalized)
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(str, str, str, bool, result=bool)
        def saveAgentProfile(
            self, profile_id: str, name: str, instructions: str, use_subagents: bool
        ) -> bool:
            if self._running:
                self._status = "Нельзя менять профиль во время выполнения задачи"
                self.stateChanged.emit()
                return False
            normalized_name = str(name or "").strip()
            normalized_instructions = str(instructions or "").strip()
            if not normalized_name or len(normalized_name) > 60:
                self._status = "Имя профиля должно содержать от 1 до 60 символов"
                self.stateChanged.emit()
                return False
            if not normalized_instructions or len(normalized_instructions) > 4000:
                self._status = "Инструкции профиля должны содержать от 1 до 4000 символов"
                self.stateChanged.emit()
                return False
            profiles = self._agent_profiles()
            normalized_id = str(profile_id or "").strip()
            if not normalized_id:
                normalized_id = uuid.uuid4().hex
                profiles.append({
                    "id": normalized_id,
                    "name": normalized_name,
                    "instructions": normalized_instructions,
                    "useSubagents": bool(use_subagents),
                })
            else:
                for profile in profiles:
                    if profile["id"] == normalized_id:
                        profile.update(
                            name=normalized_name,
                            instructions=normalized_instructions,
                            useSubagents=bool(use_subagents),
                        )
                        break
                else:
                    self._status = "Редактируемый профиль агента не найден"
                    self.stateChanged.emit()
                    return False
            self._save_agent_profiles(profiles)
            self._settings.setValue("agents/activeProfile", normalized_id)
            self._settings.sync()
            self.stateChanged.emit()
            return True

        @Slot(str)
        def deleteAgentProfile(self, profile_id: str) -> None:
            if self._running:
                self._status = "Нельзя менять профиль во время выполнения задачи"
                self.stateChanged.emit()
                return
            normalized_id = str(profile_id or "").strip()
            profiles = self._agent_profiles()
            if not any(profile["id"] == normalized_id for profile in profiles):
                self._status = "Удаляемый профиль агента не найден"
                self.stateChanged.emit()
                return
            profiles = [profile for profile in profiles if profile["id"] != normalized_id]
            self._save_agent_profiles(profiles)
            if str(self._settings.value("agents/activeProfile", "") or "") == normalized_id:
                self._settings.setValue("agents/activeProfile", "")
            self._settings.sync()
            self.stateChanged.emit()

        def _load_initial_model_catalog(self) -> None:
            # The legacy catalog and saved choice belong to GigaChat only.
            if self.activeProvider != "giga":
                return
            runtime = getattr(self.ctx, "runtime", None)
            catalog = getattr(runtime, "catalog", None)
            models = [str(value).strip() for value in getattr(catalog, "models", []) or []]
            models = [name for name in models if name]
            source = str(getattr(catalog, "source", "configured") or "configured")
            self._model_catalog_source = source
            self._model_catalog_error = str(getattr(catalog, "error", "") or "")
            if source == "live":
                self._live_model_choices = models
                self._cached_model_choices = list(models)
                return
            self._cached_model_choices = models
            try:
                from gigaforge.core.models import catalog_path, load_catalog

                cached = load_catalog(catalog_path(self.ctx.core_config), ttl_s=1e9)
            except (OSError, TypeError, ValueError):
                cached = None
            if cached is not None and cached.models:
                self._cached_model_choices = list(cached.models)
                if source != "live":
                    self._model_catalog_source = "cache"
                    self._model_catalog_error = str(getattr(catalog, "error", "") or "")
                if getattr(runtime, "catalog", None) is None:
                    runtime.catalog = cached

        def _apply_model_catalog(self, catalog: Any) -> None:
            runtime = getattr(self.ctx, "runtime", None)
            models = list(dict.fromkeys(
                str(value).strip() for value in getattr(catalog, "models", []) or []
                if str(value).strip()
            ))
            source = str(getattr(catalog, "source", "configured") or "configured")
            error = str(getattr(catalog, "error", "") or "")
            if source == "live" and not models:
                error = error or "Provider API returned an empty model catalog"
            self._model_catalog_source = source
            self._model_catalog_error = error
            if runtime is not None:
                runtime.catalog = catalog
            self._live_model_choices = models if source == "live" else []
            if source != "live":
                self._cached_model_choices = models
            if source == "live" and models:
                self._cached_model_choices = list(models)
                try:
                    from gigaforge.core.models import apply_roles

                    runtime.update_core_config(
                        apply_roles(runtime.core_config, catalog.roles)
                    )
                except Exception as exc:  # noqa: BLE001 - model routing failures must be visible
                    self._model_catalog_error = (
                        f"Не удалось применить роли моделей: {type(exc).__name__}: {exc}"
                    )
                    log.warning("live model roles could not be applied", exc_info=True)

                if self._saved_model_choice and self._saved_model_choice not in models:
                    self._settings.remove("model/selected")
                    self._settings.sync()
                    self._saved_model_choice = ""
                    self._model_catalog_error = (
                        f"Сохранённая модель «{self.modelName}» отсутствует в API"
                    )
                if self._saved_model_choice:
                    try:
                        self.ctx.set_model(self._saved_model_choice)
                    except Exception as exc:  # noqa: BLE001 - preserve visible model choice failures
                        self._model_catalog_error = (
                            f"Не удалось восстановить модель {self._saved_model_choice}: "
                            f"{type(exc).__name__}: {exc}"
                        )
                        log.warning("saved live model could not be reapplied", exc_info=True)
                elif not self.modelName or self.modelName not in models:
                    roles = getattr(catalog, "roles", None)
                    fallback = str(getattr(roles, "strong", "") or "")
                    if fallback not in models:
                        fallback = models[0]
                    try:
                        self.ctx.set_model(fallback)
                    except Exception as exc:  # noqa: BLE001 - expose unusable catalog choices
                        self._model_catalog_error = (
                            f"Не удалось выбрать модель {fallback}: {type(exc).__name__}: {exc}"
                        )
                        log.warning("live model choice could not be applied", exc_info=True)
            elif models:
                self._cached_model_choices = models

        @Slot()
        def refreshModels(self) -> None:
            if self.activeProvider != "giga" or self._model_catalog_busy or self._credential_busy:
                return
            runtime = getattr(self.ctx, "runtime", None)
            client = getattr(runtime, "client", None)
            if self._force_offline:
                self._model_catalog_source = "configured"
                self._model_catalog_error = "Offline preview"
                self.stateChanged.emit()
                return
            if client is None:
                self._model_catalog_source = "configured"
                self._model_catalog_error = "API client is not available"
                self.stateChanged.emit()
                return

            self._model_catalog_busy = True
            self._model_catalog_error = ""
            self._model_catalog_generation += 1
            generation = self._model_catalog_generation
            self.stateChanged.emit()

            def load() -> None:
                try:
                    from gigaforge.core.models import catalog_path, fetch_models

                    catalog = fetch_models(
                        client,
                        path=catalog_path(self.ctx.core_config),
                        force=True,
                    )
                    result = {"catalog": catalog, "generation": generation}
                except Exception as exc:  # noqa: BLE001 - report refresh failures to the picker
                    result = {
                        "error": type(exc).__name__,
                        "generation": generation,
                    }
                self.modelCatalogFinished.emit(result)

            self._model_catalog_thread = threading.Thread(
                target=load,
                name="gigaforge-qml-model-catalog",
                daemon=True,
            )
            self._model_catalog_thread.start()

        @Slot(object)
        def _finish_model_catalog(self, result: Any) -> None:
            result = dict(result or {})
            if int(result.get("generation", -1)) != self._model_catalog_generation:
                return
            self._model_catalog_busy = False
            catalog = result.get("catalog")
            if catalog is not None:
                self._apply_model_catalog(catalog)
            else:
                self._model_catalog_error = str(result.get("error") or "Unknown model catalog error")
                self._live_model_choices = []
                self._model_catalog_source = (
                    "cache" if self._cached_model_choices else "configured"
                )
                log.warning("model catalog refresh failed: %s", self._model_catalog_error)
            self.stateChanged.emit()

        @Slot(str)
        def setModel(self, name: str) -> None:
            if self.activeProvider != "giga":
                return
            selected = str(name or "").strip()
            if self._running:
                self._status = "Дождитесь завершения активного запуска перед сменой модели"
                self.stateChanged.emit()
                return
            if selected not in self.modelChoices:
                self._status = f"Модель недоступна в текущем каталоге: {selected or '—'}"
                self.stateChanged.emit()
                return
            try:
                selected = self.ctx.set_model(selected)
                for engine in self._engines.values():
                    backend = getattr(engine, "backend", None)
                    update = getattr(backend, "set_model", None)
                    if callable(update):
                        update(selected)
                self._settings.setValue("model/selected", selected)
                self._settings.sync()
                self._saved_model_choice = selected
                self._status = f"Рабочая модель · {selected}"
            except Exception as exc:  # noqa: BLE001 - model selection errors must stay visible
                self._status = f"Не удалось сменить модель: {type(exc).__name__}: {exc}"
                log.warning("model selection failed for %s", selected, exc_info=True)
            self.stateChanged.emit()

        @Slot(str, result=str)
        def consumeGoalCommand(self, text: str) -> str:
            if self._running:
                return text
            remainder = _consume_goal_command(text)
            if remainder is None:
                return text
            self.setMode("goal")
            return remainder

        @Slot(str)
        def attachFile(self, value: str) -> None:
            raw = str(value or "").strip()
            local_path = _QUrl(raw).toLocalFile() if raw else ""
            candidate = Path(local_path or raw).expanduser()
            if candidate.is_symlink():
                self._status = "Символические ссылки нельзя прикрепить"
                self.stateChanged.emit()
                return
            if not candidate.is_file():
                self._status = f"Файл недоступен: {candidate.name or raw or '—'}"
                self.stateChanged.emit()
                return
            try:
                path = candidate.resolve(strict=True)
            except OSError as exc:
                self._status = f"Не удалось открыть вложение: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()
                return
            if is_sensitive_workspace_path(path.as_posix()):
                self._status = f"Файл с локальными секретами нельзя прикрепить: {path.name}"
                self.stateChanged.emit()
                return
            value = str(path)
            if value not in self._attached_files:
                if len(self._attached_files) >= _MAX_ATTACHMENTS:
                    self._status = f"Можно прикрепить не более {_MAX_ATTACHMENTS} файлов"
                    self.stateChanged.emit()
                    return
                self._attached_files.append(value)
            self._status = f"Файл прикреплён: {path.name}"
            self.stateChanged.emit()

        @Slot(str)
        def removeAttachment(self, path: str) -> None:
            selected = str(path or "")
            if selected in self._attached_files:
                self._attached_files.remove(selected)
                self._status = f"Вложение убрано: {Path(selected).name}"
                self.stateChanged.emit()

        @Property(list, notify=stateChanged)
        def recentProjects(self) -> list[dict[str, Any]]:
            current = os.path.normcase(self.projectPath)
            rows = []
            for raw in self._recent_projects:
                try:
                    path = Path(raw).resolve(strict=True)
                except OSError:
                    continue
                if not path.is_dir():
                    continue
                value = str(path)
                rows.append({
                    "name": path.name or value,
                    "path": value,
                    "active": os.path.normcase(value) == current,
                })
            return rows

        @Property(list, notify=chatSessionsChanged)
        def chatSessions(self) -> list[dict[str, Any]]:
            return [dict(row) for row in self._chat_sessions]

        @Property(str, notify=stateChanged)
        def activeSessionId(self) -> str:
            return self._session_id

        @Property(list, notify=stateChanged)
        def researchTopics(self) -> list[dict[str, Any]]:
            saved_paths = {str(row.get("path") or "") for row in self._research_library}
            return [
                {
                    **topic,
                    "results": [
                        {**row, "saved": str(row.get("path") or "") in saved_paths}
                        for row in topic.get("results", [])
                    ],
                }
                for topic in self._research_topics
            ]

        @Property(list, notify=stateChanged)
        def researchLibrary(self) -> list[dict[str, Any]]:
            return [dict(row) for row in self._research_library]

        @Property(bool, notify=stateChanged)
        def connected(self) -> bool:
            return not self._force_offline and bool(getattr(self.ctx, "can_run", False))

        @Property(str, notify=stateChanged)
        def connectionStatus(self) -> str:
            if self._force_offline:
                return "Offline preview"
            if self.connected:
                return self.providerLabel + (" · configured" if self._language == "en" else " · настроен")
            return "Not configured" if self._language == "en" else "Не настроено"

        @Property(bool, notify=stateChanged)
        def running(self) -> bool:
            return self._running

        @Property(str, notify=runProgressChanged)
        def statusText(self) -> str:
            if self._running:
                return self._status
            return self._credential_status or self._status

        @Property(bool, notify=stateChanged)
        def goalRuntimeReady(self) -> bool:
            return self._goal_runtime_ready

        @Property(bool, notify=stateChanged)
        def goalRuntimeRunning(self) -> bool:
            return self._goal_runtime_running

        @Property(str, notify=stateChanged)
        def goalRuntimeStatus(self) -> str:
            return self._goal_runtime_status

        @Property(int, notify=stateChanged)
        def goalMaxCycles(self) -> int:
            try:
                return max(1, min(20, int(self._settings.value("goal/maxCycles", 8))))
            except (TypeError, ValueError):
                return 8

        @Property(bool, notify=runProgressChanged)
        def canResumeGoal(self) -> bool:
            return bool(
                self.connected and not self._running
                and self._last_goal_id and self._last_goal_prompt
                and self._last_goal_status != "completed"
            )

        @Property(list, notify=stateChanged)
        def goalHistory(self) -> list[dict[str, Any]]:
            return list(self._goal_history)

        @Property(list, notify=stateChanged)
        def memorySearchResults(self) -> list[dict[str, Any]]:
            with self._lock:
                return [dict(row) for row in self._memory_search_results]

        @Property(str, notify=stateChanged)
        def memorySearchStatus(self) -> str:
            with self._lock:
                return self._memory_search_status

        @Property(str, notify=stateChanged)
        def memorySearchQuery(self) -> str:
            with self._lock:
                return self._memory_search_query

        @Property(int, notify=stateChanged)
        def memoryRecordCount(self) -> int:
            with self._lock:
                cached = self._memory_record_count
            if cached >= 0:
                return cached
            memory = getattr(getattr(self.ctx, "runtime", None), "memory", None)
            try:
                count = max(0, int(memory.count())) if memory is not None else 0
            except Exception:  # noqa: BLE001 - memory is an optional optimisation
                count = 0
            with self._lock:
                if self._memory_record_count < 0:
                    self._memory_record_count = count
                return self._memory_record_count

        @Property(bool, notify=stateChanged)
        def useSubagents(self) -> bool:
            profile = self._selected_agent_profile()
            if profile is not None and self._mode in {"agent", "goal"}:
                return bool(profile.get("useSubagents", False))
            key = "goal/useSubagents" if self._mode == "goal" else "agent/useSubagents"
            default = self._mode == "goal"
            raw = self._settings.value(key, default)
            if isinstance(raw, bool):
                return raw
            return str(raw).strip().lower() in {"1", "true", "yes", "on"}

        @Property(bool, notify=stateChanged)
        def credentialBusy(self) -> bool:
            return self._credential_busy

        @Property(str, notify=stateChanged)
        def approvalMode(self) -> str:
            return str(getattr(self.ctx, "approval_mode", "ask"))

        @Property(list, notify=agentsChanged)
        def agents(self) -> list[dict[str, Any]]:
            return [dict(row) for row in self._agents]

        def _clear_agent_activity(self) -> None:
            self._agent_activity.clear()
            self._refresh_agents()

        def _refresh_agents(self) -> None:
            """Only replace role delegates when their displayed data changes."""
            try:
                rows = self.ctx.agent_rows()
            except Exception:  # noqa: BLE001
                rows = []
            normalized = []
            catalog_names: set[str] = set()
            for row in rows:
                name = str(row.get("name") or row.get("id") or "agent")
                catalog_names.add(name)
                activity = self._agent_activity.get(name) or {}
                normalized.append({
                    "name": name,
                    "role": str(row.get("role") or row.get("description") or "Специалист"),
                    "roleRu": str(row.get("role_ru") or ""),
                    "group": str(row.get("group") or row.get("family") or "core"),
                    "stage": str(row.get("stage") or ""),
                    "status": activity.get("status", "В каталоге"),
                    "statusColor": activity.get("color", "#a9bac8"),
                })
            live_roles = [
                {
                    "name": name,
                    "role": "Субагент текущей задачи",
                    "group": "subagent",
                    "stage": "runtime",
                    "status": activity.get("status", "Работает"),
                    "statusColor": activity.get("color", "#3cb98f"),
                }
                for name, activity in self._agent_activity.items()
                if name not in catalog_names
            ]
            roles = live_roles + normalized
            if roles != self._agents:
                self._agents = roles
                self.agentsChanged.emit()

        @Property(list, notify=eventsChanged)
        def events(self) -> list[dict[str, Any]]:
            return list(self._events)

        @Property(list, notify=filesChanged)
        def files(self) -> list[dict[str, str]]:
            return list(self._files)

        @Property(list, notify=stateChanged)
        def exploreResults(self) -> list[dict[str, Any]]:
            return list(self._explore_results)

        @Property(bool, notify=stateChanged)
        def exploreSearchBusy(self) -> bool:
            return self._explore_busy

        @Property(str, notify=stateChanged)
        def exploreQuery(self) -> str:
            return self._explore_query

        @Property(str, notify=editorChanged)
        def openPath(self) -> str:
            return self._open_path

        @Property(str, notify=editorChanged)
        def editorContents(self) -> str:
            return self._editor_contents

        @Property(str, notify=editorChanged)
        def savedEditorContents(self) -> str:
            return self._saved_editor_contents

        @Property(list, notify=editorChanged)
        def openTabs(self) -> list[str]:
            return list(self._open_tabs)

        @Slot(QQuickTextDocument, str)
        def attachEditorSyntaxHighlighter(self, editor_document: Any, relative_path: str) -> None:
            """Attach/update syntax colours without changing the editable source text."""
            try:
                document = editor_document.textDocument()
                highlighter = self._editor_syntax_highlighter
                if highlighter is None or highlighter.document() != document:
                    highlighter = WorkspaceSyntaxHighlighter(document)
                    self._editor_syntax_highlighter = highlighter
                highlighter.set_style(relative_path, self.appearanceTheme)
            except Exception:  # noqa: BLE001 - syntax decoration must never block editing
                log.debug("Could not attach workspace syntax colours", exc_info=True)

        @Property(float, notify=stateChanged)
        def navigationPanelWidth(self) -> float:
            return self._read_layout_value("workspace/navigationPanelWidth", 244.0, 180.0, 340.0)

        @Property(float, notify=stateChanged)
        def contextPanelWidth(self) -> float:
            return self._read_layout_value("workspace/contextPanelWidth", 302.0, 240.0, 380.0)

        @Property(float, notify=stateChanged)
        def agentNetworkPanelWidth(self) -> float:
            return self._read_layout_value("workspace/agentNetworkPanelWidth", 480.0, 340.0, 760.0)

        @Property(bool, notify=agentNetworkPanelPositionChanged)
        def agentNetworkPanelOnLeft(self) -> bool:
            return bool(self._settings.value("workspace/agentNetworkPanelOnLeft", False, type=bool))

        @Property(bool, notify=agentNetworkPanelVisibilityChanged)
        def agentNetworkPanelVisible(self) -> bool:
            return bool(self._settings.value("workspace/agentNetworkPanelVisible", True, type=bool))

        @Property(bool, notify=stateChanged)
        def contextPanelVisible(self) -> bool:
            return bool(self._settings.value("workspace/contextPanelVisible", True, type=bool))

        @Property(bool, notify=stateChanged)
        def adaptiveWorkspaceEnabled(self) -> bool:
            return bool(self._settings.value("workspace/adaptiveEnabled", True, type=bool))

        @Slot(str, result=str)
        def classifyWorkspaceIntent(self, text: str) -> str:
            return _classify_workspace_intent(text)

        @Slot(bool)
        def setAdaptiveWorkspaceEnabled(self, enabled: bool) -> None:
            self._settings.setValue("workspace/adaptiveEnabled", bool(enabled))
            self._settings.sync()
            self.stateChanged.emit()

        @Property(float, notify=stateChanged)
        def filePaneWidth(self) -> float:
            return self._read_layout_value("workspace/filePaneWidth", 230.0, 160.0, 480.0)

        @Property(float, notify=stateChanged)
        def terminalSize(self) -> float:
            return self._read_layout_value("workspace/terminalSize", 230.0, 150.0, 720.0)

        @Property(bool, notify=stateChanged)
        def terminalSideBySide(self) -> bool:
            return bool(self._settings.value("workspace/terminalSideBySide", False, type=bool))

        @Property(bool, notify=stateChanged)
        def windowsIconFontAvailable(self) -> bool:
            return _WINDOWS_ICON_FONT_AVAILABLE

        @Property(str, notify=stateChanged)
        def iconFontFamily(self) -> str:
            return "Segoe MDL2 Assets" if _WINDOWS_ICON_FONT_AVAILABLE else "Segoe UI"

        @Property(str, notify=terminalChanged)
        def terminalOutput(self) -> str:
            return self._terminal_output

        def _read_layout_value(self, key: str, default: float,
                               minimum: float, maximum: float) -> float:
            try:
                value = float(self._settings.value(key, default))
            except (TypeError, ValueError):
                value = default
            return max(minimum, min(maximum, value))

        @Slot(float, float)
        def saveShellLayout(self, navigation_width: float, context_width: float) -> None:
            self._settings.setValue(
                "workspace/navigationPanelWidth",
                max(180.0, min(340.0, float(navigation_width))),
            )
            self._settings.setValue(
                "workspace/contextPanelWidth",
                max(240.0, min(380.0, float(context_width))),
            )
            self._settings.sync()

        @Slot(float)
        def saveAgentNetworkPanelWidth(self, width: float) -> None:
            self._settings.setValue(
                "workspace/agentNetworkPanelWidth",
                max(340.0, min(760.0, float(width))),
            )
            self._settings.sync()

        @Slot(result=bool)
        def toggleAgentNetworkPanelPosition(self) -> bool:
            return self.setAgentNetworkPanelPosition(not self.agentNetworkPanelOnLeft)

        @Slot(bool, result=bool)
        def setAgentNetworkPanelPosition(self, on_left: bool) -> bool:
            on_left = bool(on_left)
            if on_left == self.agentNetworkPanelOnLeft:
                return on_left
            self._settings.setValue("workspace/agentNetworkPanelOnLeft", on_left)
            self._settings.sync()
            self.agentNetworkPanelPositionChanged.emit()
            return on_left

        @Slot(bool, result=bool)
        def setAgentNetworkPanelVisible(self, visible: bool) -> bool:
            visible = bool(visible)
            if visible == self.agentNetworkPanelVisible:
                return visible
            self._settings.setValue("workspace/agentNetworkPanelVisible", visible)
            self._settings.sync()
            self.agentNetworkPanelVisibilityChanged.emit()
            return visible

        @Slot(bool)
        def setContextPanelVisible(self, visible: bool) -> None:
            self._settings.setValue("workspace/contextPanelVisible", bool(visible))
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(float, float)
        def saveWorkspaceLayout(self, file_width: float, terminal_size: float) -> None:
            self._settings.setValue(
                "workspace/filePaneWidth",
                max(160.0, min(480.0, float(file_width))),
            )
            self._settings.setValue(
                "workspace/terminalSize",
                max(150.0, min(720.0, float(terminal_size))),
            )
            self._settings.sync()

        @Property(list, notify=stateChanged)
        def floatingTerminalGeometry(self) -> list[float]:
            def optional_position(key: str) -> float:
                if not self._settings.contains(key):
                    return -1.0
                try:
                    return max(0.0, min(10000.0, float(self._settings.value(key))))
                except (TypeError, ValueError):
                    return -1.0

            return [
                optional_position("workspace/floatingTerminalX"),
                optional_position("workspace/floatingTerminalY"),
                self._read_layout_value("workspace/floatingTerminalWidth", 580.0, 370.0, 1500.0),
                self._read_layout_value("workspace/floatingTerminalHeight", 390.0, 270.0, 1000.0),
            ]

        @Slot(float, float, float, float)
        def saveFloatingTerminalGeometry(self, x: float, y: float,
                                        width: float, height: float) -> None:
            geometry = {
                "workspace/floatingTerminalX": max(0.0, min(10000.0, float(x))),
                "workspace/floatingTerminalY": max(44.0, min(10000.0, float(y))),
                "workspace/floatingTerminalWidth": max(370.0, min(1500.0, float(width))),
                "workspace/floatingTerminalHeight": max(270.0, min(1000.0, float(height))),
            }
            for key, value in geometry.items():
                self._settings.setValue(key, value)
            self._settings.sync()
            self.stateChanged.emit()

        @Property(list, notify=stateChanged)
        def floatingChatGeometry(self) -> list[float]:
            def optional_position(key: str) -> float:
                if not self._settings.contains(key):
                    return -1.0
                try:
                    return max(0.0, min(10000.0, float(self._settings.value(key))))
                except (TypeError, ValueError):
                    return -1.0

            return [
                optional_position("workspace/floatingChatX"),
                optional_position("workspace/floatingChatY"),
                self._read_layout_value("workspace/floatingChatWidth", 480.0, 350.0, 1500.0),
                self._read_layout_value("workspace/floatingChatHeight", 610.0, 300.0, 1000.0),
            ]

        @Slot(float, float, float, float)
        def saveFloatingChatGeometry(self, x: float, y: float,
                                     width: float, height: float) -> None:
            geometry = {
                "workspace/floatingChatX": max(0.0, min(10000.0, float(x))),
                "workspace/floatingChatY": max(44.0, min(10000.0, float(y))),
                "workspace/floatingChatWidth": max(350.0, min(1500.0, float(width))),
                "workspace/floatingChatHeight": max(300.0, min(1000.0, float(height))),
            }
            for key, value in geometry.items():
                self._settings.setValue(key, value)
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(bool)
        def setTerminalSideBySide(self, enabled: bool) -> None:
            self._settings.setValue("workspace/terminalSideBySide", bool(enabled))
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(str, str)
        def selectProjectFolder(self, folder_url: str, current_content: str) -> None:
            if self._closed or self._credential_busy:
                return
            if self._running or self.terminalBusy:
                self._status = "Завершите активную задачу и команду перед сменой проекта"
                self.stateChanged.emit()
                return
            if self._attached_files:
                self._status = "Уберите вложения перед сменой проекта"
                self.stateChanged.emit()
                return
            if self._open_path and str(current_content) != self._saved_editor_contents:
                self._status = "Сохраните текущий файл перед сменой проекта"
                self.stateChanged.emit()
                return
            try:
                if self.terminalRunning:
                    self._process.kill()
                    self._process.waitForFinished(1000)
                url = _QUrl(str(folder_url or ""))
                root = url.toLocalFile() if url.isLocalFile() else str(folder_url)
                selected = self.ctx.switch_workspace(root)
                self._remember_project(selected)
                self._settings.setValue("workspace/projectRoot", str(selected))
                self._settings.sync()
                self._engines.clear()
                self._session_id = ""
                self._attachment_tracker = None
                self._events = []
                self._last_event = {}
                self._clear_agent_activity()
                self._open_tabs = []
                self._open_path = ""
                self._editor_contents = ""
                self._saved_editor_contents = ""
                self._original_editor_contents = ""
                self._opened_file_fingerprint = ""
                self._editor_has_utf8_bom = False
                self._terminal_output = ""
                self._terminal_prompt_buffer = ""
                self._terminal_ready = False
                self._terminal_busy = False
                self._terminal_pending_commands.clear()
                self._status = f"Проект открыт · {Path(str(selected)).name}"
                self._last_goal_id = ""
                self._last_goal_status = ""
                self._last_goal_prompt = ""
                self._last_goal_prompt_is_stored = False
                self._pending_goal_resume_id = ""
                self._restore_last_goal()
                self._refresh_chat_sessions()
                self._load_research_board()
                self.editorChanged.emit()
                self.eventsChanged.emit()
                self.terminalChanged.emit()
                self.refreshFiles()
                self.stateChanged.emit()
            except Exception as exc:  # noqa: BLE001
                self._status = f"Не удалось открыть проект: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()

        @Slot(str, str)
        def openRecentProject(self, path: str, current_content: str) -> None:
            selected = str(path or "").strip()
            known = {os.path.normcase(item) for item in self._recent_projects}
            try:
                resolved = str(Path(selected).expanduser().resolve(strict=True))
            except OSError as exc:
                self._status = f"Папка проекта недоступна: {exc}"
                self.stateChanged.emit()
                return
            if os.path.normcase(resolved) not in known:
                self._status = "Папка отсутствует в недавних проектах"
                self.stateChanged.emit()
                return
            self.selectProjectFolder(_QUrl.fromLocalFile(resolved).toString(), current_content)

        def _refresh_chat_sessions(self) -> None:
            directory = Path(self.projectPath) / ".gigaforge" / "chat"
            # A broad state notification (including every incoming tool step)
            # must not reset the sidebar's ListView or destroy a rename editor.
            rows = self._recent_chats.rows(directory, self._session_id)
            if rows != self._chat_sessions:
                self._chat_sessions = rows
                self.chatSessionsChanged.emit()

        @Slot(str, str)
        def renameChatSession(self, session_id: str, title: str) -> None:
            if self._running:
                self._status = "Дождитесь завершения активного запуска перед переименованием чата"
                self.stateChanged.emit()
                return
            selected = str(session_id or "").strip()
            try:
                renamed = _write_chat_title(
                    Path(self.projectPath) / ".gigaforge" / "chat",
                    selected,
                    title,
                )
            except (OSError, ValueError) as exc:
                self._status = f"Не удалось переименовать чат: {exc}"
                log.warning("chat %s could not be renamed: %s", selected, exc)
                self.stateChanged.emit()
                return
            self._refresh_chat_sessions()
            self._status = f"Чат переименован: {renamed}"
            self.stateChanged.emit()

        @Slot(str)
        def openChatSession(self, session_id: str) -> None:
            if self._closed or self._credential_busy:
                return
            if self._running:
                self._status = "Дождитесь завершения активного запуска перед сменой чата"
                self.stateChanged.emit()
                return
            if self._attached_files:
                self._status = "Уберите вложения перед сменой чата"
                self.stateChanged.emit()
                return
            selected = str(session_id or "").strip()
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", selected):
                self._status = "Некорректный идентификатор чата"
                self.stateChanged.emit()
                return
            directory = Path(self.projectPath) / ".gigaforge" / "chat"
            path = directory / f"{selected}.jsonl"
            if path.is_symlink() or not path.is_file():
                self._status = "Чат больше не существует в этом проекте"
                self.stateChanged.emit()
                return
            try:
                from gigaforge.ui.chat import read_chat_events

                rows = read_chat_events(path, limit=250)
                self._events = [event.to_dict() for event in rows]
            except (OSError, UnicodeError, ValueError, TypeError) as exc:
                self._status = f"Не удалось открыть историю чата: {exc}"
                log.warning("chat history could not be opened from %s", path, exc_info=True)
                self.stateChanged.emit()
                return
            if selected != self._session_id:
                self._attachment_tracker = None
                self._pending_goal_resume_id = ""
            self._session_id = selected
            self._mode = "chat"
            self._engines.clear()
            self._clear_agent_activity()
            self._last_event = self._events[-1] if self._events else {}
            self._status = "История чата открыта"
            self._refresh_chat_sessions()
            self.eventsChanged.emit()
            self.stateChanged.emit()

        def _remember_project(self, root: str | Path) -> None:
            resolved = Path(root).expanduser().resolve()
            entries = [str(resolved)]
            raw = self._settings.value("workspace/recentProjects", [])
            if isinstance(raw, (str, bytes)):
                raw = [raw]
            for item in raw or []:
                value = str(item or "").strip()
                if not value:
                    continue
                try:
                    path = str(Path(value).expanduser().resolve(strict=True))
                except OSError:
                    continue
                if os.path.normcase(path) not in {os.path.normcase(entry) for entry in entries}:
                    entries.append(path)
                if len(entries) >= 12:
                    break
            self._recent_projects = entries
            self._settings.setValue("workspace/recentProjects", entries)
            self._settings.sync()

        @Property(bool, notify=terminalChanged)
        def terminalRunning(self) -> bool:
            return self._process.state() != QProcess.ProcessState.NotRunning

        @Property(bool, notify=terminalChanged)
        def terminalReady(self) -> bool:
            return self._terminal_ready and self.terminalRunning

        @Property(bool, notify=terminalChanged)
        def terminalBusy(self) -> bool:
            return self._terminal_busy

        @Property(str, notify=terminalChanged)
        def terminalShell(self) -> str:
            return self._terminal_shell_name

        @Property(str, notify=runProgressChanged)
        def lastGoal(self) -> str:
            try:
                return str((self.ctx.snapshot().get("run") or {}).get("goal") or "Пока нет активных задач")
            except Exception:  # noqa: BLE001
                return "Пока нет активных задач"

        @Property(str, notify=runProgressChanged)
        def lastRunStatus(self) -> str:
            try:
                status = str((self.ctx.snapshot().get("run") or {}).get("status") or "")
                return status or ("Выполняется" if self._running else "Ожидание")
            except Exception:  # noqa: BLE001
                return "Ожидание"

        @Property(int, notify=runProgressChanged)
        def progressPercent(self) -> int:
            try:
                if not self._running:
                    return int((self.ctx.snapshot().get("progress") or {}).get("percent") or 0)
                return max(0, min(100, int((self.ctx.snapshot().get("progress") or {}).get("percent") or 0)))
            except Exception:  # noqa: BLE001
                return 0

        @Property(str, notify=stateChanged)
        def language(self) -> str:
            return "en" if str(self._language).lower().startswith("en") else "ru"

        @Property(str, notify=stateChanged)
        def appearanceTheme(self) -> str:
            value = str(self._settings.value("ui/appearanceTheme", "jubilee") or "jubilee").strip().lower()
            if value == "system":
                return "pearl" if self._system_prefers_light() else "jubilee"
            value = {"light": "pearl", "dark": "verdant"}.get(value, value)
            return value if value in {"pearl", "graphite", "verdant", "jubilee"} else "jubilee"

        def _system_prefers_light(self) -> bool:
            try:
                app = _apps[0].instance()
                hints = app.styleHints() if app else None
                scheme = getattr(hints, "colorScheme", None)
                scheme = scheme() if callable(scheme) else scheme
                normalized = str(scheme).lower()
                if "dark" in normalized:
                    return False
                if "light" in normalized:
                    return True
                return bool(app.palette().window().color().lightnessF() >= 0.56)
            except Exception:  # noqa: BLE001 - use the pearl theme when Qt has no palette hint
                return True

        @Property(bool, notify=stateChanged)
        def isLightTheme(self) -> bool:
            return self.appearanceTheme == "pearl"

        @Property(str, notify=stateChanged)
        def density(self) -> str:
            value = str(self._settings.value("ui/density", "airy") or "airy").strip().lower()
            return value if value in {"airy", "compact"} else "airy"

        @Property(bool, notify=stateChanged)
        def motionEnabled(self) -> bool:
            return bool(self._settings.value("ui/motion", True, type=bool))

        @Slot(str)
        def setAppearanceTheme(self, mode: str) -> None:
            normalized = str(mode or "").strip().lower()
            normalized = {"light": "pearl", "dark": "verdant"}.get(normalized, normalized)
            if normalized not in {"pearl", "graphite", "verdant", "jubilee"}:
                return
            self._settings.setValue("ui/appearanceTheme", normalized)
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(str)
        def setDensity(self, density: str) -> None:
            normalized = str(density or "").strip().lower()
            if normalized not in {"airy", "compact"}:
                return
            self._settings.setValue("ui/density", normalized)
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(bool)
        def setMotionEnabled(self, enabled: bool) -> None:
            self._settings.setValue("ui/motion", bool(enabled))
            self._settings.sync()
            self.stateChanged.emit()

        @Property(list, notify=stateChanged)
        def dashboardPanelOrder(self) -> list[str]:
            default = ["task", "environments", "activity"]
            raw = self._settings.value("ui/dashboardPanelOrder", "")
            try:
                stored = json.loads(str(raw or ""))
            except (TypeError, ValueError):
                return default
            if not isinstance(stored, list):
                return default
            allowed = set(default)
            order = [item for item in stored if isinstance(item, str) and item in allowed]
            return order + [item for item in default if item not in order]

        @Slot(list)
        def setDashboardPanelOrder(self, order: list[Any]) -> None:
            default = ["task", "environments", "activity"]
            allowed = set(default)
            normalized: list[str] = []
            for item in order or []:
                value = str(item or "")
                if value in allowed and value not in normalized:
                    normalized.append(value)
            normalized.extend(item for item in default if item not in normalized)
            if normalized == self.dashboardPanelOrder:
                return
            self._settings.setValue("ui/dashboardPanelOrder", json.dumps(normalized))
            self._settings.sync()
            self.stateChanged.emit()

        @Slot()
        def resetDashboardPanelOrder(self) -> None:
            self._settings.remove("ui/dashboardPanelOrder")
            self._settings.sync()
            self.stateChanged.emit()

        @Slot()
        def refreshSystemAppearance(self) -> None:
            if str(self._settings.value("ui/appearanceTheme", "pearl") or "pearl").strip().lower() == "system":
                self.stateChanged.emit()

        @Slot(str, result=bool)
        def copyTranscriptText(self, text: str) -> bool:
            """Copy only the displayed plain text supplied by an explicit UI action."""
            if not text:
                return False
            try:
                clipboard = _apps[0].clipboard()
                if clipboard is None:
                    return False
                clipboard.setText(text)
                return True
            except (AttributeError, RuntimeError):
                return False

        @Slot(str)
        def setLanguage(self, code: str) -> None:
            value = "en" if str(code).lower().startswith("en") else "ru"
            if value == self._language:
                return
            self._language = value
            settings = QSettings()
            settings.setValue("ui/language", value)
            settings.sync()
            self.stateChanged.emit()

        @Property(list, notify=runProgressChanged)
        def lastSteps(self) -> list[dict[str, Any]]:
            """Node timeline of the last run: name, status and measured duration."""
            try:
                rows = self.ctx.snapshot().get("steps") or []
            except Exception:  # noqa: BLE001
                return []
            out: list[dict[str, Any]] = []
            for row in rows:
                if not isinstance(row, dict):
                    continue
                out.append({
                    "node": str(row.get("node") or ""),
                    "status": str(row.get("status") or ""),
                    "ms": int(row.get("duration_ms") or 0),
                    "attempts": int(row.get("attempts") or 1),
                })
            return out

        @Property(int, notify=runProgressChanged)
        def runTokenTotal(self) -> int:
            """Measured token usage from the newest persisted run."""
            try:
                kpis = self.ctx.snapshot().get("kpis") or {}
                tokens = kpis.get("tokens") or {}
                return max(0, int(tokens.get("total") or 0))
            except (AttributeError, TypeError, ValueError):
                return 0

        @Property(int, notify=stateChanged)
        def taskTokenBudget(self) -> int:
            """Configured per-task token cap; zero means unlimited."""
            settings = getattr(getattr(self.ctx, "runtime", None), "settings", None)
            try:
                return max(0, int(getattr(settings, "budget_task_cap", 0) or 0))
            except (TypeError, ValueError):
                log.warning("invalid task token budget in desktop settings")
                return 0

        @Property(str, notify=stateChanged)
        def credentialBaseUrl(self) -> str:
            return str(getattr(getattr(self.ctx.runtime, "settings", None), "base_url", "https://gigachat.devices.sberbank.ru/api/v1"))

        @Property(str, notify=stateChanged)
        def credentialOauthUrl(self) -> str:
            return str(getattr(getattr(self.ctx.runtime, "settings", None), "auth_url", "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"))

        @Property(str, notify=stateChanged)
        def credentialScope(self) -> str:
            return str(getattr(getattr(self.ctx.runtime, "settings", None), "scope", "GIGACHAT_API_PERS"))

        @Property(bool, notify=stateChanged)
        def verifyTls(self) -> bool:
            return bool(getattr(getattr(self.ctx.runtime, "settings", None), "verify_tls", False))

        @Property(bool, notify=stateChanged)
        def credentialConfigured(self) -> bool:
            return bool(getattr(getattr(self.ctx.runtime, "settings", None), "auth_key", ""))

        @Slot(str)
        def setMode(self, mode: str) -> None:
            normalized = str(mode or "").strip().lower()
            if normalized not in {"chat", "agent", "goal"} or self._running:
                return
            self._mode = normalized
            self._reload_transcript()
            self.stateChanged.emit()

        @Slot(int)
        def setGoalMaxCycles(self, cycles: int) -> None:
            if self._running:
                return
            value = max(1, min(20, int(cycles)))
            self._settings.setValue("goal/maxCycles", value)
            self._settings.sync()
            self.stateChanged.emit()

        @Slot(bool)
        def setUseSubagents(self, enabled: bool) -> None:
            if self._running:
                return
            profile = self._selected_agent_profile()
            if profile is not None and self._mode in {"agent", "goal"}:
                profiles = self._agent_profiles()
                for stored_profile in profiles:
                    if stored_profile["id"] == profile["id"]:
                        stored_profile["useSubagents"] = bool(enabled)
                        break
                self._save_agent_profiles(profiles)
                self.stateChanged.emit()
                return
            mode = "goal" if self._mode == "goal" else "agent"
            self._settings.setValue(f"{mode}/useSubagents", bool(enabled))
            self._settings.sync()
            self.stateChanged.emit()

        @Slot()
        def continueGoal(self) -> None:
            if not self.canResumeGoal or not self.goalRuntimeReady:
                return
            self.resumeGoal(self._last_goal_id)

        @Slot(str)
        def resumeGoal(self, goal_id: str) -> None:
            """Resume one saved, unfinished Goal from the selected project."""
            if self._running or not self.goalRuntimeReady:
                return
            try:
                from gigaforge.core.goal import GoalStore

                record = GoalStore(Path(self.projectPath)).load(str(goal_id or "").strip())
                status = str(record.get("status") or "unknown")
                prompt = str(record.get("goal") or "").strip()
                if status == "completed" or not prompt:
                    self._status = "Эта цель уже завершена или не содержит исходную задачу"
                    self.stateChanged.emit()
                    return
                self._last_goal_id = str(record["goal_id"])
                self._last_goal_status = status
                self._last_goal_prompt = prompt
                self._last_goal_prompt_is_stored = True
                self._pending_goal_resume_id = self._last_goal_id
                self._mode = "goal"
                self._settings.setValue("goal/lastGoalId", self._last_goal_id)
                self._settings.setValue("goal/lastGoalProject", self.projectPath)
                self._settings.sync()
                self.stateChanged.emit()
                self.submitPrompt(prompt)
            except Exception as exc:  # noqa: BLE001 - show a useful reason in the workspace
                self._status = f"Не удалось возобновить Goal: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()

        @Slot()
        def refreshGoalHistory(self) -> None:
            self._refresh_goal_history()
            self.stateChanged.emit()

        @Slot()
        def startGoalRuntimeSetup(self) -> None:
            if self._closed or self._goal_runtime_running or self._goal_runtime_ready:
                return
            if self._force_offline:
                self._goal_runtime_ready = True
                self._goal_runtime_status = "Offline preview · установка runtime отключена"
                self.stateChanged.emit()
                return
            self._goal_runtime_running = True
            self._goal_runtime_status = "Проверяю компоненты Goal и Chromium…"
            self.stateChanged.emit()

            def prepare() -> None:
                issues: list[str] = []
                try:
                    from gigaforge.runtime_dependencies import (
                        ensure_browser_runtime,
                        ensure_goal_support_packages,
                    )

                    issues.extend(ensure_goal_support_packages(auto_install=True, timeout_s=120))
                    browser = ensure_browser_runtime(auto_install=True, timeout_s=300)
                    if not browser.available:
                        issues.append(f"Browser: {browser.detail}")
                    ready = not issues
                    detail = (
                        "Среда Goal готова · тестовый runtime и Chromium проверены"
                        if ready else "Среда Goal требует внимания · " + " · ".join(issues)
                    )
                except Exception as exc:  # noqa: BLE001 - chat remains usable without Goal
                    ready = False
                    detail = f"Среда Goal требует внимания · {type(exc).__name__}: {exc}"
                try:
                    self.goalRuntimeSetupFinished.emit(ready, detail[:700])
                except RuntimeError:
                    log.debug("Goal runtime setup finished after the QML bridge was destroyed")

            self._goal_runtime_thread = threading.Thread(
                target=prepare, name="gigaforge-goal-runtime-setup", daemon=True
            )
            self._goal_runtime_thread.start()

        @Slot(bool, str)
        def _finish_goal_runtime_setup(self, ready: bool, detail: str) -> None:
            if self._closed:
                return
            self._goal_runtime_running = False
            self._goal_runtime_ready = bool(ready)
            self._goal_runtime_status = str(detail or "Среда Goal не готова")
            self.stateChanged.emit()

        @Slot(str)
        def setApprovalMode(self, mode: str) -> None:
            if self._running:
                self._status = "Завершите текущий запуск перед сменой режима подтверждений"
                self.stateChanged.emit()
                return
            try:
                self.ctx.set_approval_mode(mode)
                for engine in self._engines.values():
                    self._sync_approval(engine, str(getattr(engine, "_gigaforge_mode", "chat")))
                self._status = "Изменения будут применяться автоматически" if mode == "always_allow" else "Изменения требуют подтверждения"
            except Exception as exc:  # noqa: BLE001
                self._status = f"Не удалось сохранить режим: {type(exc).__name__}: {exc}"
            self.stateChanged.emit()

        @Slot()
        def refresh(self) -> None:
            try:
                self.ctx.snapshot()
            except Exception:  # noqa: BLE001
                pass
            self._refresh_agents()
            self.stateChanged.emit()

        @Slot()
        def refreshFiles(self) -> None:
            root = Path(self.projectPath).resolve()
            if is_sensitive_workspace_path(root.name):
                self._files = []
                self._status = "Папка проекта распознана как хранилище локальных секретов"
                self.filesChanged.emit()
                self.stateChanged.emit()
                return
            excluded = {".git", ".venv", "venv", "node_modules", "__pycache__",
                        ".pytest_cache", ".ruff_cache", ".mypy_cache", ".tox",
                        "dist", "build", ".gigaforge", *SENSITIVE_WORKSPACE_DIRECTORIES}
            rows: list[dict[str, Any]] = []
            try:
                for current, directories, names in os.walk(root):
                    directories[:] = sorted(
                        name for name in directories
                        if name.casefold() not in excluded
                        and not name.casefold().startswith((".pytest-run-", ".tmp-pytest-"))
                    )
                    base = Path(current)
                    for name in directories:
                        path = base / name
                        try:
                            if path.is_symlink():
                                continue
                            relative = path.relative_to(root).as_posix()
                            path.resolve().relative_to(root)
                            if is_sensitive_workspace_path(relative):
                                continue
                        except (OSError, ValueError):
                            continue
                        rows.append({
                            "path": relative,
                            "name": name,
                            "suffix": "",
                            "is_directory": True,
                        })
                    for name in sorted(names):
                        path = base / name
                        try:
                            if path.is_symlink():
                                continue
                            relative = path.relative_to(root).as_posix()
                            resolved_relative = path.resolve().relative_to(root).as_posix()
                            if (is_sensitive_workspace_path(relative)
                                    or is_sensitive_workspace_path(resolved_relative)):
                                continue
                            if path.stat().st_size > 2 * 1024 * 1024:
                                continue
                        except (OSError, ValueError):
                            continue
                        rows.append({"path": relative, "name": name,
                                     "suffix": path.suffix.lower(),
                                     "is_directory": False})
                        if len(rows) >= 1200:
                            break
                    if len(rows) >= 1200:
                        break
                self._files = rows
                self._status = f"Файлы проекта · {len(rows)} элементов"
            except OSError as exc:
                self._status = f"Не удалось прочитать проект: {exc}"
            self.filesChanged.emit()
            self.stateChanged.emit()

        @Slot(str)
        def searchProject(self, query: str) -> None:
            """Search visible UTF-8 project files off the GUI thread."""
            value = str(query or "").strip()[:160]
            self._explore_generation += 1
            generation = self._explore_generation
            self._explore_query = value
            self._explore_results = []
            if len(value) < 2:
                self._explore_busy = False
                self.stateChanged.emit()
                return
            self._explore_busy = True
            files = list(self._files)
            try:
                root = Path(self.projectPath).resolve()
            except OSError:
                self._explore_busy = False
                self.stateChanged.emit()
                return

            def search() -> None:
                hits = _search_project_files(
                    root, files, value, limit=100,
                    byte_limit=24 * 1024 * 1024,
                )
                try:
                    self.exploreSearchFinished.emit(generation, hits)
                except RuntimeError:  # the app may close while a background scan is finishing
                    pass

            threading.Thread(target=search, name="gigaforge-project-search", daemon=True).start()
            self.stateChanged.emit()

        @Slot(str)
        def searchMemory(self, query: str) -> None:
            """Search saved task outcomes without blocking the QML event loop."""
            value = " ".join(str(query or "").split())[:1000]
            with self._lock:
                self._memory_search_generation += 1
                generation = self._memory_search_generation
                self._memory_search_query = value
                self._memory_search_status = "searching" if value else "ready"
                self._memory_search_results = []
            self.stateChanged.emit()

            def search() -> None:
                rows: list[dict[str, Any]] = []
                status = "ready"
                count = 0
                memory = getattr(getattr(self.ctx, "runtime", None), "memory", None)
                if memory is None:
                    status = "unavailable"
                else:
                    try:
                        count = max(0, int(memory.count()))
                        if value:
                            for hit in memory.retrieve(value, k=12):
                                outcome = hit.outcome
                                raw_path = str(outcome.target_file or "").strip().replace("\\", "/")
                                parts = [part for part in raw_path.split("/") if part not in {"", "."}]
                                if (
                                    not parts
                                    or Path(raw_path).is_absolute()
                                    or any(part == ".." for part in parts)
                                    or ":" in parts[0]
                                    or is_sensitive_workspace_path("/".join(parts))
                                ):
                                    raw_path = ""
                                try:
                                    score = max(0.0, min(1.0, float(hit.score)))
                                except (TypeError, ValueError):
                                    score = 0.0
                                rows.append({
                                    "task": " ".join(str(outcome.task or "").split())[:480],
                                    "score": score,
                                    "success": bool(outcome.success),
                                    "tokens": max(0, int(outcome.tokens or 0)),
                                    "failed_step": " ".join(str(outcome.failed_step or "").split())[:120],
                                    "fixloop_iters": max(0, int(outcome.fixloop_iters or 0)),
                                    "target_file": raw_path[:320],
                                    "ts": _memory_timestamp(outcome.ts),
                                })
                            status = "found" if rows else ("no_matches" if count else "empty")
                        else:
                            status = "empty" if count == 0 else "ready"
                    except Exception as exc:  # noqa: BLE001 - memory is optional and fail-open
                        log.debug("episodic memory search failed: %s", exc)
                        rows = []
                        status = "error"

                with self._lock:
                    if generation != self._memory_search_generation or self._closed:
                        return
                    self._memory_search_results = rows
                    self._memory_search_status = status
                    self._memory_record_count = count
                try:
                    self.stateChanged.emit()
                except RuntimeError:  # the window may close while retrieval is finishing
                    pass

            threading.Thread(target=search, name="gigaforge-memory-search", daemon=True).start()

        @Slot(int, object)
        def _accept_explore_results(self, generation: int, results: Any) -> None:
            if int(generation) != self._explore_generation:
                return
            self._explore_results = list(results or [])
            self._explore_busy = False
            self.stateChanged.emit()

        def _research_board_path(self) -> Path:
            return Path(self.projectPath).resolve() / ".gigaforge" / "research.json"

        @staticmethod
        def _safe_research_path(value: Any) -> str:
            raw = str(value or "").strip().replace("\\", "/")[:512]
            candidate = Path(raw)
            parts = [part for part in raw.split("/") if part not in {"", "."}]
            if candidate.is_absolute() or not parts or any(part == ".." for part in parts):
                return ""
            relative = "/".join(parts)
            if is_sensitive_workspace_path(relative):
                return ""
            return relative

        def _load_research_board(self) -> None:
            self._research_topics = []
            self._research_library = []
            path = self._research_board_path()
            if path.is_symlink():
                log.warning("refusing to load a symlinked research board at %s", path)
                return
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return
            except (OSError, ValueError) as exc:
                log.warning("research board could not be loaded from %s: %s", path, exc)
                return
            if not isinstance(payload, dict):
                log.warning("research board at %s must contain a JSON object", path)
                return

            for raw in payload.get("topics") or []:
                if not isinstance(raw, dict):
                    continue
                query = str(raw.get("query") or "").strip()[:160]
                topic_id = re.sub(r"[^A-Za-z0-9_-]", "", str(raw.get("id") or ""))[:48]
                if not query or not topic_id:
                    continue
                results = []
                for item in raw.get("results") or []:
                    if not isinstance(item, dict):
                        continue
                    relative = self._safe_research_path(item.get("path"))
                    if not relative:
                        continue
                    related = [
                        path_value for path_value in (
                            self._safe_research_path(value)
                            for value in (item.get("related") or [])
                        ) if path_value
                    ][:12]
                    try:
                        line_number = max(0, int(item.get("line") or 0))
                    except (TypeError, ValueError):
                        line_number = 0
                    results.append({
                        "path": relative,
                        "name": str(item.get("name") or Path(relative).name)[:160],
                        "suffix": str(item.get("suffix") or Path(relative).suffix).lower()[:20],
                        "line": line_number,
                        "text": str(item.get("text") or "")[:240],
                        "related": list(dict.fromkeys(related)),
                    })
                state = str(raw.get("state") or "")
                if state == "searching":
                    state = "interrupted"
                elif state not in {"ready", "empty", "error", "interrupted"}:
                    state = "ready" if results else "empty"
                try:
                    created = float(raw.get("created") or 0)
                except (TypeError, ValueError):
                    created = 0.0
                self._research_topics.append({
                    "id": topic_id,
                    "query": query,
                    "created": created,
                    "state": state,
                    "error": str(raw.get("error") or "")[:300],
                    "results": results[:40],
                })
                if len(self._research_topics) >= 12:
                    break

            for raw in payload.get("library") or []:
                if not isinstance(raw, dict):
                    continue
                relative = self._safe_research_path(raw.get("path"))
                if not relative or any(row["path"] == relative for row in self._research_library):
                    continue
                related = [
                    path_value for path_value in (
                        self._safe_research_path(value)
                        for value in (raw.get("related") or [])
                    ) if path_value
                ][:12]
                try:
                    added = float(raw.get("added") or 0)
                except (TypeError, ValueError):
                    added = 0.0
                self._research_library.append({
                    "path": relative,
                    "name": str(raw.get("name") or Path(relative).name)[:160],
                    "note": str(raw.get("note") or "")[:500],
                    "added": added,
                    "related": list(dict.fromkeys(related)),
                })
                if len(self._research_library) >= 100:
                    break

        def _persist_research_board(self) -> bool:
            path = self._research_board_path()
            directory = path.parent
            temporary = directory / "research.tmp"
            try:
                if directory.is_symlink() or path.is_symlink() or temporary.is_symlink():
                    raise OSError("research storage must not be a symbolic link")
                directory.mkdir(parents=True, exist_ok=True)
                payload = {
                    "version": 1,
                    "topics": self._research_topics[:12],
                    "library": self._research_library[:100],
                }
                temporary.write_text(
                    json.dumps(payload, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                temporary.replace(path)
                return True
            except OSError as exc:
                self._status = f"Не удалось сохранить исследовательскую доску: {exc}"
                log.warning("research board could not be saved to %s", path, exc_info=True)
                return False

        @Slot(str, result=str)
        def startResearch(self, query: str) -> str:
            value = str(query or "").strip()[:160]
            if len(value) < 2:
                self._status = "Для исследования введите не менее двух символов"
                self.stateChanged.emit()
                return ""
            active = sum(row.get("state") == "searching" for row in self._research_topics)
            if active >= 4:
                self._status = "Уже выполняются четыре параллельных исследования"
                self.stateChanged.emit()
                return ""
            try:
                root = Path(self.projectPath).resolve(strict=True)
            except OSError as exc:
                self._status = f"Папка проекта недоступна для исследования: {exc}"
                self.stateChanged.emit()
                return ""

            topic_id = uuid.uuid4().hex[:12]
            topic = {
                "id": topic_id,
                "query": value,
                "created": time.time(),
                "state": "searching",
                "error": "",
                "results": [],
            }
            self._research_topics.insert(0, topic)
            self._research_topics = self._research_topics[:12]
            files = list(self._files)
            self._persist_research_board()
            self.stateChanged.emit()

            def search() -> None:
                try:
                    results = _search_project_files(
                        root, files, value, limit=32,
                        byte_limit=12 * 1024 * 1024,
                    )
                    payload = {"results": results}
                except Exception as exc:  # noqa: BLE001 - async research failures must be visible in the lane
                    log.warning("research scan failed for %s", topic_id, exc_info=True)
                    payload = {"error": f"{type(exc).__name__}: {exc}"}
                try:
                    self.researchSearchFinished.emit(topic_id, payload)
                except RuntimeError:
                    log.debug("research scan finished after the QML bridge was destroyed")

            threading.Thread(
                target=search,
                name=f"gigaforge-research-{topic_id}",
                daemon=True,
            ).start()
            return topic_id

        @Slot(str, object)
        def _accept_research_results(self, topic_id: str, payload: Any) -> None:
            topic = next((row for row in self._research_topics if row.get("id") == topic_id), None)
            if topic is None:
                return
            result = dict(payload or {})
            if result.get("error"):
                topic["state"] = "error"
                topic["error"] = str(result["error"])[:300]
                topic["results"] = []
            else:
                topic["results"] = list(result.get("results") or [])[:32]
                topic["state"] = "ready" if topic["results"] else "empty"
                topic["error"] = ""
            self._persist_research_board()
            self.stateChanged.emit()

        @Slot(str, str)
        def toggleResearchSource(self, topic_id: str, relative_path: str) -> None:
            relative = self._safe_research_path(relative_path)
            topic = next((row for row in self._research_topics if row.get("id") == topic_id), None)
            result = next(
                (row for row in (topic or {}).get("results", [])
                 if str(row.get("path") or "") == relative),
                None,
            )
            if not relative or topic is None or result is None:
                self._status = "Источник исследования недоступен"
                self.stateChanged.emit()
                return
            existing = next(
                (row for row in self._research_library if row["path"] == relative),
                None,
            )
            if existing is not None:
                self._research_library.remove(existing)
            else:
                if len(self._research_library) >= 100:
                    self._status = "Библиотека знаний заполнена (100 источников)"
                    self.stateChanged.emit()
                    return
                self._research_library.append({
                    "path": relative,
                    "name": Path(relative).name,
                    "note": "",
                    "added": time.time(),
                    "related": list(result.get("related") or []),
                })
            self._persist_research_board()
            self.stateChanged.emit()

        @Slot(str)
        def removeResearchSource(self, relative_path: str) -> None:
            relative = self._safe_research_path(relative_path)
            before = len(self._research_library)
            self._research_library = [
                row for row in self._research_library if row["path"] != relative
            ]
            if len(self._research_library) == before:
                self._status = "Источник не найден в библиотеке знаний"
                self.stateChanged.emit()
                return
            self._persist_research_board()
            self.stateChanged.emit()

        @Slot(str, str)
        def setResearchNote(self, relative_path: str, note: str) -> None:
            relative = self._safe_research_path(relative_path)
            entry = next(
                (row for row in self._research_library if row["path"] == relative),
                None,
            )
            if entry is None:
                self._status = "Сначала сохраните источник в библиотеку знаний"
                self.stateChanged.emit()
                return
            entry["note"] = str(note or "").strip()[:500]
            self._persist_research_board()
            self.stateChanged.emit()

        @Slot(str)
        def removeResearchTopic(self, topic_id: str) -> None:
            self._research_topics = [
                row for row in self._research_topics if row.get("id") != topic_id
            ]
            self._persist_research_board()
            self.stateChanged.emit()

        @Slot(str)
        def openFile(self, relative_path: str) -> None:
            self._open_file(relative_path, None)

        @Slot(str, str)
        def requestOpenFile(self, relative_path: str, current_content: str) -> None:
            self._open_file(relative_path, str(current_content))

        def _open_file(self, relative_path: str, current_content: str | None) -> None:
            try:
                if (current_content is not None and self._open_path
                        and current_content != self._saved_editor_contents):
                    raise ValueError("сначала сохраните текущий файл — в редакторе есть несохранённые изменения")
                target = self._workspace_path(relative_path)
                if not target.is_file():
                    raise ValueError("файл не найден в выбранном проекте")
                if target.stat().st_size > 2 * 1024 * 1024:
                    raise ValueError("редактор ограничивает размер файла 2 MiB")
                raw = target.read_bytes()
                if b"\x00" in raw:
                    raise ValueError("двоичные файлы нельзя редактировать как текст")
                try:
                    text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
                except UnicodeDecodeError as exc:
                    raise ValueError("файл не в UTF-8; редактор не будет менять его кодировку") from exc
                self._open_path = target.relative_to(Path(self.projectPath)).as_posix()
                if self._open_path not in self._open_tabs:
                    self._open_tabs.append(self._open_path)
                self._editor_contents = text
                self._saved_editor_contents = text
                self._original_editor_contents = text
                self._opened_file_fingerprint = hashlib.sha256(raw).hexdigest()
                self._editor_has_utf8_bom = raw.startswith(b"\xef\xbb\xbf")
                self._status = f"Открыт {self._open_path}"
                self.editorChanged.emit()
                self.stateChanged.emit()
            except Exception as exc:  # noqa: BLE001 - report path/file errors in the workspace
                self._status = f"Не удалось открыть файл: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()

        @Slot(str, str)
        def closeFileTab(self, relative_path: str, current_content: str) -> None:
            path = str(relative_path or "")
            if path not in self._open_tabs:
                return
            if path == self._open_path and str(current_content) != self._saved_editor_contents:
                self._status = "Сначала сохраните файл — в этой вкладке есть несохранённые изменения"
                self.stateChanged.emit()
                return
            index = self._open_tabs.index(path)
            self._open_tabs.remove(path)
            if path == self._open_path:
                self._open_path = ""
                self._editor_contents = ""
                self._saved_editor_contents = ""
                self._original_editor_contents = ""
                self._opened_file_fingerprint = ""
                self._editor_has_utf8_bom = False
                if self._open_tabs:
                    next_path = self._open_tabs[min(index, len(self._open_tabs) - 1)]
                    self._open_file(next_path, None)
                else:
                    self._status = "Все вкладки закрыты"
                    self.editorChanged.emit()
            else:
                self.editorChanged.emit()
            self.stateChanged.emit()

        @Slot(str, result=str)
        def editorDiff(self, current_content: str) -> str:
            """Show line changes in this file since it was opened in the editor."""
            if not self._open_path:
                return "Выберите файл проекта, чтобы посмотреть изменения."
            before = self._original_editor_contents.splitlines(keepends=True)
            current = str(current_content or "").replace("\r\n", "\n").replace("\r", "\n")
            after = current.splitlines(keepends=True)
            diff = "".join(difflib.unified_diff(
                before,
                after,
                fromfile=f"a/{self._open_path}",
                tofile=f"b/{self._open_path}",
                n=3,
            ))
            if not diff:
                return "Изменений с момента открытия файла нет."
            limit = 200_000
            if len(diff) > limit:
                diff = diff[:limit] + "\n… diff обрезан после 200 000 символов."
            return diff

        @Slot(str)
        def saveFile(self, content: str) -> None:
            try:
                if not self._open_path:
                    raise ValueError("сначала выберите файл проекта")
                target = self._workspace_path(self._open_path)
                if not target.is_file():
                    raise ValueError("открытый файл больше не существует")
                if len(str(content).encode("utf-8")) > 2 * 1024 * 1024:
                    raise ValueError("размер файла превышает лимит редактора 2 MiB")
                original = target.read_bytes()
                if hashlib.sha256(original).hexdigest() != self._opened_file_fingerprint:
                    raise ValueError("файл изменился на диске после открытия; откройте его заново перед сохранением")
                newline = self._dominant_newline(original)
                normalized = str(content).replace("\r\n", "\n").replace("\r", "\n")
                encoded = normalized.replace("\n", newline).encode("utf-8")
                if self._editor_has_utf8_bom:
                    encoded = b"\xef\xbb\xbf" + encoded
                original_mode = stat.S_IMODE(target.stat().st_mode)
                descriptor, temporary_name = tempfile.mkstemp(
                    prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
                )
                temporary = Path(temporary_name)
                try:
                    with os.fdopen(descriptor, "wb") as stream:
                        stream.write(encoded)
                        stream.flush()
                        os.fsync(stream.fileno())
                    if os.name != "nt":
                        os.chmod(temporary, original_mode)
                    os.replace(temporary, target)
                finally:
                    temporary.unlink(missing_ok=True)
                self._editor_contents = str(content)
                self._saved_editor_contents = str(content)
                self._opened_file_fingerprint = hashlib.sha256(encoded).hexdigest()
                self._status = f"Сохранено · {self._open_path}"
                self.editorChanged.emit()
                self.stateChanged.emit()
                self.refreshFiles()
            except Exception as exc:  # noqa: BLE001
                self._status = f"Не удалось сохранить файл: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()

        @Slot(str)
        def createFile(self, relative_path: str) -> None:
            self._create_file(relative_path, None)

        @Slot(str, str)
        def requestCreateFile(self, relative_path: str, current_content: str) -> None:
            self._create_file(relative_path, str(current_content))

        def _create_file(self, relative_path: str, current_content: str | None) -> None:
            try:
                if (current_content is not None and self._open_path
                        and current_content != self._saved_editor_contents):
                    raise ValueError("сначала сохраните текущий файл — в редакторе есть несохранённые изменения")
                target = self._workspace_path(relative_path)
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("x", encoding="utf-8", newline="\n"):
                    pass
                self.refreshFiles()
                self._open_file(target.relative_to(Path(self.projectPath)).as_posix(), current_content)
            except Exception as exc:  # noqa: BLE001
                self._status = f"Не удалось создать файл: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()

        @staticmethod
        def _dominant_newline(raw: bytes) -> str:
            crlf = raw.count(b"\r\n")
            bare_lf = raw.count(b"\n") - crlf
            bare_cr = raw.count(b"\r") - crlf
            candidates = ((crlf, "\r\n"), (bare_lf, "\n"), (bare_cr, "\r"))
            return max(candidates, key=lambda item: item[0])[1] if max(
                crlf, bare_lf, bare_cr
            ) else "\n"

        def _workspace_path(self, relative_path: str) -> Path:
            root = Path(self.projectPath).resolve()
            raw = str(relative_path or "").strip().replace("\\", "/")
            candidate = Path(raw)
            if not raw or candidate.is_absolute() or ":" in raw:
                raise ValueError("укажите относительный путь внутри проекта")
            if ".." in candidate.parts:
                raise ValueError("переходы за пределы проекта запрещены")
            target = (root / candidate).resolve()
            try:
                resolved_relative = target.relative_to(root).as_posix()
            except ValueError as exc:
                raise ValueError("путь выходит за пределы выбранного проекта") from exc
            if (is_sensitive_workspace_path(root.name)
                    or is_sensitive_workspace_path(raw)
                    or is_sensitive_workspace_path(resolved_relative)):
                raise ValueError("файлы с локальными секретами закрыты в рабочем пространстве")
            return target

        @Slot(str)
        def runCommand(self, command: str) -> None:
            value = str(command or "").replace("\r", "").replace("\n", "")
            if self._running:
                return
            if self.terminalBusy:
                self._write_terminal_input(value)
                return
            value = value.strip()
            if not value:
                return
            if not self.terminalReady:
                self._terminal_pending_commands.append(value)
                if not self.terminalRunning:
                    self._start_terminal_shell()
                return
            self._send_terminal_command(value)

        def _start_terminal_shell(self) -> None:
            if self.terminalRunning:
                return
            self._terminal_ready = False
            self._terminal_busy = False
            self._terminal_prompt_buffer = ""
            self._terminal_decoder.reset()
            environment = QProcessEnvironment.systemEnvironment()
            environment.insert("PYTHONUTF8", "1")
            environment.insert("PYTHONIOENCODING", "utf-8")

            if os.name == "nt":
                program = os.environ.get("COMSPEC") or "cmd.exe"
                arguments = ["/d", "/q", "/k", "chcp 65001>nul"]
                environment.insert("PROMPT", self._terminal_marker)
                self._terminal_shell_name = Path(program).name
            else:
                configured = str(environment.value("SHELL") or "")
                program = configured if configured and Path(configured).is_file() else "/bin/sh"
                shell_name = Path(program).name.lower()
                self._terminal_shell_name = Path(program).name
                if shell_name == "bash":
                    arguments = ["--noprofile", "--norc", "-i"]
                elif shell_name == "zsh":
                    arguments = ["-f", "-i"]
                elif shell_name == "fish":
                    prompt_function = (
                        "function fish_prompt; printf '%s' '" + self._terminal_marker + "'; end"
                    )
                    arguments = ["--no-config", "-i", "-C", prompt_function]
                else:
                    arguments = ["-i"]
                environment.insert("PS1", self._terminal_marker)

            self._process.setProcessEnvironment(environment)
            self._process.setWorkingDirectory(self.projectPath)
            self._terminal_output = (self._terminal_output + f"\n[{self._terminal_shell_name} · {self.projectPath}]\n")[-400000:]
            self._status = f"Запуск оболочки · {self._terminal_shell_name}"
            self._process.start(program, arguments)
            self.terminalChanged.emit()
            self.stateChanged.emit()

        @Slot()
        def _terminal_process_started(self) -> None:
            self._status = f"Оболочка запущена · {self._terminal_shell_name}"
            self.terminalChanged.emit()
            self.stateChanged.emit()

        def _send_terminal_command(self, command: str) -> None:
            if not self.terminalReady or self._terminal_busy:
                return
            self._terminal_output = (self._terminal_output + f"\n$ {command}\n")[-400000:]
            self._terminal_busy = True
            self._status = "Терминал выполняет команду"
            self._write_terminal_input(command)
            self.terminalChanged.emit()
            self.stateChanged.emit()

        def _write_terminal_input(self, value: str) -> None:
            if not self.terminalRunning:
                return
            line_ending = "\r\n" if os.name == "nt" else "\n"
            self._process.write((value + line_ending).encode("utf-8"))

        def _append_terminal_output(self, text: str) -> None:
            if text:
                self._terminal_output = (self._terminal_output + text)[-400000:]

        def _consume_terminal_text(self, text: str) -> None:
            self._terminal_prompt_buffer += text
            marker = self._terminal_marker
            changed = False
            while True:
                marker_at = self._terminal_prompt_buffer.find(marker)
                if marker_at < 0:
                    break
                before = self._terminal_prompt_buffer[:marker_at]
                self._append_terminal_output(before)
                self._terminal_prompt_buffer = self._terminal_prompt_buffer[marker_at + len(marker):]
                self._terminal_ready = True
                self._terminal_busy = False
                self._status = f"Оболочка готова · {self._terminal_shell_name}"
                changed = True
                if self._terminal_pending_commands:
                    next_command = self._terminal_pending_commands.pop(0)
                    self._send_terminal_command(next_command)
                    changed = True

            # Keep a possible split prompt marker out of the visible terminal output.
            hold = 0
            maximum = min(len(self._terminal_prompt_buffer), len(marker) - 1)
            for size in range(maximum, 0, -1):
                if self._terminal_prompt_buffer.endswith(marker[:size]):
                    hold = size
                    break
            visible_length = len(self._terminal_prompt_buffer) - hold
            if visible_length:
                self._append_terminal_output(self._terminal_prompt_buffer[:visible_length])
                self._terminal_prompt_buffer = self._terminal_prompt_buffer[visible_length:]
                changed = True
            if changed:
                self.terminalChanged.emit()
                self.stateChanged.emit()

        @Slot()
        def stopCommand(self) -> None:
            if self.terminalRunning:
                self._terminal_pending_commands.clear()
                if not self._terminal_busy:
                    self._write_terminal_input("exit")
                    self._status = "Закрытие оболочки"
                    self.terminalChanged.emit()
                    self.stateChanged.emit()
                    return
                self._status = "Остановка команды и оболочки"
                if os.name == "nt" and self._process.processId():
                    QProcess.startDetached(
                        "taskkill.exe",
                        ["/PID", str(int(self._process.processId())), "/T", "/F"],
                    )
                else:
                    self._process.terminate()
                QTimer.singleShot(700, self._kill_process_if_running)
                self.terminalChanged.emit()
                self.stateChanged.emit()

        def _kill_process_if_running(self) -> None:
            if self.terminalRunning:
                self._process.kill()

        @Slot()
        def _read_process_output(self) -> None:
            raw = bytes(self._process.readAllStandardOutput())
            if raw:
                decoded = self._terminal_decoder.decode(raw, final=False)
                if decoded:
                    self._consume_terminal_text(decoded)

        @Slot(int, QProcess.ExitStatus)
        def _process_finished(self, exit_code: int, _exit_status: Any) -> None:
            self._read_process_output()
            remaining = self._terminal_decoder.decode(b"", final=True)
            if remaining:
                self._terminal_prompt_buffer += remaining
            self._append_terminal_output(self._terminal_prompt_buffer)
            self._terminal_prompt_buffer = ""
            self._terminal_decoder.reset()
            self._terminal_ready = False
            self._terminal_busy = False
            self._terminal_pending_commands.clear()
            self._append_terminal_output(f"\n[оболочка завершена · код {exit_code}]\n")
            self._status = f"Оболочка завершена · код {exit_code}"
            self.terminalChanged.emit()
            self.stateChanged.emit()

        @Slot(QProcess.ProcessError)
        def _process_error(self, error: Any) -> None:
            self._terminal_ready = False
            self._terminal_busy = False
            self._terminal_pending_commands.clear()
            self._append_terminal_output(f"\n[ошибка оболочки: {self._process.errorString()} · {error}]\n")
            self._status = "Ошибка запуска оболочки"
            self.terminalChanged.emit()
            self.stateChanged.emit()

        @Slot()
        def newChat(self) -> None:
            if self._closed or self._running or self._credential_busy:
                return
            if self._attached_files:
                self._status = "Уберите вложения перед открытием нового чата"
                self.stateChanged.emit()
                return
            self._mode = "chat"
            self._status = "Новый разговор"
            self._detach_transcript()
            self.stateChanged.emit()

        def _detach_transcript(self) -> None:
            """Start a clean context without deleting the local history."""
            self._session_id = ""
            self._engines.clear()
            self._events = []
            self._last_event = {}
            self._pending_goal_resume_id = ""
            self._clear_agent_activity()
            # A new conversation is a new attachment history: carrying digests
            # across chats would let a stale "unchanged" verdict suppress a file
            # the model has never actually seen.
            self._attachment_tracker = None
            self._refresh_chat_sessions()
            self.eventsChanged.emit()

        @Slot(str, result=bool)
        def submitPrompt(self, text: str) -> bool:
            """Let the composer clear a draft only after the backend accepts it."""
            prompt = str(text or "").strip()
            original_prompt = prompt
            attachments = list(self._attached_files)
            if (not prompt and not attachments) or self._running or self._closed or self._credential_busy:
                return False
            if not self._force_offline and not self.connected:
                return False
            if self._mode == "goal" and not self._goal_runtime_ready:
                self._status = self._goal_runtime_status
                self.stateChanged.emit()
                return False
            previous_session_id = self._session_id
            previous_events = self._events
            pending_resume = self._pending_goal_resume_id
            resume_goal_id = pending_resume if self._mode == "goal" else ""
            self._pending_goal_resume_id = ""
            use_saved_goal_prompt = bool(resume_goal_id and self._last_goal_prompt_is_stored)
            goal_additional_context = ""
            goal_override = ""
            try:
                project_files: tuple[str, ...] = ()
                if attachments:
                    # One tracker per conversation: a re-attached file is
                    # recognised, and an unchanged one is not re-sent.
                    tracker = getattr(self, "_attachment_tracker", None)
                    if tracker is None:
                        from gigaforge.harness.attachments import AttachmentTracker

                        tracker = AttachmentTracker()
                        self._attachment_tracker = tracker
                    prompt, project_files = _compose_attachment_prompt(
                        prompt,
                        attachments,
                        Path(self.projectPath),
                        tracker,
                    )
                if (
                    self._mode == "goal"
                    and not resume_goal_id
                    and self.canResumeGoal
                    and self._last_goal_prompt_is_stored
                    and prompt.strip() != self._last_goal_prompt.strip()
                ):
                    resume_goal_id = self._last_goal_id
                    goal_additional_context = prompt
                    goal_override = ""
                    use_saved_goal_prompt = True
                if self._mode in {"agent", "goal"} and not use_saved_goal_prompt:
                    profile = self._selected_agent_profile()
                    if profile is not None:
                        prompt = _compose_agent_profile_prompt(prompt, profile)
                engine = self._engine(self._mode)
                if self._mode == "goal":
                    backend = getattr(engine, "backend", None)
                    current_kwargs = getattr(backend, "run_kwargs", None)
                    if isinstance(current_kwargs, dict):
                        goal_kwargs = dict(current_kwargs)
                        goal_kwargs["max_cycles"] = self.goalMaxCycles
                        goal_kwargs.setdefault("max_fix_iterations", 2)
                        goal_kwargs["use_subagents"] = self.useSubagents
                        goal_kwargs["files"] = project_files
                        goal_kwargs.pop("goal_id", None)
                        goal_kwargs.pop("resume", None)
                        goal_kwargs.pop("additional_context", None)
                        goal_kwargs.pop("goal_override", None)
                        if resume_goal_id:
                            goal_kwargs.update(goal_id=resume_goal_id, resume=True)
                            if goal_additional_context:
                                goal_kwargs["additional_context"] = goal_additional_context
                                goal_kwargs["goal_override"] = goal_override
                        else:
                            from gigaforge.core.goal import GoalStore

                            goal_id = GoalStore.new_id()
                            goal_kwargs.update(goal_id=goal_id, resume=False)
                            self._last_goal_id = goal_id
                            self._last_goal_status = "running"
                            self._last_goal_prompt = original_prompt
                            self._last_goal_prompt_is_stored = False
                            self._settings.setValue("goal/lastGoalId", goal_id)
                            self._settings.setValue("goal/lastGoalProject", self.projectPath)
                            self._settings.sync()
                        backend.run_kwargs = goal_kwargs
                elif self._mode == "agent":
                    backend = getattr(engine, "backend", None)
                    current_kwargs = getattr(backend, "run_kwargs", None)
                    if isinstance(current_kwargs, dict):
                        run_kwargs = dict(current_kwargs)
                        run_kwargs["use_subagents"] = self.useSubagents
                        run_kwargs["files"] = project_files
                        backend.run_kwargs = run_kwargs
                if self._mode in {"agent", "goal"} and not use_saved_goal_prompt:
                    prompt += (
                        "\n\nProject workspace: the selected project root.\n"
                        "Use workspace-relative paths in every diff; never emit absolute paths.\n"
                        "Read, write, and verify files only inside the selected project workspace."
                    )
                self._running = True
                self._status = "Подключаю агентов…"
                self._clear_agent_activity()
                event_text = str(text or "").strip()
                self._events.append({"kind": "command", "text": event_text,
                                     "data": {
                                         "role": "user",
                                         "attachments": [
                                             {"name": Path(path).name} for path in attachments
                                         ],
                                     }, "ts": ""})
                self._attached_files.clear()
                self._events = self._events[-250:]
                self.eventsChanged.emit()
                self.stateChanged.emit()
            except Exception as exc:  # noqa: BLE001
                # Engine preparation can allocate an in-memory session ID
                # before the first prompt is accepted. Keep a rejected new
                # prompt in its recoverable, unnamed conversation.
                if not previous_session_id and self._session_id:
                    self._session_id = previous_session_id
                    self._engines.clear()
                    self._events = previous_events
                self._pending_goal_resume_id = pending_resume
                self._running = False
                # Composing previews advances the per-conversation digest.
                # A rejected prompt must include the same file body on retry.
                if attachments:
                    self._attachment_tracker = None
                self._status = f"Не удалось начать: {type(exc).__name__}: {exc}"
                self.stateChanged.emit()
                return False

            def run() -> None:
                error = ""
                try:
                    from gigaforge.ui.chat import ChatEngine

                    if isinstance(engine, ChatEngine):
                        stream = engine.stream(
                            prompt,
                            user_text=original_prompt,
                            attachment_names=[Path(path).name for path in attachments],
                        )
                    else:
                        stream = engine.stream(prompt)
                    for event in stream:
                        payload = event.to_dict() if hasattr(event, "to_dict") else {
                            "kind": str(getattr(event, "kind", "say")),
                            "text": str(getattr(event, "text", "")),
                            "data": dict(getattr(event, "data", {}) or {}),
                        }
                        self.eventReceived.emit(payload)
                except Exception as exc:  # noqa: BLE001
                    error = f"{type(exc).__name__}: {exc}"
                finally:
                    self.runFinished.emit({"error": error})

            threading.Thread(target=run, name="gigaforge-qml-run", daemon=True).start()
            return True

        def _engine(self, mode: str) -> Any:
            engine = self._engines.get(mode)
            if engine is None:
                chat_dir = Path(self.projectPath) / ".gigaforge" / "chat"
                kwargs: dict[str, Any] = {"mode": mode, "chat_dir": str(chat_dir)}
                if self._session_id:
                    kwargs["session_id"] = self._session_id
                if mode == "chat" and self.modelName:
                    kwargs["model"] = self.modelName
                if self._force_offline:
                    from gigaforge.ui.chat import default_engine

                    store = getattr(self.ctx, "store", None)
                    if store is None:
                        from gigaforge.ui.store import UiStore

                        store = UiStore()
                    engine = default_engine(
                        store,
                        config=self.ctx.core_config,
                        offline=True,
                        goal_mode=mode == "goal",
                        session_id=self._session_id or None,
                        chat_dir=chat_dir,
                    )
                else:
                    engine = self.ctx.chat_engine(**kwargs)
                engine._gigaforge_mode = mode
                self._session_id = str(getattr(engine.session, "session_id", self._session_id))
                self._engines[mode] = engine
                self._sync_approval(engine, mode)
            refresh_session = getattr(getattr(engine, "session", None), "reload", None)
            if callable(refresh_session):
                refresh_session()
            backend = getattr(engine, "backend", None)
            restore_history = getattr(backend, "restore_history", None)
            if mode == "chat" and callable(restore_history):
                restore_history(getattr(engine.session, "events", []))
            self._events = [event.to_dict() for event in getattr(engine.session, "events", [])[-250:]]
            return engine

        def _sync_approval(self, engine: Any, mode: str) -> None:
            if mode not in {"agent", "goal"}:
                return
            backend = getattr(engine, "backend", None)
            if backend is not None and hasattr(backend, "approve"):
                backend.approve = self._ask_approval if self.ctx.approve_changes else None

        def _reload_transcript(self) -> None:
            if not self._session_id:
                self._events = []
            else:
                try:
                    from gigaforge.ui.chat import read_chat_events

                    path = Path(self.projectPath) / ".gigaforge" / "chat" / f"{self._session_id}.jsonl"
                    self._events = [event.to_dict() for event in read_chat_events(path, limit=250)]
                except Exception:  # noqa: BLE001
                    self._events = []
            self.eventsChanged.emit()

        def _restore_last_goal(self) -> None:
            goal_id = str(self._settings.value("goal/lastGoalId", "") or "").strip()
            saved_project = str(self._settings.value("goal/lastGoalProject", "") or "")
            current_project = self.projectPath
            record: dict[str, Any] | None = None
            try:
                from gigaforge.core.goal import GoalStore

                store = GoalStore(Path(current_project))
                if goal_id and os.path.normcase(saved_project) == os.path.normcase(current_project):
                    try:
                        candidate = store.load(goal_id)
                        if str(candidate.get("status") or "") != "completed":
                            record = candidate
                    except (OSError, ValueError):
                        record = None
                if record is None:
                    record = next(
                        (row for row in store.list_recent()
                         if row.get("resumable") and row.get("goal_id")),
                        None,
                    )
                    if record is not None:
                        record = store.load(str(record["goal_id"]))
            except Exception as exc:  # noqa: BLE001 - stale IDs must not prevent app startup
                log.debug("saved Goal could not be restored: %s", exc)
                record = None

            if record is None:
                self._last_goal_id = ""
                self._last_goal_status = ""
                self._last_goal_prompt = ""
                self._last_goal_prompt_is_stored = False
            else:
                self._last_goal_id = str(record.get("goal_id") or "")
                self._last_goal_status = str(record.get("status") or "running")
                self._last_goal_prompt = str(record.get("goal") or "")
                self._last_goal_prompt_is_stored = bool(self._last_goal_prompt)
                if self._last_goal_id:
                    self._settings.setValue("goal/lastGoalId", self._last_goal_id)
                    self._settings.setValue("goal/lastGoalProject", current_project)
                    self._settings.sync()
            self._refresh_goal_history()

        def _refresh_goal_history(self) -> None:
            try:
                from gigaforge.core.goal import GoalStore

                self._goal_history = GoalStore(Path(self.projectPath)).list_recent(limit=50)
            except Exception as exc:  # noqa: BLE001 - history must not block workspace startup
                log.debug("Goal history could not be loaded: %s", exc)
                self._goal_history = []

        def _discard_saved_goal(self) -> None:
            self._last_goal_id = ""
            self._last_goal_status = ""
            self._last_goal_prompt = ""
            self._last_goal_prompt_is_stored = False
            self._settings.remove("goal/lastGoalId")
            self._settings.remove("goal/lastGoalProject")
            self._settings.sync()

        def _ask_approval(self, diff: str) -> bool:
            answer = threading.Event()
            with self._lock:
                self._approval_event = answer
                self._approval_answer = None
            self.approvalRequested.emit(str(diff or "")[:40000])
            decided = answer.wait(300)
            with self._lock:
                result = self._approval_answer
                self._approval_event = None
                self._approval_answer = None
            return bool(decided and result)

        @Slot(bool)
        def answerApproval(self, approved: bool) -> None:
            with self._lock:
                if self._approval_event is None:
                    return
                self._approval_answer = bool(approved)
                self._approval_event.set()

        def _record_goal_outcome(self, data: dict[str, Any]) -> None:
            goal_id = str(data.get("goal_id") or self._last_goal_id or "").strip()
            status = str(data.get("goal_status") or data.get("status") or "").strip()
            if goal_id:
                self._last_goal_id = goal_id
            if status:
                self._last_goal_status = status
                self._last_goal_prompt_is_stored = bool(self._last_goal_prompt)
            if not self._last_goal_id:
                return
            if self._last_goal_status == "completed":
                self._settings.remove("goal/lastGoalId")
                self._settings.remove("goal/lastGoalProject")
            else:
                self._settings.setValue("goal/lastGoalId", self._last_goal_id)
                self._settings.setValue("goal/lastGoalProject", self.projectPath)
            self._settings.sync()

        @Slot(object)
        def _accept_event(self, payload: Any) -> None:
            row = dict(payload or {})
            self._last_event = row
            self._events.append(row)
            self._events = self._events[-250:]
            kind = str(row.get("kind") or "")
            data = row.get("data") or {}
            if not isinstance(data, dict):
                data = {}
            if kind == "step":
                node = str(data.get("node") or "агент")
                status = str(data.get("status") or "выполняется")
                self._status = f"{node} · {status}"
                event_name = str(data.get("event") or "")
                agent_name = str(data.get("name") or "").strip()
                if event_name == "goal.finish":
                    self._record_goal_outcome(data)
                if event_name == "subagent.start" and agent_name:
                    self._agent_activity[agent_name] = {
                        "status": "Работает", "color": "#3cb98f",
                    }
                elif event_name == "subagent.finish" and agent_name:
                    succeeded = bool(data.get("ok"))
                    self._agent_activity[agent_name] = {
                        "status": "Завершил" if succeeded else "Ошибка",
                        "color": "#679ec8" if succeeded else "#d36f83",
                    }
                elif event_name == "subagents.spawn":
                    self._agent_activity["subagents"] = {
                        "status": "Работает", "color": "#3cb98f",
                    }
                elif event_name == "subagents.finish":
                    count = int(data.get("count") or 0)
                    ok = int(data.get("ok") or 0)
                    failed = max(0, count - ok)
                    self._agent_activity["subagents"] = {
                        "status": "Завершил" if failed == 0 else "Есть ошибки",
                        "color": "#679ec8" if failed == 0 else "#d36f83",
                    }
                if event_name in {"subagent.start", "subagent.finish", "subagents.spawn", "subagents.finish"}:
                    self._refresh_agents()
            elif kind == "tool":
                self._status = str(row.get("text") or "Выполняется действие")[:120]
                if str(data.get("name") or "") == "goal":
                    self._record_goal_outcome(data)
            elif kind == "error":
                self._status = str(row.get("text") or "Ошибка выполнения")[:180]
            self.eventsChanged.emit()
            if kind == "command":
                self.stateChanged.emit()
            else:
                self.runProgressChanged.emit()

        @Slot(object)
        def _finish_run(self, payload: Any) -> None:
            error = str((payload or {}).get("error") or "")
            self._running = False
            if error or self._last_event.get("kind") == "error":
                # The stream may have failed before the provider received
                # any content. Honour an explicit re-attachment on retry.
                self._attachment_tracker = None
            if error and str(self._last_event.get("kind") or "") != "error":
                # Exceptions raised by stream() do not produce a normal engine event.
                # Keep the failure in the shared transcript so the chat, floating chat,
                # and monitoring page all explain why the run stopped.
                exception_type, separator, detail = error.partition(":")
                message = f"Выполнение прервано: {detail.strip() if separator else error}"
                event_data = {
                    "source": "runtime",
                    "exception": exception_type.strip()[:120],
                }
                event_row = {
                    "kind": "error",
                    "text": message[:900],
                    "data": event_data,
                    "ts": "",
                }
                engine = self._engines.get(self._mode)
                session = getattr(engine, "session", None)
                persist_error = getattr(session, "error", None)
                if callable(persist_error):
                    try:
                        persisted_event = persist_error(message[:900], **event_data)
                        if hasattr(persisted_event, "to_dict"):
                            event_row = persisted_event.to_dict()
                    except Exception:  # noqa: BLE001 - visible status must survive a read-only transcript
                        log.debug("could not persist runtime error to the chat transcript", exc_info=True)
                self._last_event = event_row
                self._events.append(self._last_event)
                self._events = self._events[-250:]
                self.eventsChanged.emit()
            if error and self._last_goal_id and self._last_goal_status == "running":
                try:
                    from gigaforge.core.goal import GoalStore

                    record = GoalStore(Path(self.projectPath)).load(self._last_goal_id)
                    self._last_goal_status = str(record.get("status") or "running")
                    self._last_goal_prompt = str(record.get("goal") or self._last_goal_prompt)
                    self._last_goal_prompt_is_stored = True
                except Exception:  # noqa: BLE001 - remove an ID that never reached durable state
                    self._discard_saved_goal()
            self._refresh_goal_history()
            self._refresh_chat_sessions()
            for activity in self._agent_activity.values():
                if activity.get("status") == "Работает":
                    activity.update(
                        status="Нет результата" if error else "Состояние неизвестно",
                        color="#d36f83" if error else "#a9bac8",
                    )
            self._refresh_agents()
            if error:
                self._status = f"Завершено с ошибкой: {error[:180]}"
            elif str(self._last_event.get("kind") or "") == "error":
                self._status = str(self._last_event.get("text") or "Нужна проверка")[:180]
            elif self._mode == "goal":
                goal_status = self._last_goal_status
                self._status = {
                    "completed": "Цель завершена · результат проверен",
                    "blocked": "Цель заблокирована · требуется внимание",
                    "needs_attention": "Цель остановлена · результат требует проверки",
                    "cancelled": "Цель остановлена до завершения",
                    "failed": "Цель завершилась с ошибкой",
                    "running": "Цикл Goal остановлен до подтверждения результата",
                }.get(goal_status, "Цикл Goal завершён · проверьте итоговый статус")
            else:
                self._status = "Цикл завершён"
            self._last_event = {}
            try:
                self.ctx.invalidate()
                self.ctx.snapshot(force=True)
            except Exception:  # noqa: BLE001
                pass
            self.stateChanged.emit()

        @Slot(str, str, str, str, bool)
        def saveCredentials(self, key: str, base_url: str, oauth_url: str,
                            scope: str, verify_tls: bool) -> None:
            if (self._force_offline or self._credential_busy or self._running
                    or self._model_catalog_busy or self.activeProvider != "giga"):
                return
            endpoints = (self.credentialBaseUrl, self.credentialOauthUrl)
            if self._attached_files and endpoints != (base_url.strip(), oauth_url.strip()):
                return
            if not str(key or "").strip():
                self._credential_status = "Введите GigaChat credential для сохранения"
                self.stateChanged.emit()
                return
            runtime = getattr(self.ctx, "runtime", None)
            if not callable(getattr(runtime, "apply_credentials", None)):
                self._credential_status = "Текущий runtime не поддерживает смену credentials"
                self.stateChanged.emit()
                return
            self._credential_busy = True
            self._credential_status = "Проверяю подключение и сохраняю настройки…"
            self.stateChanged.emit()

            def save() -> None:
                try:
                    result = runtime.apply_credentials(
                        auth_key=str(key).strip(),
                        base_url=str(base_url).strip(),
                        oauth_url=str(oauth_url).strip(),
                        scope=str(scope).strip(),
                        verify_tls=bool(verify_tls),
                        probe=True,
                    )
                    try:
                        from gigaforge.env import update_env_file

                        update_env_file({
                            "GIGAFORGE_AUTH_KEY": os.environ.get("GIGAFORGE_AUTH_KEY", ""),
                            "GIGAFORGE_BASE_URL": str(base_url).strip(),
                            "GIGAFORGE_AUTH_URL": str(oauth_url).strip(),
                            "GIGAFORGE_SCOPE": str(scope).strip(),
                            "GIGAFORGE_TLS_VERIFY_OFF": "0" if verify_tls else "1",
                        })
                    except OSError:
                        result["save_error"] = True
                    # apply_credentials returns the applied environment, including
                    # its key. Pass only public status across the Qt boundary.
                    status = {
                        "model_count": len(result.get("models") or []),
                        "save_error": bool(result.get("save_error")),
                        "warning": bool(result.get("warning")),
                        "error": bool(result.get("error")),
                    }
                except Exception:  # noqa: BLE001 - never echo credential-bearing exceptions
                    status = {"error": True}
                settings = getattr(runtime, "settings", None)
                status["endpoint_changed"] = endpoints != (
                    getattr(settings, "base_url", ""), getattr(settings, "auth_url", ""),
                )
                self.credentialSaveFinished.emit(status)

            threading.Thread(target=save, name="gigaforge-qml-credentials", daemon=True).start()

        @Slot(object)
        def _finish_credentials(self, result: Any) -> None:
            result = dict(result or {})
            self._model_catalog_generation += 1
            self._model_catalog_busy = False
            self._credential_busy = False
            if result.get("endpoint_changed"):
                self._detach_transcript()
            count = result.get("model_count", 0)
            if result.get("error"):
                self._credential_status = "Не удалось применить настройки GigaChat"
            elif result.get("save_error"):
                self._credential_status = "GigaChat настроен для сеанса, но настройки не сохранены"
            elif count:
                self._credential_status = f"Подключено · найдено моделей: {count} · настройки сохранены"
            elif result.get("warning"):
                self._credential_status = "Настройки сохранены, проверка API не прошла"
            else:
                self._credential_status = "Настройки сохранены · каталог моделей пока недоступен"
            self.ctx.invalidate()
            catalog = getattr(getattr(self.ctx, "runtime", None), "catalog", None)
            if result.get("error"):
                self._live_model_choices = []
                self._model_catalog_source = "cache" if self._cached_model_choices else "configured"
                self._model_catalog_error = "ConfigurationError: GigaChat"
            else:
                self._engines.clear()
                if catalog is not None:
                    self._apply_model_catalog(catalog)
            self.credentialSaved.emit(result)
            self.stateChanged.emit()

        @Slot()
        def shutdown(self) -> None:
            self._closed = True
            self.answerApproval(False)
            if self.terminalRunning:
                self._process.kill()

    return DashboardBridge
