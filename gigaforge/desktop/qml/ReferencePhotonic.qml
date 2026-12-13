import QtQuick
import QtWebEngine

// Optional local-only renderer. Do not import QtWebEngine in LivingField itself:
// absence of the module must not prevent the native workspace from starting.
Item {
    id: layer
    property var fieldHost: null
    property bool usable: false
    property bool failed: false
    property string failureReason: "reference-failed"
    function fail(reason) {
        failureReason = reason
        failed = true
        usable = false
        console.warn("Jubilee photonic fallback:", reason)
    }
    property bool loaded: false
    property bool pending: false
    property int pendingTicks: 0
    property int startupTicks: 0
    property string rendererName: "Reference · starting"
    objectName: "referencePhotonicLayer"
    property real referencePhase: 0
    property real referencePulse: 0
    property string referenceTint: ""
    property string compositionFocus: ""
    property string compositionMode: ""
    property var compositionGains: ({})
    property var harmoniaStats: null
    property int staticPolls: 0
    property real referenceLod: 1
    property string lastSnapshot: ""
    property bool lastSnapshotActive: true
    readonly property bool hostActive: !!fieldHost && fieldHost.active && fieldHost.visible && fieldHost.windowActive
    enabled: false
    focus: false

    function submit() {
        if (failed || !fieldHost || !loaded) return
        if (pending) {
            if (!hostActive) { pendingTicks = 0; return }
            if (++pendingTicks > 40) fail("javascript-timeout")
            return
        }
        // Send one pause, then stop serializing geometry in the background.
        if (!hostActive && !lastSnapshotActive) return
        const snapshot = fieldHost.photonicSnapshot()
        const payload = JSON.stringify(snapshot)
        // Static fields need no repeated repaint; still poll health while moving.
        const unchanged = usable && payload === lastSnapshot
        if (!unchanged) staticPolls = 0
        if (unchanged && (!snapshot.motion || snapshot.active === false) && ++staticPolls > 3) return
        lastSnapshot = payload
        lastSnapshotActive = snapshot.active !== false
        pending = true; pendingTicks = 0
        // The serialized payload is data, never concatenated source from a user.
        const script = unchanged ? "JSON.stringify(window.GFPhotonicHost.report())"
            : "JSON.stringify(window.GFPhotonicHost.update(" + payload + "))"
        web.runJavaScript(script, function(result) {
            pending = false
            if (failed) return
            try {
                const report = JSON.parse(String(result))
                if (report.error) { fail(report.performance && report.performance.halted && report.error === "sustained-render-overload" ? "render-overload" : "photonic-render-error"); return }
                if (report.ok) {
                    usable = true
                    rendererName = "Reference · " + report.renderer + (report.performance ? " · " + report.performance.effective : "")
                    referencePhase = Number(report.phase) || 0
                    referencePulse = report.semantic ? Number(report.semantic.pulse) || 0 : referencePhase
                    referenceTint = report.semantic ? String(report.semantic.tint || "") : ""
                    referenceLod = Number(report.lod) || 1
                    compositionFocus = report.attention ? String(report.attention.primary || "") : ""
                    compositionMode = report.attention ? String(report.attention.mode || "") : ""
                    compositionGains = report.composition || ({})
                    harmoniaStats = report.harmonia || null
                } else if (hostActive && ++startupTicks > 100) fail("no-first-frame")
            } catch (e) { fail("invalid-render-report") }
        })
    }

    WebEngineProfile { id: isolatedProfile; offTheRecord: true }
    WebEngineView {
        id: web
        anchors.fill: parent
        profile: isolatedProfile
        url: Qt.resolvedUrl("photonic/reference-field.html")
        backgroundColor: "transparent"
        enabled: false
        focus: false
        settings.localContentCanAccessRemoteUrls: false
        settings.localContentCanAccessFileUrls: true
        settings.javascriptCanOpenWindows: false
        settings.webGLEnabled: true
        onLoadingChanged: function(info) {
            if (info.status === WebEngineView.LoadSucceededStatus) {
                layer.loaded = true
                layer.submit()
            } else if (info.status === WebEngineView.LoadFailedStatus) {
                layer.fail("local-page-load-error")
            }
        }
        onRenderProcessTerminated: function(status, code) {
            layer.fail("webengine-process-terminated")
        }
        onNavigationRequested: function(request) {
            if (String(request.url) !== String(Qt.resolvedUrl("photonic/reference-field.html")))
                request.reject()
        }
    }
    Timer {
        interval: 150
        repeat: true
        running: !layer.failed
        onTriggered: {
            if (!layer.loaded && layer.hostActive && ++layer.startupTicks > 150) layer.fail("local-page-timeout")
            layer.submit()
        }
    }
}
