"""Render the QML surface offscreen and measure the pixels it actually paints.

``tests/test_qml_tokens.py`` measures the *tokens*: it reads ThemeTokens.qml,
evaluates each colour for each theme and asserts the floor.  That catches a bad
palette, but it cannot catch a token that is correct and used in the wrong
place -- a label painted with ``primary`` instead of ``primaryInk``, or a badge
whose tint is composited over something other than the field.

This script closes that gap the way ``ui_design_audit.py`` does for the web
panel: it loads Main.qml in an offscreen QGuiApplication, grabs the framebuffer,
and reports the colours actually present.

**It uses the product's own bridge, in offline mode.**  The first version of
this script loaded Main.qml bare and got a frame of 922 colours with a
``min_contrast`` of 1.0 -- because ``bridge`` was undefined, every binding that
reads it failed, and the window painted its fallback background.  Measuring
that frame would have reported a catastrophic contrast failure that no user can
see.  ``run_qml(offline=True)`` builds the real ``DashboardBridge`` with
scenario events and no model calls, which is exactly the state a design audit
needs: every panel populated, nothing reaching the network.

Needs PySide6, so it is a script and not a test -- CI installs the browser but
not Qt.

    python scripts/qml_render_audit.py --theme pearl --out /tmp/qml.png
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

QML_DIR = Path(__file__).resolve().parents[1] / "gigaforge" / "desktop" / "qml"


def _sample_chat_events() -> list[dict]:
    """A local Agent-run transcript for inspecting the task chat delegate."""
    return [
        {
            "kind": "command",
            "text": "Найди актуальную документацию по Qt Quick и кратко объясни модель ListView.",
            "data": {"role": "user", "attachments": [{"name": "brief.md"}]},
            "ts": "",
        },
        {
            "kind": "tool",
            "text": "⌕ Qt Quick ListView model delegate documentation",
            "data": {"name": "web_search", "query": "Qt Quick ListView model delegate documentation"},
            "ts": "",
        },
        {
            "kind": "step",
            "text": "research: succeeded",
            "data": {"node": "research", "status": "succeeded", "summary": "Официальная документация найдена."},
            "ts": "",
        },
        {
            "kind": "tool",
            "text": "Read 3 official pages",
            "data": {"name": "browser", "urls": ["https://doc.qt.io/qt-6/qml-qtquick-listview.html"]},
            "ts": "",
        },
        {
            "kind": "thought",
            "text": "Проверяю выводы по официальным источникам перед ответом.",
            "data": {"thought": "Сверяю поведение ListView и Flickable с документацией Qt."},
            "ts": "",
        },
        {
            "kind": "tool",
            "text": "gigaforge/ui/chat.py",
            "data": {
                "name": "write",
                "path": "gigaforge/ui/chat.py",
                "diff": "@@ -12,1 +12,2 @@\n+follow_tail = view.at_y_end",
                "added": 1,
                "removed": 0,
                "detail": "Updated gigaforge/ui/chat.py",
            },
            "ts": "",
        },
        {
            "kind": "tool",
            "text": "python -m pytest tests/test_chat_scroll.py",
            "data": {
                "name": "terminal",
                "command": "python -m pytest tests/test_chat_scroll.py",
                "exit_code": 0,
                "output": "1 passed in 0.08s",
            },
            "ts": "",
        },
        {
            "kind": "say",
            "text": "ListView отображает элементы модели через повторно используемый delegate. Для длинных списков это экономит память; positionViewAtEnd помогает перейти к последней строке, а автопрокрутку стоит отключать, когда читатель просматривает историю.",
            "data": {
                "completion_report": True,
                "task_mode": "agent",
                "status": "completed",
                "accepted": True,
                "verification_status": "passed",
                "checks": [
                    {"name": "Python syntax", "status": "passed", "elapsed_s": 0.2, "required": True},
                    {"name": "Focused tests", "status": "passed", "elapsed_s": 3.4, "required": True},
                    {"name": "Browser smoke", "status": "skipped", "elapsed_s": 0.0, "required": False},
                ],
                "destination": "project_workspace",
                "files": [
                    {"path": "gigaforge/ui/chat.py", "added": 1, "removed": 0,
                     "preview": ["-follow_tail = True", "+follow_tail = view.at_y_end"]},
                    {"path": "gigaforge/desktop/qml/FileTypeIcon.qml", "added": 42, "removed": 0,
                     "preview": ["+import QtQuick", "+Item {"]},
                ],
                "sources": [
                    {"title": "Qt Quick ListView", "url": "https://doc.qt.io/qt-6/qml-qtquick-listview.html", "snippet": "A view that displays items from a model."},
                    {"title": "Qt Quick Flickable", "url": "https://doc.qt.io/qt-6/qml-qtquick-flickable.html", "snippet": "Scrollable content and end-position state."},
                ],
                "metrics": {
                    "thinking_ms": 3840.0,
                    "duration_scope": "model",
                    "tokens_in": 680,
                    "tokens_out": 142,
                    "tokens_per_second": 37.0,
                    "rate_scope": "model_output",
                    "estimated": False,
                },
            },
            "ts": "",
        },
        {"kind": "tool", "text": "run finished; refreshing snapshot", "data": {"name": "snapshot"}, "ts": ""},
    ]


def _sample_plain_chat_events() -> list[dict]:
    """A normal conversation without the Agent/Goal task result card."""
    return [
        {
            "kind": "command",
            "text": "Как устроена прокрутка длинной истории в Qt Quick?",
            "data": {"role": "user"},
            "ts": "",
        },
        {
            "kind": "say",
            "text": "ListView виртуализирует строки и переиспользует delegate. Для чата автопрокрутку стоит связывать с положением пользователя: если он читает историю, новые сообщения не должны отбрасывать его вниз.",
            "data": {
                "sources": [{
                    "title": "Qt Quick ListView",
                    "url": "https://doc.qt.io/qt-6/qml-qtquick-listview.html",
                }],
                "searched": True,
            },
            "ts": "",
        },
    ]


def _luminance(rgb: tuple[int, int, int]) -> float:
    channels = [c / 255.0 for c in rgb]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _field_colour(root) -> tuple[int, int, int] | None:
    """The ``field`` colour the token object currently holds, as RGB."""
    if root is None:
        return None
    if root.property("themeName") is not None and root.property("field") is not None:
        colour = root.property("field")
        return (colour.red(), colour.green(), colour.blue())
    for child in root.children():
        found = _field_colour(child)
        if found is not None:
            return found
    return None


def render(
    theme: str,
    density: str,
    width: int,
    height: int,
    out: Path,
    view: str | None = None,
    sample_chat: bool = False,
    sample_goal: bool = False,
    sample_plain_chat: bool = False,
    floating_chat: bool = False,
    scroll_top: bool = False,
    expand_actions: bool = False,
    expand_action_details: bool = False,
    exercise_scroll: bool = False,
    context_tab: str | None = None,
    sample_context_history: bool = False,
    sample_context_memory: bool = False,
    exercise_artifact_open: bool = False,
    open_editor_file: str | None = None,
    exercise_editor_find: bool = False,
    assert_task_result_card_scope: bool = False,
    expand_task_checks: bool = False,
    exercise_task_artifact_open: bool = False,
    exercise_context_artifact_open: bool = False,
    sample_subagents: bool = False,
    assert_overview_team_scope: bool = False,
    exercise_composer_modes: bool = False,
    exercise_field_interactions: bool = False,
    exercise_agent_network: bool = False,
    gpu_pipeline_stage: str = "composite",
    exercise_workspace_split: bool = False,
    exercise_terminal_layout: bool = False,
    exercise_task_progress: bool = False,
    capture_screenshot: bool = True,
) -> dict:
    """Load Main.qml with the real offline bridge, grab a frame, summarise it."""
    qpa_platform = os.environ.setdefault("QT_QPA_PLATFORM", "offscreen").lower()
    if qpa_platform.startswith("windows"):
        # The native Windows audit should exercise the same RHI shader path as
        # the desktop app; reserve software rendering for deterministic offscreen renders.
        os.environ.setdefault("QSG_RHI_BACKEND", "d3d11")
    else:
        os.environ.setdefault("QT_QUICK_BACKEND", "software")
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

    from PySide6.QtCore import QMetaObject, QObject, QPoint, QPointF, QSettings, QUrl, Qt
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest

    from gigaforge.desktop.qt_app import (
        _install_scene_interaction_filter,
        _load_windows_fonts,
        _make_bridge_types,
        _qt_bindings,
    )
    from gigaforge.desktop.app import _fallback_context

    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    app.setApplicationName("GigaForge")
    app.setOrganizationName("GigaForge")
    # Theme audits may run in parallel; sharing one QSettings file lets the
    # last process overwrite appearanceTheme while another scene is loading.
    settings_dir = Path(tempfile.gettempdir()) / f"gigaforge-qml-render-settings-{os.getpid()}"
    settings_dir.mkdir(parents=True, exist_ok=True)
    QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, str(settings_dir))
    qt = _qt_bindings()
    _load_windows_fonts(qt)

    # The offline bridge is the product's own: scenario events, no model calls.
    ctx = _fallback_context()
    if sample_context_memory:
        from hashlib import sha256

        from gigaforge.core.memory import EpisodicMemory, TaskOutcome

        memory = EpisodicMemory(db_path=":memory:")
        sample_task = "Улучшить интерфейс живого контекста и поиск по сохранённой памяти"
        memory.record(TaskOutcome(
            task=sample_task,
            task_hash=sha256(sample_task.encode("utf-8")).hexdigest(),
            success=True,
            tokens=2840,
            fixloop_iters=1,
            target_file="gigaforge/desktop/qml/ContextPanel.qml",
        ))
        ctx.runtime.memory = memory
    Bridge = _make_bridge_types(qt)
    bridge = Bridge(ctx, startup_message="Offline preview", view=view, offline=True)
    bridge.setAppearanceTheme(theme)
    bridge.setDensity(density)
    if sample_context_history:
        bridge._goal_history = [
            {
                "goal_id": "goal-preview-attention",
                "goal": "Улучшить рабочее пространство и проверить изменения",
                "status": "needs_attention",
                "resumable": True,
                "cycle_count": 3,
                "last_summary": "Проверка интерфейса прошла; остался ручной просмотр результата.",
            },
            {
                "goal_id": "goal-preview-completed",
                "goal": "Подготовить основу нового интерфейса",
                "status": "completed",
                "resumable": False,
                "cycle_count": 2,
                "last_summary": "Изменения сохранены и проверка завершилась успешно.",
            },
        ]
    if sample_chat or sample_goal:
        bridge.setMode("goal" if sample_goal else "agent")
        bridge._events = _sample_chat_events()
        if sample_goal:
            for event in bridge._events:
                data = event.get("data", {})
                if data.get("completion_report") is True:
                    data["task_mode"] = "goal"
        if sample_subagents:
            report_index = next((
                index for index, event in enumerate(bridge._events)
                if (event.get("data") or {}).get("completion_report") is True
            ), len(bridge._events))
            bridge._events[report_index:report_index] = [
                {
                    "kind": "step",
                    "text": "researcher: started",
                    "data": {"event": "subagent.start", "name": "Researcher", "status": "running"},
                    "ts": "",
                },
                {
                    "kind": "step",
                    "text": "researcher: completed",
                    "data": {"event": "subagent.finish", "name": "Researcher", "status": "succeeded", "ok": True},
                    "ts": "",
                },
            ]
            bridge._agent_activity["Researcher"] = {
                "status": "Завершил", "color": "#679ec8",
            }
        bridge.eventsChanged.emit()
    elif sample_plain_chat:
        bridge.setMode("chat")
        bridge._events = _sample_plain_chat_events()
        if assert_task_result_card_scope:
            bridge._events.append({
                "kind": "say",
                "text": "Legacy report without a task mode must remain a plain chat response.",
                "data": {"completion_report": True, "verification_status": "passed"},
                "ts": "",
            })
        bridge.eventsChanged.emit()

    engine = QQmlApplicationEngine()
    engine.warnings.connect(
        lambda warnings: [print(str(warning), file=sys.stderr) for warning in warnings]
    )
    engine.rootContext().setContextProperty("bridge", bridge)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        raise SystemExit("Main.qml did not load -- see the QML errors above")

    window = engine.rootObjects()[0]
    window.setWidth(width)
    window.setHeight(height)
    window.show()
    if gpu_pipeline_stage == "raw":
        scene_texture = window.findChild(QQuickItem, "livingFieldSceneTexture")
        composite = window.findChild(QQuickItem, "livingFieldComposite")
        if scene_texture is None or composite is None:
            raise SystemExit("GPU pipeline items were not created")
        scene_texture.setProperty("hideSource", False)
        composite.setProperty("visible", False)
    if context_tab:
        context_pane = window.findChild(QQuickItem, "contextPane")
        tab_index = {"task": 0, "project": 1, "memory": 2, "history": 3}[context_tab]
        if context_pane is None or not context_pane.setProperty("selectedTab", tab_index):
            raise SystemExit("could not select the requested live-context tab")
        if context_tab == "memory":
            query = "Улучшить интерфейс живого контекста"
            if sample_context_memory:
                context_pane.setProperty("memoryQuery", query)
            bridge.searchMemory(query if sample_context_memory else "")
    if floating_chat:
        window.setProperty("chatWindowOpen", True)
    QTest.qWait(250)
    for _ in range(4):
        app.processEvents()
    # Materialize one scene-graph frame before sampling ShaderEffect.status;
    # native windows can leave lazily initialized effects Uncompiled until RHI paints.
    window.grabWindow()
    QTest.qWait(120)
    app.processEvents()
    window.grabWindow()
    QTest.qWait(120)
    app.processEvents()
    if exercise_agent_network:
        if view != "forge" or not (sample_chat or sample_goal):
            raise SystemExit("agent network exercise requires --view forge and --sample-chat or --sample-goal")
        panel = window.findChild(QQuickItem, "forgeAgentNetwork")
        if panel is None or not panel.isVisible():
            panel_state = None if panel is None else {
                "visible": bool(panel.property("visible")),
                "isVisible": bool(panel.isVisible()),
                "size": [float(panel.width()), float(panel.height())],
                "parent": panel.parentItem().objectName() if panel.parentItem() else "",
            }
            raise SystemExit(
                "agent network panel is not visible in the Agent/Goal workspace: "
                f"mode={bridge.mode} page={window.property('activePage')} panel={panel_state}"
            )
        network_items = []
        pending_network_items = [panel]
        while pending_network_items:
            item = pending_network_items.pop()
            if item is None:
                continue
            network_items.append(item)
            pending_network_items.extend(item.childItems())
        network_named_items = {
            item.objectName(): item for item in network_items if item.objectName()
        }
        for key in ("flow", "tasks", "graph"):
            button = network_named_items.get(f"agentNetworkTab_{key}")
            content = network_named_items.get(f"agentNetwork{key.title()}")
            invoked = button is not None and bool(QMetaObject.invokeMethod(
                button, "click", Qt.ConnectionType.DirectConnection
            ))
            QTest.qWait(50)
            app.processEvents()
            if (
                not invoked
                or str(panel.property("activeView")) != key
                or content is None
                or not content.isVisible()
            ):
                state = None if content is None else {
                    "name": content.objectName(),
                    "visible": bool(content.property("visible")),
                    "isVisible": bool(content.isVisible()),
                    "size": [float(content.width()), float(content.height())],
                }
                raise SystemExit(
                    f"agent network {key} tab did not reveal its live panel: "
                    f"buttonFound={button is not None} clicked={invoked} "
                    f"active={panel.property('activeView')} content={state}"
                )
        split_items = []
        pending_split_items = [window.findChild(QQuickItem, "forgeTaskSplit")]
        while pending_split_items:
            item = pending_split_items.pop()
            if item is None:
                continue
            split_items.append(item)
            pending_split_items.extend(item.childItems())
        split_named_items = {
            item.objectName(): item for item in split_items if item.objectName()
        }
        move_button = network_named_items.get("agentNetworkMovePositionButton")
        chat = split_named_items.get("forgeChatPane")
        if move_button is None or chat is None:
            raise SystemExit("Agent workspace panel position control is missing")
        original_side = bool(bridge.agentNetworkPanelOnLeft)
        move_point = move_button.mapToScene(
            QPointF(move_button.width() / 2, move_button.height() / 2)
        )
        move_start = QPoint(round(move_point.x()), round(move_point.y()))
        move_end = QPoint(move_start.x() + (76 if original_side else -76), move_start.y())
        QTest.mousePress(window, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, move_start)
        QTest.qWait(40)
        QTest.mouseMove(window, move_end, 120)
        QTest.mouseRelease(window, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier, move_end)
        QTest.qWait(80)
        app.processEvents()
        network_x = float(panel.x())
        chat_x = float(chat.x())
        side_changed = bool(bridge.agentNetworkPanelOnLeft) != original_side
        order_matches = network_x < chat_x if bridge.agentNetworkPanelOnLeft else chat_x < network_x
        if not side_changed or not order_matches:
            if bool(bridge.agentNetworkPanelOnLeft) != original_side:
                bridge.toggleAgentNetworkPanelPosition()
            raise SystemExit(
                "Agent workspace panel drag did not move it to the opposite side: "
                f"onLeft={bridge.agentNetworkPanelOnLeft} "
                f"chatX={chat_x:.1f} networkX={network_x:.1f}"
            )
        new_side = "left" if bridge.agentNetworkPanelOnLeft else "right"
        click_point = move_button.mapToScene(
            QPointF(move_button.width() / 2, move_button.height() / 2)
        )
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(click_point.x()), round(click_point.y())),
        )
        QTest.qWait(80)
        app.processEvents()
        if bool(bridge.agentNetworkPanelOnLeft) != original_side:
            if bool(bridge.agentNetworkPanelOnLeft) != original_side:
                bridge.toggleAgentNetworkPanelPosition()
            raise SystemExit("Agent workspace panel click could not restore its original order")
        tabs = window.findChild(QQuickItem, "forgeWorkspaceTabs")
        tab_items = []
        pending_tab_items = [tabs]
        while pending_tab_items:
            item = pending_tab_items.pop()
            if item is None:
                continue
            tab_items.append(item)
            pending_tab_items.extend(item.childItems())
        visibility_button = next(
            (item for item in tab_items if item.objectName() == "agentNetworkVisibilityButton"),
            None,
        )
        if visibility_button is None or not visibility_button.isVisible():
            ancestry = []
            ancestor = visibility_button
            while ancestor is not None and len(ancestry) < 8:
                ancestry.append({
                    "name": ancestor.objectName(),
                    "visible": bool(ancestor.property("visible")),
                    "isVisible": bool(ancestor.isVisible()),
                    "size": [float(ancestor.width()), float(ancestor.height())],
                })
                ancestor = ancestor.parentItem()
            raise SystemExit(
                "Agent workspace graph visibility control is not visible: "
                f"found={visibility_button is not None} "
                f"visible={bool(visibility_button.isVisible()) if visibility_button else None} "
                f"tabs={None if tabs is None else [float(tabs.width()), float(tabs.height()), bool(tabs.isVisible())]} "
                f"ancestry={ancestry} "
                f"toggle={bridge.agentNetworkPanelVisible} "
                f"panel={bool(panel.isVisible())}"
            )
        original_visibility = bool(bridge.agentNetworkPanelVisible)
        original_chat_width = float(chat.width())
        original_network_width = float(panel.width())
        visibility_point = visibility_button.mapToScene(
            QPointF(visibility_button.width() / 2, visibility_button.height() / 2)
        )
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(visibility_point.x()), round(visibility_point.y())),
        )
        QTest.qWait(100)
        app.processEvents()
        hidden = not bool(bridge.agentNetworkPanelVisible) and not panel.isVisible()
        hidden_chat_width = float(chat.width())
        saved_hidden = bool(bridge._settings.value(
            "workspace/agentNetworkPanelVisible", True, type=bool
        )) is False
        invoked = QMetaObject.invokeMethod(visibility_button, "click")
        QTest.qWait(100)
        app.processEvents()
        saved_restored = bool(bridge._settings.value(
            "workspace/agentNetworkPanelVisible", False, type=bool
        )) is original_visibility
        chat_expanded = hidden_chat_width >= original_chat_width + max(
            24.0, original_network_width * 0.4
        )
        if (
            not hidden
            or not saved_hidden
            or not invoked
            or not saved_restored
            or not chat_expanded
            or bool(bridge.agentNetworkPanelVisible) != original_visibility
            or not panel.isVisible()
        ):
            bridge.setAgentNetworkPanelVisible(original_visibility)
            raise SystemExit(
                "Agent workspace graph did not collapse and restore: "
                f"hidden={hidden} visible={bridge.agentNetworkPanelVisible} "
                f"panelVisible={panel.isVisible()} savedHidden={saved_hidden} "
                f"savedRestored={saved_restored} chatExpanded={chat_expanded} "
                f"chatWidth={original_chat_width:.1f}->{hidden_chat_width:.1f}"
            )
        print(
            f"agent-network graph=ok flow=ok tasks=ok drag={new_side} "
            f"visibility=hide|restore chat={original_chat_width:.0f}->{hidden_chat_width:.0f} "
            "persisted"
        )
    if exercise_workspace_split:
        if view != "forge" or not (sample_chat or sample_goal):
            raise SystemExit("workspace split exercise requires --view forge and --sample-chat or --sample-goal")
        split = window.findChild(QQuickItem, "forgeTaskSplit")
        chat = window.findChild(QQuickItem, "forgeChatPane")
        network = window.findChild(QQuickItem, "forgeAgentNetwork")
        if any(item is None or not item.isVisible() for item in (split, chat, network)):
            raise SystemExit("resizable Agent workspace panels are not visible")
        before_width = float(network.width())
        visual_items = []
        pending_items = [split]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        handle = next((item for item in visual_items
                       if item.objectName() == "forgeTaskSplitHandle" and item.isVisible()), None)
        if handle is None:
            raise SystemExit("Agent workspace resize handle was not created")
        scene_point = handle.mapToScene(QPointF(handle.width() / 2, handle.height() / 2))
        start = QPoint(round(scene_point.x()), round(scene_point.y()))
        end = QPoint(start.x() + 72, start.y())
        QTest.mousePress(window, Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier, start)
        QTest.mouseMove(window, end, 120)
        QTest.mouseRelease(window, Qt.MouseButton.LeftButton,
                           Qt.KeyboardModifier.NoModifier, end)
        QTest.qWait(120)
        app.processEvents()
        after_width = float(network.width())
        stored_width = float(bridge.agentNetworkPanelWidth)
        if abs(after_width - before_width) < 12 or abs(stored_width - after_width) > 2:
            raise SystemExit(
                "Agent workspace split did not resize and persist: "
                f"before={before_width:.1f} after={after_width:.1f} stored={stored_width:.1f} "
                f"split={[float(split.width()), float(split.height())]} "
                f"handle={[float(handle.x()), float(handle.y()), float(handle.width()), float(handle.height())]} "
                f"chat={[float(chat.x()), float(chat.width())]} networkX={float(network.x()):.1f} "
                f"onLeft={bridge.agentNetworkPanelOnLeft} density={bridge.density}"
            )
        print(
            f"workspace-split resized={before_width:.0f}->{after_width:.0f} "
            f"saved={stored_width:.0f} passed"
        )
    living_field = window.findChild(QQuickItem, "livingField")
    field_renderer = str(living_field.property("rendererName") or "unknown") if living_field else "missing"
    field_scale = float(living_field.property("renderScale") or 0) if living_field else 0
    field_pixels = int(living_field.property("estimatedPixels") or 0) if living_field else 0
    if exercise_field_interactions:
        if view != "overview" or living_field is None:
            raise SystemExit("field interaction exercise requires --view overview")
        if not bool(living_field.property("active")):
            living_field.setProperty("active", True)
        interaction_filter = _install_scene_interaction_filter(window, living_field)
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        button = next((item for item in visual_items
                       if item.objectName() == "modeButton_agent"), None)
        if button is None or not button.isVisible():
            raise SystemExit("Agent mode button was not available for the interaction exercise")
        button_clicks = [0]
        button.clicked.connect(lambda: button_clicks.__setitem__(0, button_clicks[0] + 1))
        click_point = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(click_point.x()), round(click_point.y())),
        )
        QTest.qWait(50)
        app.processEvents()
        if button_clicks[0] != 1:
            raise SystemExit("QTest click did not reach the Agent mode button")
        if int(living_field.property("sceneInteractionCount") or 0) < 1:
            raise SystemExit(
                "QML click did not create a LivingField interaction pulse "
                f"(active={living_field.property('active')}, "
                f"motion={living_field.property('effectiveMotionEnabled')}, "
                f"settings={living_field.property('visualSettings')})"
            )
        print("field-interaction click=passed")
    gpu_field = window.findChild(QQuickItem, "livingFieldGpu")
    route_flags = gpu_field.property("routeEnabled") if gpu_field else None
    if route_flags is None:
        raise SystemExit("LivingField GPU route controls were not created")
    if qpa_platform.startswith("windows"):
        pipeline_diagnostics = []
        pipeline_names = (
            "livingFieldRouteBase",
            "livingFieldRouteBaseTexture",
            "livingFieldForceMap",
            "livingFieldForceTexture",
            "livingFieldGpu",
            "livingFieldSceneTexture",
            "livingFieldBloomBlurHorizontal",
            "livingFieldBloomBlurVertical",
            "livingFieldMaskCanvas",
            "livingFieldMaskTexture",
            "livingFieldComposite",
        )
        for name in pipeline_names:
            item = window.findChild(QQuickItem, name)
            if item is None:
                raise SystemExit(f"Missing native GPU pipeline item: {name}")
            pipeline_diagnostics.append({
                "name": name,
                "visible": bool(item.isVisible()),
                "log": str(item.property("log") or ""),
                "size": [float(item.width()), float(item.height())],
            })
        print(f"field_pipeline={pipeline_diagnostics}")
        shader_status = living_field.property("gpuShaderStatusCodes")
        print(
            "field_shader_status="
            f"{shader_status.x():.0f},{shader_status.y():.0f},"
            f"{shader_status.z():.0f},{shader_status.w():.0f}"
        )
    route_values = tuple(float(component) for component in (
        route_flags.x(), route_flags.y(), route_flags.z(), route_flags.w()
    ))
    if view == "overview" and (route_values[0] < 0.5 or route_values[1] < 0.5):
        raise SystemExit(f"Overview routes did not bind to live QML bounds: {route_values}")
    if view == "forge" and (route_values[2] < 0.5 or route_values[3] < 0.5):
        raise SystemExit(f"Forge routes did not bind to chat/network/context bounds: {route_values}")
    print(
        "field_routes="
        f"header={route_values[0]:.0f} composer={route_values[1]:.0f} "
        f"network={route_values[2]:.0f} context={route_values[3]:.0f}"
    )
    visible_core_renderers = []
    visible_core_diagnostics = []
    for name in ("overviewLivingCore", "conversationLivingCore"):
        core = window.findChild(QQuickItem, name)
        if not core or not core.isVisible():
            continue
        renderer = str(core.property("rendererName") or "unknown")
        visible_core_renderers.append(renderer)
        visible_core_diagnostics.append({
            "name": name,
            "renderer": renderer,
            "hardware": bool(core.property("hardwareRendering")),
            "api": int(core.property("graphicsApiCode") or 0),
            "shader_status": int(core.property("shaderStatusCode") or 0),
            "shader_visible": bool(core.property("coreShaderVisible")),
            "shader_size": [
                float(core.property("coreShaderWidth") or 0),
                float(core.property("coreShaderHeight") or 0),
            ],
            "shader_url": str(core.property("coreShaderUrl") or ""),
        })
    if sample_chat or sample_goal or sample_plain_chat:
        organism_state = str(window.property("organismState") or "")
        if organism_state != "completed":
            raise SystemExit(
                f"organism state did not follow the final sample response: {organism_state!r}"
            )
        if view == "forge":
            visual_items = []
            pending_items = [window.contentItem()]
            while pending_items:
                item = pending_items.pop()
                if item is None:
                    continue
                visual_items.append(item)
                pending_items.extend(item.childItems())
            status_row = next((item for item in visual_items
                               if item.objectName() in {
                                   "conversationOrganismStatus", "overviewTeamStatus"
                               } and item.isVisible()), None)
            visible_core = next((item for item in visual_items
                                 if item.objectName() in {
                                     "conversationLivingCore", "overviewLivingCore"
                                 } and item.isVisible()), None)
            if status_row is None or visible_core is None:
                raise SystemExit("Forge does not expose the live organism state beside its core")
        print(f"organism-state={organism_state} status-visible={view == 'forge'} passed")
    if assert_task_result_card_scope:
        if not (sample_chat or sample_goal or sample_plain_chat):
            raise SystemExit("task-card scope preview requires a sample chat, agent run or Goal run")
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        cards = [item for item in visual_items if item.objectName() == "taskResultCard"]
        visible_cards = [card for card in cards if card.isVisible()]
        artifact_cards = [
            item for item in visual_items if item.objectName() == "contextTaskArtifactsCard"
        ]
        visible_artifact_cards = [card for card in artifact_cards if card.isVisible()]
        agent_cards = [
            item for item in visual_items if item.objectName() == "contextActiveAgentsCard"
        ]
        visible_agent_cards = [card for card in agent_cards if card.isVisible()]
        expected_visible = bool(sample_chat or sample_goal)
        expected_agents_visible = bool(sample_subagents)
        progress_strip = window.findChild(QQuickItem, "forgeTaskProgressStrip")
        expected_progress_visible = view == "forge" and expected_visible
        if (
            bool(visible_cards) != expected_visible
            or bool(visible_artifact_cards) != expected_visible
            or bool(visible_agent_cards) != expected_agents_visible
            or (view == "forge" and progress_strip is None)
            or (progress_strip is not None and progress_strip.isVisible() != expected_progress_visible)
        ):
            raise SystemExit(
                "task-result card scope mismatch: "
                f"mode={bridge.mode} reports={len(visible_cards)} "
                f"artifacts={len(visible_artifact_cards)} "
                f"agents={len(visible_agent_cards)} "
                f"progressStrip={progress_strip.isVisible() if progress_strip else 'missing'}"
            )
        if expected_progress_visible:
            phase_names = {
                item.objectName() for item in visual_items if item.isVisible() and item.objectName()
            }
            missing = [
                key for key in ("ready", "thinking", "research", "execution", "verification", "finish")
                if "taskPhase_" + key not in phase_names
            ]
            if missing:
                raise SystemExit(
                    "task progress strip is missing one or more runtime phases: "
                    f"{missing}"
                )
            phase_items = {
                item.objectName().removeprefix("taskPhase_"): item
                for item in visual_items
                if item.objectName().startswith("taskPhase_")
            }
            if any(phase_items[key].property("phaseState") != "done"
                   for key in ("ready", "thinking", "research", "execution", "verification", "finish")):
                raise SystemExit("completed task progress strip does not reflect its verified events")
            if exercise_task_progress:
                original_events = bridge._events
                original_running = bridge._running
                original_goal_running = bridge._goal_runtime_running
                report_index = next((
                    index for index in range(len(original_events) - 1, -1, -1)
                    if (original_events[index].get("data") or {}).get("completion_report") is True
                ), -1)
                if report_index < 0:
                    raise SystemExit("task progress exercise requires a completion report")
                active_states = {}
                try:
                    bridge._events = original_events[:report_index]
                    bridge._running = not sample_goal
                    bridge._goal_runtime_running = bool(sample_goal)
                    bridge.eventsChanged.emit()
                    bridge.stateChanged.emit()
                    QTest.qWait(80)
                    app.processEvents()
                    active_visual_items = []
                    active_pending_items = [window.contentItem()]
                    while active_pending_items:
                        item = active_pending_items.pop()
                        if item is None:
                            continue
                        active_visual_items.append(item)
                        active_pending_items.extend(item.childItems())
                    active_phase_items = {
                        item.objectName().removeprefix("taskPhase_"): item
                        for item in active_visual_items
                        if item.objectName().startswith("taskPhase_")
                    }
                    active_states = {
                        key: str(item.property("phaseState"))
                        for key, item in active_phase_items.items()
                    }
                finally:
                    bridge._events = original_events
                    bridge._running = original_running
                    bridge._goal_runtime_running = original_goal_running
                    bridge.eventsChanged.emit()
                    bridge.stateChanged.emit()
                    app.processEvents()
                if active_states.get("verification") != "active" or active_states.get("finish") != "pending":
                    raise SystemExit(
                        "running task phase did not follow the live verification event: "
                        f"{active_states}"
                    )
                print("task-progress running=verification complete=verified passed")
        print(
            f"task-card-scope mode={bridge.mode} "
            f"reports={len(visible_cards)} artifacts={len(visible_artifact_cards)} "
            f"agents={len(visible_agent_cards)} progress-strip={expected_progress_visible} passed"
        )
    if expand_task_checks:
        if not (sample_chat or sample_goal) or view != "forge":
            raise SystemExit("expanding task checks requires --view forge and --sample-chat or --sample-goal")
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        toggle = next((item for item in visual_items
                       if item.objectName() == "taskReportChecksToggle"
                       and item.isVisible() and item.isEnabled()), None)
        if toggle is None:
            raise SystemExit("task verification check summary is not available")
        invoked = QMetaObject.invokeMethod(toggle, "click", Qt.ConnectionType.DirectConnection)
        QTest.qWait(100)
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        details = next((item for item in visual_items
                        if item.objectName() == "taskResultChecksDetails" and item.isVisible()), None)
        if not invoked or details is None:
            raise SystemExit("task verification details did not expand")
        report_event = next((event for event in reversed(bridge.events)
                             if (event.get("data") or {}).get("completion_report") is True), {})
        check_count = len((report_event.get("data") or {}).get("checks", []))
        print(f"task-checks expanded=True rows={check_count}")
    if exercise_task_artifact_open:
        if not (sample_chat or sample_goal) or view != "forge":
            raise SystemExit("opening a task artifact requires --view forge and --sample-chat or --sample-goal")
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        artifact_button = next((item for item in visual_items
                                if item.objectName().startswith("taskResultOpenFile_")
                                and item.isVisible() and item.isEnabled()), None)
        if artifact_button is None:
            raise SystemExit("task result file action is not available")
        expected_path = str(artifact_button.property("artifactPath") or "").replace("\\", "/")
        invoked = QMetaObject.invokeMethod(
            artifact_button, "click", Qt.ConnectionType.DirectConnection
        )
        QTest.qWait(150)
        if (not invoked or not expected_path or bridge.openPath != expected_path
                or window.property("activePage") != "files"):
            raise SystemExit(
                "task artifact did not open in the project editor: "
                f"path={bridge.openPath!r} expected={expected_path!r} "
                f"page={window.property('activePage')!r}"
            )
        print(
            f"task-artifact-open path={bridge.openPath} page=files passed "
            f"theme={bridge.appearanceTheme} light={bridge.isLightTheme}"
        )
    if assert_overview_team_scope:
        if view != "overview" or not (sample_chat or sample_goal or sample_plain_chat):
            raise SystemExit("overview team scope requires --view overview and a sample conversation")
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        team_nodes = [
            item for item in visual_items
            if item.objectName().startswith("overviewTaskAgent_") and item.isVisible()
        ]
        expected_count = min(sum(
            1 for agent in bridge.agents
            if agent.get("group") == "subagent" or agent.get("stage") == "runtime"
        ), 4) if bridge.mode != "chat" else 0
        if len(team_nodes) != expected_count:
            raise SystemExit(
                "overview team scope mismatch: "
                f"mode={bridge.mode} expected={expected_count} nodes={len(team_nodes)}"
            )
        navigation = "hidden"
        if team_nodes:
            original_page = str(window.property("activePage"))
            invoked = QMetaObject.invokeMethod(
                team_nodes[0], "click", Qt.ConnectionType.DirectConnection
            )
            QTest.qWait(80)
            if not invoked or window.property("activePage") != "agents":
                raise SystemExit("overview team node did not open the Agents workspace")
            window.setProperty("activePage", original_page)
            QTest.qWait(80)
            navigation = "agents"
        print(
            f"overview-team-scope mode={bridge.mode} "
            f"participants={expected_count} nodes={len(team_nodes)} "
            f"click={navigation} passed"
        )
    if exercise_composer_modes:
        if view != "overview":
            raise SystemExit("composer mode exercise requires --view overview")
        composer_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            composer_items.append(item)
            pending_items.extend(item.childItems())
        named_items = {item.objectName(): item for item in composer_items if item.objectName()}
        mode_buttons = {
            key: named_items.get(f"modeButton_{key}")
            for key in ("chat", "agent", "goal")
        }
        composer = named_items.get("taskComposer")
        send_button = named_items.get("composerSendButton")
        if any(button is None for button in mode_buttons.values()) or composer is None or send_button is None:
            missing = [key for key, item in {
                **mode_buttons, "taskComposer": composer, "composerSendButton": send_button,
            }.items() if item is None]
            raise SystemExit("composer mode controls were not created: " + ", ".join(missing))
        original_mode = str(bridge.mode)
        for key, button in mode_buttons.items():
            invoked = QMetaObject.invokeMethod(
                button, "click", Qt.ConnectionType.DirectConnection
            )
            QTest.qWait(40)
            if not invoked or str(bridge.mode) != key:
                raise SystemExit(f"composer did not switch to {key} mode")

        bridge._goal_runtime_ready = False
        bridge._goal_runtime_running = False
        bridge.stateChanged.emit()
        composer.setProperty("text", "Подготовить проверяемую цель")
        QTest.qWait(50)
        if (
            send_button.property("text") != "Подготовить Goal"
            or not send_button.isEnabled()
        ):
            raise SystemExit("unavailable Goal runtime did not offer an enabled prepare action")
        invoked = QMetaObject.invokeMethod(
            send_button, "click", Qt.ConnectionType.DirectConnection
        )
        QTest.qWait(50)
        if (
            not invoked
            or not bridge.goalRuntimeReady
            or str(composer.property("text")) != "Подготовить проверяемую цель"
        ):
            raise SystemExit("Goal prepare action did not prepare the runtime and preserve the prompt")
        bridge.setMode(original_mode)
        composer.setProperty("text", "")
        QTest.qWait(50)
        print("composer-modes chat=ok agent=ok goal=ok goal-prepare=ok passed")
    if exercise_context_artifact_open:
        if not (sample_chat or sample_goal) or view not in (None, "overview"):
            raise SystemExit("context-artifact preview requires --sample-chat or --sample-goal on overview")
        visual_items = []
        pending_items = [window.contentItem()]
        while pending_items:
            item = pending_items.pop()
            if item is None:
                continue
            visual_items.append(item)
            pending_items.extend(item.childItems())
        artifact_button = next((
            item for item in visual_items
            if item.objectName() == "contextArtifactButton_0" and item.isVisible()
        ), None)
        if artifact_button is None:
            raise SystemExit("the task context contains no openable artifact")
        invoked = QMetaObject.invokeMethod(
            artifact_button, "click", Qt.ConnectionType.DirectConnection
        )
        QTest.qWait(100)
        if not invoked or bridge.openPath != "gigaforge/ui/chat.py" or window.property("activePage") != "files":
            raise SystemExit("opening a context artifact did not select the file editor")
        print(f"context-artifact-open path={bridge.openPath} page=files invoked={invoked}")
    if open_editor_file:
        if view != "files":
            raise SystemExit("editor-file preview requires --view files")
        bridge.requestOpenFile(open_editor_file, "")
        QTest.qWait(200)
        if bridge.openPath != open_editor_file.replace("\\", "/"):
            raise SystemExit(f"could not open editor preview file: {open_editor_file}")
        print(f"editor-open path={bridge.openPath} page=files")
    if exercise_editor_find:
        if not open_editor_file:
            raise SystemExit("editor-find preview requires --open-editor-file")
        find_button = window.findChild(QObject, "editorFindButton")
        find_field = window.findChild(QObject, "editorFindInput")
        editor = window.findChild(QObject, "projectEditor")
        next_button = window.findChild(QObject, "editorFindNextButton")
        previous_button = window.findChild(QObject, "editorFindPreviousButton")
        close_button = window.findChild(QObject, "editorFindCloseButton")
        if any(item is None for item in (
            find_button, find_field, editor, next_button, previous_button, close_button
        )):
            raise SystemExit("editor search controls were not created")
        QMetaObject.invokeMethod(find_button, "click", Qt.ConnectionType.DirectConnection)
        QTest.qWait(40)
        find_field.setProperty("text", "property")
        QTest.qWait(40)
        first = int(editor.property("selectionStart"))
        if editor.property("selectedText") != "property":
            raise SystemExit("editor search did not select the first match")
        QMetaObject.invokeMethod(next_button, "click", Qt.ConnectionType.DirectConnection)
        QTest.qWait(30)
        second = int(editor.property("selectionStart"))
        if second <= first:
            raise SystemExit("editor search did not advance to the next match")
        QMetaObject.invokeMethod(previous_button, "click", Qt.ConnectionType.DirectConnection)
        QTest.qWait(30)
        if int(editor.property("selectionStart")) != first:
            raise SystemExit("editor search did not return to the previous match")
        QMetaObject.invokeMethod(close_button, "click", Qt.ConnectionType.DirectConnection)
        QTest.qWait(30)
        if find_field.isVisible():
            raise SystemExit("editor search did not close")
        QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        QTest.qWait(30)
        if not find_field.isVisible():
            raise SystemExit("Ctrl+F did not open editor search")
        QTest.keyClick(window, Qt.Key.Key_Escape)
        QTest.qWait(30)
        if find_field.isVisible():
            raise SystemExit("Escape did not close editor search")
        print("editor-find query=property next_previous=passed ctrl_f_escape=passed")
    if exercise_terminal_layout:
        if view != "files":
            raise SystemExit("terminal layout exercise requires --view files")
        split = window.findChild(QQuickItem, "workspaceSplit")
        button = window.findChild(QObject, "terminalLayoutButton")
        if split is None or button is None or not split.isVisible() or not button.isVisible():
            raise SystemExit("editor/terminal layout controls are not visible")
        original_side_by_side = bool(bridge.terminalSideBySide)
        button_clicks = [0]
        button.clicked.connect(lambda: button_clicks.__setitem__(0, button_clicks[0] + 1))
        click_point = button.mapToScene(QPointF(button.width() / 2, button.height() / 2))
        QTest.mouseClick(
            window,
            Qt.MouseButton.LeftButton,
            Qt.KeyboardModifier.NoModifier,
            QPoint(round(click_point.x()), round(click_point.y())),
        )
        QTest.qWait(80)
        app.processEvents()
        first_click_count = button_clicks[0]
        expected_orientation = Qt.Orientation.Vertical if original_side_by_side else Qt.Orientation.Horizontal
        if (
            bool(bridge.terminalSideBySide) == original_side_by_side
            or split.property("orientation") != expected_orientation
            or button_clicks[0] != 1
        ):
            raise SystemExit(
                "terminal placement control did not update editor/console orientation: "
                f"sideBySide={bridge.terminalSideBySide} orientation={split.property('orientation')} "
                f"buttonSignals={button_clicks[0]}"
            )
        QTest.qWait(550)
        app.processEvents()
        # A second window-level synthetic pointer can be dropped by Qt while
        # SplitView is rebuilding the scene after orientation changes. The
        # first leg above is a physical QTest click; invoke the same QML
        # control's click action for the reverse leg so its onClicked handler
        # and the restored geometry are both exercised deterministically.
        invoked = QMetaObject.invokeMethod(button, "click")
        if not invoked:
            bridge.setTerminalSideBySide(original_side_by_side)
            raise SystemExit("terminal layout button click action could not be invoked")
        QTest.qWait(80)
        app.processEvents()
        restored_orientation = (
            Qt.Orientation.Horizontal if original_side_by_side else Qt.Orientation.Vertical
        )
        if (
            bool(bridge.terminalSideBySide) != original_side_by_side
            or split.property("orientation") != restored_orientation
            or button_clicks[0] != 2
        ):
            bridge.setTerminalSideBySide(original_side_by_side)
            raise SystemExit(
                "terminal layout control could not restore the original arrangement: "
                f"initial={original_side_by_side} buttonSignals={first_click_count}->{button_clicks[0]} "
                f"window=({window.width()},{window.height()}) "
                f"sideBySide={bridge.terminalSideBySide} buttonVisible={button.isVisible()} "
                f"buttonEnabled={button.isEnabled()} buttonGeometry="
                f"({button.x():.1f},{button.y():.1f},{button.width():.1f},{button.height():.1f}) "
                f"orientation={split.property('orientation')}"
            )
        print(
            "terminal-layout direction=side-by-side|below toggle=ok restore=ok passed"
        )
    if exercise_artifact_open:
        if not sample_chat or view not in (None, "overview"):
            raise SystemExit("artifact-open preview requires --view overview --sample-chat")
        overview = window.findChild(QObject, "overviewPage")
        artifact = (
            overview.property("firstTaskArtifactButton")
            if overview is not None
            else None
        )
        expected_path = "gigaforge/ui/chat.py"
        if artifact is None or not artifact.isVisible() or not artifact.isEnabled():
            matches = [
                item.objectName() for item in window.findChildren(QQuickItem)
                if "artifact" in item.objectName().lower()
                or "report" in item.objectName().lower()
            ]
            print(
                "artifact-open-unavailable "
                f"overview={overview is not None} "
                f"found={artifact is not None} "
                f"visible={artifact.isVisible() if artifact is not None else False} "
                f"enabled={artifact.isEnabled() if artifact is not None else False} "
                f"mode={bridge.mode} page={window.property('activePage')} "
                f"reportFiles={len(bridge.events[-2].get('data', {}).get('files', [])) if len(bridge.events) > 1 else 0} "
                f"namedItems={matches}"
            )
            raise SystemExit("the first accepted task artifact is not available to open")
        invoked = QMetaObject.invokeMethod(
            artifact, "click", Qt.ConnectionType.DirectConnection
        )
        QTest.qWait(100)
        active_page = window.property("activePage")
        if not invoked or bridge.openPath != expected_path or active_page != "files":
            raise SystemExit(
                "opening a task artifact did not select its file and open the project editor"
            )
        print(f"artifact-open path={bridge.openPath} page={active_page} invoked={invoked}")
    if context_tab:
        for name in ("contextTaskTitleText", "contextTaskPromptText", "contextTaskStatusText"):
            item = window.findChild(QQuickItem, name)
            if item is not None:
                print(
                    f"context-item name={name} visible={item.isVisible()} "
                    f"text={item.property('text')!r} "
                    f"geometry=({item.x():.1f},{item.y():.1f},{item.width():.1f},{item.height():.1f})"
                )
    # Artifact-open checks navigate to the editor. Bring the chat page back
    # before exercising its own scroll affordance in a combined audit run.
    if exercise_scroll and window.property("activePage") != "forge":
        window.setProperty("activePage", "forge")
        QTest.qWait(100)
    transcript = window.findChild(QQuickItem, "chatTranscript")
    if transcript is not None and (
        scroll_top or expand_actions or expand_action_details or exercise_scroll
    ):
        transcript.setProperty("followTail", False)
        QMetaObject.invokeMethod(
            transcript, "positionViewAtBeginning", Qt.ConnectionType.DirectConnection
        )
        QTest.qWait(60)
    if expand_actions or expand_action_details:
        window.setProperty("expandedToolGroups", {"1": True})
        # Let the delegate-height animation finish before capturing a frame;
        # sampling mid-transition makes the later response appear to overlap.
        QTest.qWait(220)
    if expand_action_details:
        window.setProperty("expandedActionDetails", {
            "1:0": True,
            "3:0": True,
            "4:0": True,
            "5:0": True,
            "6:0": True,
            "7:file:0": True,
        })
        QTest.qWait(220)
    if (sample_chat or sample_plain_chat) and transcript is not None and (
        scroll_top or expand_actions or expand_action_details or exercise_scroll
    ):
        rows_value = window.property("chatTranscriptEvents")
        rows = rows_value.toVariant() if hasattr(rows_value, "toVariant") else rows_value
        print(
            "chat-preview "
            f"events={len(bridge.events)} "
            f"rows={len(rows or [])} "
            f"delegates={transcript.property('count')} "
            f"contentY={transcript.property('contentY'):.1f} "
            f"atYBeginning={transcript.property('atYBeginning')} "
            f"contentHeight={transcript.property('contentHeight'):.1f} "
            f"viewport={transcript.property('height'):.1f}"
        )
    if exercise_scroll:
        scroll_button = window.findChild(QObject, "scrollToLatestButton")
        button_visible = bool(scroll_button.property("visible")) if scroll_button is not None else False
        at_end_before = bool(transcript.property("atYEnd")) if transcript is not None else True
        content_height = float(transcript.property("contentHeight")) if transcript is not None else 0.0
        viewport_height = float(transcript.property("height")) if transcript is not None else 0.0
        overflows = content_height > viewport_height + 1.0
        print(
            "scroll-preview "
            f"buttonFound={scroll_button is not None} buttonVisible={button_visible} "
            f"atYEnd={at_end_before} "
            f"contentY={transcript.property('contentY') if transcript is not None else 'n/a'} "
            f"contentHeight={content_height:.1f} viewport={viewport_height:.1f} "
            f"overflows={overflows}"
        )
        if transcript is None or scroll_button is None:
            raise SystemExit("chat transcript or scroll-to-latest button was not found")
        if not overflows:
            if button_visible:
                raise SystemExit("scroll-to-latest button is visible although the transcript fits")
            print("scroll-button hidden because the transcript fits the viewport passed")
        else:
            if at_end_before or not button_visible:
                raise SystemExit("scroll-to-latest button is not visible when the transcript is away from its end")
            invoked = QMetaObject.invokeMethod(scroll_button, "click", Qt.ConnectionType.DirectConnection)
            QTest.qWait(320)
            at_end = bool(transcript.property("atYEnd"))
            print(
                "scroll-button "
                f"invoked={invoked} atYEnd={at_end} visibleAfter={scroll_button.property('visible')} "
                f"contentY={transcript.property('contentY'):.1f} "
                f"originY={transcript.property('originY'):.1f} "
                f"contentHeight={transcript.property('contentHeight'):.1f} "
                f"viewport={transcript.property('height'):.1f}"
            )
            if not invoked or not at_end:
                raise SystemExit("scroll-to-latest button did not return the transcript to the end")

    # Verify the theme actually took effect.  Without this the script happily
    # reports three identical frames as three themes -- which it did.
    expected = {
        "pearl": (231, 239, 243),
        "graphite": (7, 11, 18),
        "verdant": (8, 32, 29),
        "jubilee": (3, 11, 20),
    }[theme]
    painted = _field_colour(window)
    if painted is not None and max(abs(a - b) for a, b in zip(painted, expected)) > 12:
        raise SystemExit(
            f"theme {theme!r} did not apply: field is {painted}, expected ~{expected}"
        )

    if not capture_screenshot:
        return {
            "size": [width, height],
            "field_renderer": field_renderer,
            "field_scale": round(field_scale, 3),
            "field_estimated_pixels": field_pixels,
            "core_renderers": visible_core_renderers,
            "core_diagnostics": visible_core_diagnostics,
            "field": painted,
            "distinct_colours": 0,
            "structural": 0,
            "lowest_structural": None,
            "lowest_structural_colour": None,
            "structural_colours": [],
        }

    # Capture only this QML window. A screen-level fallback can silently return
    # another foreground app when the native window ID is unavailable.
    image = window.grabWindow() if hasattr(window, "grabWindow") else None
    if image is None or image.isNull():
        raise SystemExit("could not grab a frame from the QML window")

    # ``grabWindow`` returns a QPixmap; ``pixelColor`` lives on QImage.
    if hasattr(image, "toImage"):
        image = image.toImage()
    image.save(str(out))
    return summarise(
        image, field_renderer, field_scale, field_pixels,
        visible_core_renderers, visible_core_diagnostics
    )


def summarise(
    image,
    field_renderer: str = "unknown",
    field_scale: float = 0,
    field_pixels: int = 0,
    core_renderers: list[str] | None = None,
    core_diagnostics: list[dict] | None = None,
) -> dict:
    """Report what the frame can actually answer, and nothing it cannot.

    **A screenshot cannot measure text contrast.**  There is no way to tell a
    9px label from a 1px decorative border by looking at pixels, and the first
    two versions of this function tried: taking every colour above a size
    threshold and reporting the minimum contrast gave 1.00 on a *correct*
    palette, because a radial gradient and a hairline border both produce large
    areas one step from the field.  Raising the threshold until the number
    looked plausible would have been fitting the metric to the answer -- the
    same defect as the old ``test_the_soft_tints_stay_light``, which compared a
    tint against the wrong colour and so never failed.

    So this reports:

    * **the field colour actually painted** -- the wiring check.  If the theme
      did not apply, this is the wrong colour and the caller fails.
    * **the structural colours** (>=0.5% of the frame) with their contrast, as
      *information*, labelled as including decoration.  ``lowest_structural``
      is the least-contrasting large area on the frame; it is usually a border
      or a gradient stop, and it is not a text measurement.

    The per-token floor is asserted by ``tests/test_qml_tokens.py``, which knows
    which colour is text because the file says so.  This script is the wiring
    check beside it, not a replacement for it.
    """
    width, height = image.width(), image.height()
    counts: Counter[tuple[int, int, int]] = Counter()
    for y in range(0, height, 2):
        for x in range(0, width, 2):
            colour = image.pixelColor(x, y)
            counts[(colour.red(), colour.green(), colour.blue())] += 1

    total = sum(counts.values())
    background = counts.most_common(1)[0][0]
    threshold = max(1, int(total * 0.005))
    structural = [(c, n) for c, n in counts.items() if n >= threshold and c != background]

    lowest = None
    for colour, _ in structural:
        ratio = _contrast(colour, background)
        if lowest is None or ratio < lowest[1]:
            lowest = (colour, ratio)

    return {
        "size": [width, height],
        "field_renderer": field_renderer,
        "field_scale": round(field_scale, 3),
        "field_estimated_pixels": field_pixels,
        "core_renderers": core_renderers or [],
        "core_diagnostics": core_diagnostics or [],
        "distinct_colours": len(counts),
        "field": background,
        "structural": len(structural),
        # Named for what it is: the least-contrasting large area, decoration
        # included.  Not "min_contrast", which would claim a text measurement.
        "lowest_structural": round(lowest[1], 2) if lowest else None,
        "lowest_structural_colour": lowest[0] if lowest else None,
        "structural_colours": sorted(
            ((c, n, round(_contrast(c, background), 2)) for c, n in structural),
            key=lambda t: -t[1],
        )[:8],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--theme", default="pearl", choices=["pearl", "graphite", "verdant", "jubilee"]
    )
    parser.add_argument("--density", default="airy", choices=["airy", "compact"])
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument(
        "--view",
        default=None,
        choices=["overview", "forge", "agents", "monitoring", "settings", "files", "explore", "orchestrate"],
        help="Open a specific QML page in the offline preview.",
    )
    parser.add_argument(
        "--sample-chat",
        action="store_true",
        help="Render a local Agent task with user, actions, sources and final result card.",
    )
    parser.add_argument(
        "--sample-goal",
        action="store_true",
        help="Render a local Goal run with the same task report and action sequence.",
    )
    parser.add_argument(
        "--sample-plain-chat",
        action="store_true",
        help="Render a normal conversation without the task result card.",
    )
    parser.add_argument(
        "--no-screenshot",
        action="store_true",
        help="Inspect runtime renderer and task state without capturing a screen.",
    )
    parser.add_argument(
        "--floating-chat",
        action="store_true",
        help="Open the movable workspace-chat panel in the offline preview.",
    )
    parser.add_argument(
        "--scroll-top",
        action="store_true",
        help="Keep the transcript at its first message for inspection.",
    )
    parser.add_argument(
        "--expand-actions",
        action="store_true",
        help="Open the sample agent-action group for visual inspection.",
    )
    parser.add_argument(
        "--expand-action-details",
        action="store_true",
        help="Open sample thought, write and terminal details for inspection.",
    )
    parser.add_argument(
        "--exercise-scroll",
        action="store_true",
        help="Click the scroll-to-latest control and assert that it reaches the end.",
    )
    parser.add_argument(
        "--context-tab",
        choices=["task", "project", "memory", "history"],
        help="Select a live-context tab in the offline preview.",
    )
    parser.add_argument(
        "--sample-context-history",
        action="store_true",
        help="Render representative saved-goal cards in the offline preview.",
    )
    parser.add_argument(
        "--sample-context-memory",
        action="store_true",
        help="Render one temporary SQLite memory result in the offline preview.",
    )
    parser.add_argument(
        "--exercise-artifact-open",
        action="store_true",
        help="Open the first accepted task artifact in the offline project editor.",
    )
    parser.add_argument(
        "--open-editor-file",
        help="Open a workspace-relative text file in the offline editor preview (requires --view files).",
    )
    parser.add_argument(
        "--exercise-editor-find",
        action="store_true",
        help="Exercise the editor find, next and previous controls (requires --open-editor-file).",
    )
    parser.add_argument(
        "--assert-task-result-card-scope",
        action="store_true",
        help="Verify result cards appear only for Agent/Goal reports, including a legacy chat report.",
    )
    parser.add_argument(
        "--expand-task-checks",
        action="store_true",
        help="Open actual verifier results on a sample Agent/Goal card (requires --view forge).",
    )
    parser.add_argument(
        "--exercise-task-artifact-open",
        action="store_true",
        help="Open a file from the task result card in the project editor (requires --view forge).",
    )
    parser.add_argument(
        "--exercise-context-artifact-open",
        action="store_true",
        help="Open the first task artifact from the live context pane (requires a sample task on overview).",
    )
    parser.add_argument(
        "--sample-subagents",
        action="store_true",
        help="Include completed subagent events in the offline Agent/Goal preview.",
    )
    parser.add_argument(
        "--assert-overview-team-scope",
        action="store_true",
        help="Verify overview team nodes match actual runtime participants and stay hidden in Chat.",
    )
    parser.add_argument(
        "--exercise-composer-modes",
        action="store_true",
        help="Switch Chat/Agent/Goal and exercise the disabled-runtime Goal preparation action offline.",
    )
    parser.add_argument(
        "--exercise-field-interactions",
        action="store_true",
        help="Send a real QML-window click and verify it creates a LivingField pulse.",
    )
    parser.add_argument(
        "--exercise-agent-network",
        action="store_true",
        help="Click Graph/Flow/Tasks in the Agent workspace and verify each live panel is revealed.",
    )
    parser.add_argument(
        "--gpu-pipeline-stage",
        choices=("composite", "raw"),
        default="composite",
        help="Render the native GPU field before or after post-processing.",
    )
    parser.add_argument(
        "--exercise-workspace-split",
        action="store_true",
        help="Drag the Agent workspace splitter and verify the new panel width is saved.",
    )
    parser.add_argument(
        "--exercise-terminal-layout",
        action="store_true",
        help="Toggle the editor/terminal split direction and verify the layout returns to its original state.",
    )
    parser.add_argument(
        "--exercise-task-progress",
        action="store_true",
        help="Move a sample task back to its live verification step and confirm the phase strip updates.",
    )
    parser.add_argument("--out", default="/tmp/qml.png")
    args = parser.parse_args()

    result = render(
        args.theme,
        args.density,
        args.width,
        args.height,
        Path(args.out),
        view=args.view,
        sample_chat=args.sample_chat,
        sample_goal=args.sample_goal,
        sample_plain_chat=args.sample_plain_chat,
        floating_chat=args.floating_chat,
        scroll_top=args.scroll_top,
        expand_actions=args.expand_actions,
        expand_action_details=args.expand_action_details,
        exercise_scroll=args.exercise_scroll,
        context_tab=args.context_tab,
        sample_context_history=args.sample_context_history,
        sample_context_memory=args.sample_context_memory,
        exercise_artifact_open=args.exercise_artifact_open,
        open_editor_file=args.open_editor_file,
        exercise_editor_find=args.exercise_editor_find,
        assert_task_result_card_scope=args.assert_task_result_card_scope,
        expand_task_checks=args.expand_task_checks,
        exercise_task_artifact_open=args.exercise_task_artifact_open,
        exercise_context_artifact_open=args.exercise_context_artifact_open,
        sample_subagents=args.sample_subagents,
        assert_overview_team_scope=args.assert_overview_team_scope,
        exercise_composer_modes=args.exercise_composer_modes,
        exercise_field_interactions=args.exercise_field_interactions,
        exercise_agent_network=args.exercise_agent_network,
        gpu_pipeline_stage=args.gpu_pipeline_stage,
        exercise_workspace_split=args.exercise_workspace_split,
        exercise_terminal_layout=args.exercise_terminal_layout,
        exercise_task_progress=args.exercise_task_progress,
        capture_screenshot=not args.no_screenshot,
    )
    if args.no_screenshot:
        print(f"runtime-only theme={args.theme} size={result['size']} field={result['field']}")
        print(
            f"field_renderer={result['field_renderer']} scale={result['field_scale']} "
            f"estimated_pixels={result['field_estimated_pixels']}"
        )
        print(f"living_core_renderers={result['core_renderers']}")
        print(f"living_core_diagnostics={result['core_diagnostics']}")
        return 0
    print(f"theme={args.theme} size={result['size']} colours={result['distinct_colours']}")
    print(
        f"field_renderer={result['field_renderer']} scale={result['field_scale']} "
        f"estimated_pixels={result['field_estimated_pixels']}"
    )
    print(f"living_core_renderers={result['core_renderers']}")
    print(f"living_core_diagnostics={result['core_diagnostics']}")
    print(f"field={result['field']} structural={result['structural']}")
    print(
        f"lowest_structural={result['lowest_structural']} "
        f"({result['lowest_structural_colour']}) -- decoration included, not a text measure"
    )
    for colour, count, ratio in result["structural_colours"]:
        print(f"  {colour}  {count:6d}px  {ratio:.2f}")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
