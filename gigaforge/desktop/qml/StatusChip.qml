import QtQuick

// A status chip: the reference's ``.pill``, in QML.
//
// The reference uses one pill for everything -- a border, a soft fill, 11px
// text -- and then colours it per status.  The colour is *information* here,
// not decoration: "verified" and "failed" must be distinguishable at a glance
// and readable as words.  So the foreground is always the tone's ``*Ink``
// token on the tone's ``*Tint``, which is the pair the badge audit in
// tests/test_qml_tokens.py measures.  Using the fill token as the label colour
// is the exact defect that made ``lime`` 1.84 on its own tint.
Item {
    id: root

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    property string text: ""
    property string tone: "neutral"
    property string glyph: ""
    property bool dot: false
    property bool outlined: false

    readonly property color toneInk: tone === "mint" ? themeTokens.mintInk
        : tone === "amber" ? themeTokens.amberInk
        : tone === "danger" ? themeTokens.redInk
        : tone === "accent" ? themeTokens.primaryInk
        : tone === "info" ? themeTokens.aquaInk
        : themeTokens.ink3
    readonly property color toneFill: tone === "mint" ? themeTokens.mintTint
        : tone === "amber" ? themeTokens.amberTint
        : tone === "danger" ? themeTokens.redTint
        : tone === "accent" ? themeTokens.primaryTint
        : tone === "info" ? themeTokens.aquaTint
        : themeTokens.surface2
    readonly property color toneEdge: tone === "mint" ? themeTokens.mint
        : tone === "amber" ? themeTokens.amber
        : tone === "danger" ? themeTokens.red
        : tone === "accent" ? themeTokens.primary
        : tone === "info" ? themeTokens.aqua
        : themeTokens.line

    implicitHeight: 22
    implicitWidth: row.implicitWidth + 18

    Rectangle {
        anchors.fill: parent
        radius: themeTokens.radiusPill
        color: root.outlined ? "transparent" : root.toneFill
        border.width: 1
        border.color: root.outlined ? root.toneEdge : Qt.rgba(root.toneEdge.r, root.toneEdge.g, root.toneEdge.b, 0.45)
    }

    Row {
        id: row
        anchors.centerIn: parent
        spacing: 6

        Rectangle {
            visible: root.dot
            width: 6
            height: 6
            radius: 3
            color: root.toneEdge
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            visible: root.glyph.length > 0
            text: root.glyph
            color: root.toneInk
            font.family: bridge.iconFontFamily
            font.pixelSize: 12
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: root.text
            color: root.toneInk
            font.family: themeTokens.text
            font.pixelSize: 11
            font.letterSpacing: 0.3
            anchors.verticalCenter: parent.verticalCenter
        }
    }
}
