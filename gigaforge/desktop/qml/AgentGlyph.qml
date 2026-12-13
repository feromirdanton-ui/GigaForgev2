import QtQuick
import "photonic/anatomy.js" as Anatomy

// Shared role/status marker. A role is stable across runtime status changes;
// unknown runtime roles deliberately use the generic glyph.
Canvas {
    id: glyph
    property var agent: ({})
    property bool statusMarker: false
    property color statusColor: "#a9bac8"
    readonly property var identity: Anatomy.agentIdentity(agent)
    readonly property string statusShape: agent && typeof agent.state === "string"
        ? Anatomy.evidenceStatusKind(agent.state) : Anatomy.statusKind(agent ? agent.status : "")
    onPaint: {
        const ctx = getContext("2d")
        ctx.reset()
        if (statusMarker)
            Anatomy.drawStatus(ctx, width, height, statusShape, statusColor.toString())
        else
            Anatomy.drawGlyph(ctx, width, height, identity.kind, identity.color)
    }
    onIdentityChanged: if (!statusMarker && visible) requestPaint()
    onStatusShapeChanged: if (statusMarker && visible) requestPaint()
    onStatusColorChanged: if (statusMarker && visible) requestPaint()
    onStatusMarkerChanged: if (visible) requestPaint()
    onWidthChanged: requestPaint()
    onHeightChanged: requestPaint()
    onVisibleChanged: if (visible) requestPaint()
}
