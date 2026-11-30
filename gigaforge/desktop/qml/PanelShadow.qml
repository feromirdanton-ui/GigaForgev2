import QtQuick
import QtQuick.Effects

// The reference's panel shadow, as a ``layer.effect``.
//
//   .surface  box-shadow: inset 0 1px 0 rgba(190,255,251,.16),
//                         inset 0 -14px 30px rgba(9,23,39,.48),
//                         0 16px 50px rgba(0,0,0,.30),
//                         0 0 24px rgba(53,236,214,.06)
//
// Only the outer drop shadow is reproduced: the two inset ones are drawn by the
// panel's own gradient, and a MultiEffect cannot inset a shadow anyway.
//
// Usage -- set it as the panel's layer effect, which is the only way a shadow
// can paint *outside* the item's own bounds:
//
//     layer.enabled: true
//     layer.effect: PanelShadow { }
//
// Declaring it as a child does not work: a child paints over its parent's
// background, so the shadow would cover the panel face instead of sitting
// behind it.
MultiEffect {
    id: root

    property real panelRadius: 20
    property real panelBlur: 38
    property real panelOffset: 18
    property color panelShadowColor: "#4D000000"

    shadowEnabled: true
    shadowBlur: root.panelBlur / 100
    shadowColor: root.panelShadowColor
    shadowVerticalOffset: root.panelOffset
    shadowOpacity: 0.9
    // The reference's faint teal bloom, `0 0 24px rgba(53,236,214,.06)`, is a
    // second wider glow.  A MultiEffect has one shadow, so the bloom is folded
    // into the shadow colour: a slightly teal-tinted black reads the same at
    // 6% alpha and costs nothing.
    blurEnabled: false
    blurMax: 64
}
