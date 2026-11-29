import QtQuick
import QtQuick.Controls

// The one button in the product.
//
// Every hand-rolled ``Button`` in this tree re-implemented the same four lines
// of background and forgot at least one state.  A count of the tree before this
// file existed: 69 ``Button`` blocks, ``pressed`` mentioned 3 times, ``focus``
// 10, ``hover`` 86 -- so most buttons had no pressed feedback, and a keyboard
// user could not see where they were.  The reference (Jubilee v20) defines the
// five states once, in CSS, and every control inherits them:
//
//     button:hover        { background: var(--soft); border-color: var(--line) }
//     button:focus-visible{ outline: 2px solid var(--accent); outline-offset: 3px }
//     button:active       { transform: translateY(1px) }
//     button:disabled     { opacity: .4; cursor: not-allowed }
//
// This component is that rule set, in QML, with the states named so a test can
// assert them: ``hovered``, ``pressed``, ``activeFocus``, ``enabled``, and the
// checked/selected state for toggles.
//
// The five states, and what each one changes:
//
//   rest      surface fill, hairline border
//   hover     one step brighter fill, stronger border
//   pressed   the fill darkens again and the label drops 1px
//   focus     a 2px accent ring, offset outside the border (never a colour swap,
//             so it is visible on every fill including the accent one)
//   disabled  the whole control at 40% opacity, and it stops taking clicks
//
// ``variant`` picks the fill: ``ghost`` (default, transparent), ``soft``
// (surface), ``primary`` (accent fill with ``actionInk`` text), ``danger``.
// The text colour is always a ``*Ink`` token, never the fill token -- that is
// the split ThemeTokens.qml documents, and it is what keeps the label readable
// on the accent fill in all four themes.
Button {
    id: root

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    property string variant: "ghost"
    property string glyph: ""
    property string glyphFamily: bridge.iconFontFamily
    property int glyphSize: 16
    property bool compactButton: false
    property int radiusToken: themeTokens.radiusControl

    readonly property bool isPrimary: variant === "primary"
    readonly property bool isDanger: variant === "danger"
    readonly property bool isSoft: variant === "soft"

    // ── the five states, resolved once ──────────────────────────────────────
    readonly property color restFill: isPrimary ? themeTokens.primary
        : isDanger ? themeTokens.red
        : isSoft ? themeTokens.surface
        : "transparent"
    readonly property color hoverFill: isPrimary ? themeTokens.primaryDeep
        : isDanger ? themeTokens.redInk
        : isSoft ? themeTokens.surface2
        : themeTokens.surface2
    readonly property color pressFill: isPrimary ? themeTokens.primaryDeep
        : isDanger ? themeTokens.redInk
        : isSoft ? themeTokens.surface3
        : themeTokens.surface3
    readonly property color restBorder: isPrimary || isDanger ? "transparent" : themeTokens.line
    readonly property color hoverBorder: isPrimary || isDanger ? "transparent" : themeTokens.lineStrong
    readonly property color labelInk: isPrimary || isDanger ? themeTokens.actionInk
        : checked ? themeTokens.primaryInk
        : themeTokens.ink2

    // A pressed control moves down by one pixel, as the reference does with
    // ``transform: translateY(1px)``.  It is a translation of the content, not
    // of the hit area, so the click target does not move under the pointer.
    readonly property int pressOffset: pressed && enabled ? 1 : 0

    implicitHeight: compactButton ? 28 : 34
    implicitWidth: Math.max(implicitBackgroundWidth + leftInset + rightInset,
                            implicitContentWidth + leftPadding + rightPadding)
    leftPadding: compactButton ? 9 : 12
    rightPadding: compactButton ? 9 : 12
    topPadding: 0
    bottomPadding: 0
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    opacity: enabled ? 1.0 : 0.4

    Accessible.role: Accessible.Button
    Accessible.name: text.length > 0 ? text : glyph
    Accessible.onPressAction: if (enabled) root.clicked()

    background: Rectangle {
        radius: root.radiusToken
        color: !root.enabled ? root.restFill
            : root.pressed ? root.pressFill
            : root.hovered ? root.hoverFill
            : root.restFill
        border.width: 1
        border.color: !root.enabled ? root.restBorder
            : root.hovered || root.pressed ? root.hoverBorder
            : root.restBorder

        // The focus ring is drawn outside the border and never replaces a fill,
        // so it stays visible on the accent fill where a colour swap would not.
        Rectangle {
            anchors.fill: parent
            anchors.margins: -3
            radius: parent.radius + 3
            color: "transparent"
            border.width: 2
            border.color: themeTokens.primary
            visible: root.activeFocus && root.enabled
        }
    }

    contentItem: Item {
        implicitWidth: row.implicitWidth
        implicitHeight: row.implicitHeight
        y: root.pressOffset

        Row {
            id: row
            anchors.centerIn: parent
            spacing: root.glyph.length > 0 && root.text.length > 0 ? 7 : 0

            Text {
                visible: root.glyph.length > 0
                text: root.glyph
                color: root.labelInk
                font.family: root.glyphFamily
                font.pixelSize: root.glyphSize
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                visible: root.text.length > 0
                text: root.text
                color: root.labelInk
                font.family: themeTokens.text
                font.pixelSize: root.compactButton ? 11 : 12
                font.bold: root.isPrimary || root.checked
                anchors.verticalCenter: parent.verticalCenter
            }
        }
    }
}
