import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// The reference's ``statebar``: seven named phases of a run, each with its own
// colour and "energy" level, driven by the same bridge signals the rest of the
// app already reads.  It is a *view* of state, not a second source of truth --
// ``phase`` is derived from bridge properties, so the bar can never disagree
// with the core.
//
// On narrow widths the row scrolls horizontally inside a Flickable with an
// explicit contentWidth, rather than overflowing its container: a horizontal
// scrollbar is acceptable, content painted outside the panel is not.
Item {
    id: root

    property var tokens
    property real textScale: 1.0
    property string language: "ru"

    // ── the seven phases ────────────────────────────────────────────────────
    // ``energy`` is what LivingCore consumes: 0.12 at rest, 0.9 while working.
    readonly property var phases: [
        { key: "ready",     ru: "Готовность",   en: "Ready",     energy: 0.12 },
        { key: "thinking",  ru: "Размышление",  en: "Thinking",  energy: 0.42 },
        { key: "research",  ru: "Исследование", en: "Research",  energy: 0.55 },
        { key: "working",   ru: "Выполнение",   en: "Working",   energy: 0.78 },
        { key: "checking",  ru: "Проверка",     en: "Checking",  energy: 0.66 },
        { key: "done",      ru: "Завершение",   en: "Done",      energy: 0.30 },
        { key: "attention", ru: "Внимание",     en: "Attention", energy: 0.90 }
    ]

    // Derived, never assigned: the bar reads the core, it does not own state.
    readonly property string phase: {
        if (!bridge) return "ready"
        if (bridge.terminalBusy) return "working"
        if (bridge.goalRuntimeRunning) return "research"
        if (bridge.running) {
            var p = Number(bridge.progressPercent || 0)
            if (p >= 100) return "checking"
            if (p > 0) return "working"
            return "thinking"
        }
        if (bridge.lastError) return "attention"
        if (bridge.lastSteps && bridge.lastSteps.length > 0) return "done"
        return "ready"
    }

    readonly property real energy: {
        for (var i = 0; i < phases.length; i++) {
            if (phases[i].key === phase) return phases[i].energy
        }
        return 0.12
    }

    function colorFor(key) {
        if (!tokens) return "#888888"
        switch (key) {
        case "attention": return tokens.fail
        case "done":      return tokens.mint
        case "checking":  return tokens.amber
        case "working":   return tokens.aqua
        case "research":  return tokens.aqua
        case "thinking":  return tokens.ink3
        default:          return tokens.ink4
        }
    }

    implicitHeight: 43
    // A Flickable's implicitWidth is its contentWidth, so without a zero
    // minimum the bar reported 587px (seven phases) and pushed its parent
    // 269px past the pane at 375.  The bar must be able to be narrower than
    // its content -- that is the whole point of the Flickable.
    implicitWidth: 0
    Layout.minimumWidth: 0
    Layout.fillWidth: true
    // Inside a ColumnLayout the bar has no intrinsic height of its own once
    // ``implicitHeight`` is overridden by the Flickable child, so it collapsed
    // to a sliver and the phases were cut off.  Pin the row height explicitly.
    Layout.preferredHeight: 43
    Layout.minimumHeight: 43
    Layout.maximumHeight: 43

    Flickable {
        id: strip
        anchors.fill: parent
        clip: true
        contentWidth: row.implicitWidth
        contentHeight: height
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalFlick
        ScrollBar.horizontal: ScrollBar {
            policy: strip.contentWidth > strip.width ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
            height: 3
        }

        RowLayout {
            id: row
            height: strip.height
            spacing: 2

            Repeater {
                model: root.phases
                delegate: Item {
                    required property var modelData
                    readonly property bool current: modelData.key === root.phase
                    // `.statebar button` is `flex:1`, `border-radius:30px`,
                    // `font-size:11px`, `padding:8px 6px`.
                    Layout.preferredWidth: Math.max(72, label.implicitWidth + 26)
                    Layout.fillHeight: true

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: 30
                        color: current ? Qt.rgba(root.colorFor(modelData.key).r,
                                                 root.colorFor(modelData.key).g,
                                                 root.colorFor(modelData.key).b, 0.16)
                                       : "transparent"
                        border.width: current ? 1 : 0
                        border.color: Qt.rgba(root.colorFor(modelData.key).r,
                                              root.colorFor(modelData.key).g,
                                              root.colorFor(modelData.key).b, 0.45)
                    }

                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 5
                        Rectangle {
                            width: 5
                            height: 5
                            radius: 2.5
                            color: root.colorFor(modelData.key)
                            opacity: current ? 1.0 : 0.45
                        }
                        Text {
                            id: label
                            text: root.language === "en" ? modelData.en : modelData.ru
                            color: current ? root.colorFor(modelData.key) : (root.tokens ? root.tokens.ink4 : "#888")
                            font.family: root.tokens ? root.tokens.mono : "monospace"
                            font.pixelSize: Math.round(11 * root.textScale)
                            font.bold: current
                        }
                    }
                }
            }
        }
    }
}
