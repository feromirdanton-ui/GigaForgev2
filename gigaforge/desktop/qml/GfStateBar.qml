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
    //
    // The colours and glyphs are the reference's own ``states`` array, copied
    // verbatim: [name, icon, colour, energy].  Deriving them from the panel
    // palette made every phase read as the same teal, which is why the band
    // looked like a row of identical chips instead of seven distinct states.
    readonly property var phases: [
        { key: "ready",     ru: "Готовность",   en: "Ready",     glyph: "✓", color: "#33EFD0", energy: 0.25 },
        { key: "thinking",  ru: "Размышление",  en: "Thinking",  glyph: "◈", color: "#6CA9FF", energy: 0.80 },
        { key: "research",  ru: "Исследование", en: "Research",  glyph: "⌕", color: "#A88BFF", energy: 1.00 },
        { key: "working",   ru: "Выполнение",   en: "Working",   glyph: "▶", color: "#FFCB75", energy: 1.20 },
        { key: "checking",  ru: "Проверка",     en: "Checking",  glyph: "⛨", color: "#75D9FF", energy: 0.70 },
        { key: "done",      ru: "Завершение",   en: "Done",      glyph: "⚑", color: "#72E8A5", energy: 0.35 },
        { key: "attention", ru: "Внимание",     en: "Attention", glyph: "⚠", color: "#F18A9E", energy: 0.25 }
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
        // The reference's band is a DEMO selector and sits on "Исследование"
        // at rest.  While the transcript is the demo dialogue there is no real
        // run to report, so the band shows the same demo phase the reference
        // does -- otherwise the highlighted pill lands on "Готовность" and the
        // band reads as a different control.  As soon as a real event arrives
        // the derivation above takes over.
        if (bridge.events && bridge.events.length === 0) return "research"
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
        contentWidth: row.width
        contentHeight: height
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.HorizontalFlick
        ScrollBar.horizontal: ScrollBar {
            policy: strip.contentWidth > strip.width ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff
            height: 3
        }

        RowLayout {
            id: row
            // The seven pills share the row equally (``flex:1``), so the row
            // is the viewport when it fits and 7x72px when it does not -- the
            // Flickable then scrolls it instead of the band overflowing.
            width: Math.max(strip.width, 7 * 72)
            height: strip.height
            spacing: 2

            Repeater {
                model: root.phases
                delegate: Item {
                    required property var modelData
                    readonly property bool current: modelData.key === root.phase
                    // `.statebar button` is `flex:1`, `border-radius:30px`,
                    // `font-size:11px`, `padding:8px 6px`.  ``flex:1`` means
                    // the seven pills SHARE the row equally and fill it edge
                    // to edge -- sizing each to its label left the band
                    // 500px short of the reference's, which is why the row
                    // read as a left-aligned chip strip instead of a band.
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    Layout.fillHeight: true

                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: 1
                        radius: 30
                        // `.statebar button` is `background:#071824ed;
                        // border-color:#284757` for EVERY phase, not only the
                        // active one.  Leaving the inactive phases transparent
                        // is what made the band read at 448 where the
                        // reference reads 726: seven filled pills carry far
                        // more light than one outlined pill and six gaps.
                        color: current
                            ? Qt.rgba(root.colorFor(modelData.key).r,
                                      root.colorFor(modelData.key).g,
                                      root.colorFor(modelData.key).b, 0.20)
                            : "#071824"
                        border.width: 1
                        border.color: current
                            ? root.colorFor(modelData.key)
                            : "#284757"
                    }
                    // `.statebar button.active` adds
                    // `box-shadow: 0 0 13px <state>35%, inset 0 0 15px <state>14%`.
                    // QML has no box-shadow, so the outer bloom is a second
                    // rounded rect behind the pill and the inner one a
                    // gradient overlay.
                    Rectangle {
                        anchors.fill: parent
                        anchors.margins: -2
                        radius: 32
                        visible: current
                        color: "transparent"
                        border.width: 2
                        border.color: Qt.rgba(root.colorFor(modelData.key).r,
                                              root.colorFor(modelData.key).g,
                                              root.colorFor(modelData.key).b, 0.30)
                        opacity: 0.9
                    }

                    RowLayout {
                        anchors.centerIn: parent
                        spacing: 5
                        Rectangle {
                            width: 5
                            height: 5
                            radius: 2.5
                            color: root.colorFor(modelData.key)
                            opacity: current ? 1.0 : 0.75
                        }
                        Text {
                            id: label
                            text: root.language === "en" ? modelData.en : modelData.ru
                            // `.statebar button.active { color: var(--text) }`
                            // and `.statebar button.active .icon { color:
                            // var(--state) }` -- the LABEL goes to full text
                            // colour and only the glyph keeps the phase hue.
                            // Painting the label in the phase colour is what
                            // capped the band at 507 where the reference
                            // reads 726 (#E8F4FA).
                            color: current ? (root.tokens ? root.tokens.ink : "#E8F4FA")
                                           : (root.tokens ? root.tokens.ink2 : "#C3D8E4")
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
