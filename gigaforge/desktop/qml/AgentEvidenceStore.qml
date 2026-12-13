import QtQml
import "AgentEvidence.js" as Evidence

// One store per application window. Publish the latest complete state once per
// event-loop turn, without retaining an extra copy of raw commands or tool data.
QtObject {
    id: root
    objectName: "agentEvidenceStore"
    required property QtObject source
    property var current: Evidence.snapshot([], [], false)
    property int revision: 0

    // Snapshot the role rows on their dedicated notification; ordinary tool
    // events don't need to serialize and compare the entire catalog again.
    readonly property var catalog: source ? source.agents.slice() : []
    readonly property bool running: !!source && source.running
    property bool scheduled: false

    function request() {
        if (!scheduled) {
            scheduled = true
            Qt.callLater(root.refresh)
        }
    }

    function refresh() {
        scheduled = false
        if (!source)
            return
        current = Evidence.snapshot(source.events, catalog, running)
        ++revision
    }

    onSourceChanged: request()
    onCatalogChanged: request()
    onRunningChanged: request()
    readonly property Connections notifications: Connections {
        target: root.source
        // Event notifications always win, including replacements at the 250-row cap.
        function onEventsChanged() { root.request() }
    }
}
