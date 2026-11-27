"""Primary Qt Quick desktop surface backed by the shared GigaForge context.

The mature Tk shell remains available as an explicit fallback with ``--ui tk``.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

# Keep the pre-split helper names available to existing desktop callers.
from .qml_bridge import _load_windows_fonts, _make_bridge_types
from .qml_support import (
    _MARKDOWN_LINK as _MARKDOWN_LINK,
    _GOAL_COMMAND as _GOAL_COMMAND,
    _WORKSPACE_AUTOMATION_INTENT as _WORKSPACE_AUTOMATION_INTENT,
    _WORKSPACE_CODEBASE_INTENT as _WORKSPACE_CODEBASE_INTENT,
    _WORKSPACE_WRITING_INTENT as _WORKSPACE_WRITING_INTENT,
    _TEXT_ATTACHMENT_SUFFIXES as _TEXT_ATTACHMENT_SUFFIXES,
    _MAX_ATTACHMENTS as _MAX_ATTACHMENTS,
    _MAX_ATTACHMENT_BYTES as _MAX_ATTACHMENT_BYTES,
    _MAX_ATTACHMENT_CHARS as _MAX_ATTACHMENT_CHARS,
    _MAX_ATTACHMENT_CHARS_PER_FILE as _MAX_ATTACHMENT_CHARS_PER_FILE,
    _chat_history_date_group as _chat_history_date_group,
    _normalize_chat_title as _normalize_chat_title,
    _read_chat_title as _read_chat_title,
    _write_chat_title as _write_chat_title,
    _consume_goal_command as _consume_goal_command,
    _classify_workspace_intent as _classify_workspace_intent,
    _compose_agent_profile_prompt as _compose_agent_profile_prompt,
    _compose_attachment_prompt as _compose_attachment_prompt,
    _search_project_files as _search_project_files,
)

log = logging.getLogger("gigaforge.desktop.qml")


def _qt_bindings() -> tuple[Any, Any, Any, Any, Any, Any]:
    """Return Qt's core, GUI, QML, signal, slot, and property APIs."""
    try:
        from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine

        return QObject, Property, QUrl, Signal, Slot, (QGuiApplication, QQmlApplicationEngine)
    except ImportError:
        from PyQt6.QtCore import QObject, QUrl, pyqtProperty, pyqtSignal, pyqtSlot
        from PyQt6.QtGui import QGuiApplication
        from PyQt6.QtQml import QQmlApplicationEngine

        return QObject, pyqtProperty, QUrl, pyqtSignal, pyqtSlot, (QGuiApplication, QQmlApplicationEngine)


def run_qml(*, repo_root: str | None = None, offline: bool = False,
            require_provider: bool = False, view: str | None = None) -> int:
    """Run the QML workspace on the normal GigaForge runtime."""
    from gigaforge.runtime_dependencies import ensure_qt_quick_runtime

    # The Basic style is QML-native and consistent across platforms; the Windows
    # native Controls plugin is not bundled by every Python Qt distribution.
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    qt_status = ensure_qt_quick_runtime(auto_install=True)
    if not qt_status.available:
        logging.error("Qt Quick setup failed: %s", qt_status.detail)
        return 2
    qt = _qt_bindings()
    _QObject, _Property, QUrl, _Signal, _Slot, applications = qt
    QGuiApplication, QQmlApplicationEngine = applications
    app = QGuiApplication.instance() or QGuiApplication([])
    app.setApplicationName("GigaForge")
    app.setOrganizationName("GigaForge")
    _load_windows_fonts(qt)
    if _QObject.__module__.startswith("PySide6"):
        from PySide6.QtCore import QSettings
    else:
        from PyQt6.QtCore import QSettings
    settings = QSettings()
    saved_root = str(settings.value("workspace/projectRoot", "") or "")
    startup_notes: list[str] = []
    if repo_root is None and saved_root:
        if Path(saved_root).is_dir():
            repo_root = saved_root
        else:
            settings.remove("workspace/projectRoot")
            startup_notes.append("Сохранённая папка проекта не найдена; открыт текущий каталог")
    from .context import AppContext

    try:
        ctx = AppContext.create(repo_root=repo_root, require_provider=require_provider)
        settings.setValue("workspace/projectRoot", str(Path(ctx.core_config.repo_root).resolve()))
        settings.sync()
    except Exception as exc:  # noqa: BLE001 - show a read-only dashboard where possible
        from .app import _fallback_context

        ctx = _fallback_context()
        startup_notes.append(f"Runtime открылся в read-only режиме: {type(exc).__name__}: {exc}")
    startup_message = " · ".join(startup_notes)
    Bridge = _make_bridge_types(qt)
    if offline:
        startup_message = "Offline preview · используются сценарные события без вызова модели"
        if startup_notes:
            startup_message += " · " + " · ".join(startup_notes)
    bridge = Bridge(ctx, startup_message=startup_message, view=view, offline=offline)
    try:
        hints = app.styleHints()
        color_scheme_changed = getattr(hints, "colorSchemeChanged", None)
        if color_scheme_changed is not None:
            color_scheme_changed.connect(bridge.refreshSystemAppearance)
    except Exception:  # noqa: BLE001 - older Qt builds may not expose color-scheme notifications
        pass
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)

    def report_qml_warnings(warnings: Any) -> None:
        for warning in warnings:
            log.error("QML load warning: %s", warning.toString())

    engine.warnings.connect(report_qml_warnings)
    qml_file = Path(__file__).resolve().parent / "qml" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_file)))
    if not engine.rootObjects():
        logging.error("QML workspace could not be loaded: %s", qml_file)
        bridge.shutdown()
        ctx.close()
        return 3
    bridge.startGoalRuntimeSetup()
    app.aboutToQuit.connect(bridge.shutdown)
    try:
        return int(app.exec())
    finally:
        bridge.shutdown()
        ctx.close()


__all__ = ["run_qml"]

