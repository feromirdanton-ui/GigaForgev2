import QtQuick
import QtQuick.Layouts

Item {
    id: root
    objectName: "taskProgressStrip"

    property var host

    readonly property var phaseStates: {
        const events = bridge.events || []
        let taskStart = -1
        for (let index = 0; index < events.length; index++) {
            const row = events[index] || ({})
            if (row.kind === "command" && (row.data || ({})).role === "user")
                taskStart = index
        }

        const observed = {
            ready: taskStart >= 0,
            thinking: false,
            research: false,
            execution: false,
            verification: false,
            finish: false
        }
        let latestPhase = taskStart >= 0 ? "ready" : ""
        let failed = false
        let completed = false

        function setPhase(key) {
            if (key && Object.prototype.hasOwnProperty.call(observed, key)) {
                observed[key] = true
                latestPhase = key
            }
        }

        for (let index = Math.max(0, taskStart + 1); index < events.length; index++) {
            const row = events[index] || ({})
            const data = row.data || ({})
            const kind = String(row.kind || "")
            const eventName = String(data.event || "").toLowerCase()
            const name = [data.event, data.node, data.action_type, data.name]
                .filter(function(value) { return !!value })
                .join(" ").toLowerCase()
            const detail = String(data.command || data.path || data.summary || row.text || "").toLowerCase()

            // Subagent lifecycle is orthogonal to the main task phase. In
            // particular, a Researcher finishing late must not move a task
            // back from verification to research.
            if (kind === "step" && (eventName.indexOf("subagent.") === 0 || eventName.indexOf("subagents.") === 0))
                continue

            if (kind === "error") {
                failed = true
            } else if (kind === "thought") {
                setPhase("thinking")
            } else if (kind === "step") {
                if (["research", "search", "explor", "source", "browser"].some(function(value) {
                    return name.indexOf(value) >= 0 || detail.indexOf(value) >= 0
                })) {
                    setPhase("research")
                } else if (["verify", "validat", "test", "review", "check"].some(function(value) {
                    return name.indexOf(value) >= 0 || detail.indexOf(value) >= 0
                })) {
                    setPhase("verification")
                } else if (["act", "write", "edit", "terminal", "shell", "code"].some(function(value) {
                    return name.indexOf(value) >= 0 || detail.indexOf(value) >= 0
                })) {
                    setPhase("execution")
                } else {
                    setPhase("thinking")
                }
            } else if (kind === "tool") {
                if (["search", "browser", "research", "web"].some(function(value) {
                    return name.indexOf(value) >= 0
                })) {
                    setPhase("research")
                } else if (["test", "verify", "validator", "review"].some(function(value) {
                    return name.indexOf(value) >= 0 || detail.indexOf(value) >= 0
                })) {
                    setPhase("verification")
                } else if (["write", "edit", "patch", "terminal", "shell", "run"].some(function(value) {
                    return name.indexOf(value) >= 0
                })) {
                    const verificationCommand = ["pytest", "unittest", "test", "build", "lint"].some(function(value) {
                        return detail.indexOf(value) >= 0
                    })
                    setPhase(verificationCommand ? "verification" : "execution")
                    if (verificationCommand)
                        observed.verification = true
                } else if (["read", "list", "find", "grep", "glob"].some(function(value) {
                    return name.indexOf(value) >= 0
                })) {
                    setPhase("research")
                }
            } else if (kind === "say" && data.completion_report === true) {
                completed = true
                const checks = data.checks || []
                const verificationStatus = String(data.verification_status || "").toLowerCase()
                observed.verification = observed.verification
                    || checks.length > 0
                    || ["passed", "failed"].indexOf(verificationStatus) >= 0
                const reportStatus = String(data.status || verificationStatus).toLowerCase()
                failed = failed || ["failed", "blocked", "needs_attention", "error"].some(function(value) {
                    return reportStatus.indexOf(value) >= 0
                })
                if (failed) {
                    latestPhase = "verification"
                } else {
                    observed.finish = true
                    latestPhase = "finish"
                }
            }
        }

        const runStatus = String(bridge.lastRunStatus || "").toLowerCase()
        const runtimeFailed = ["failed", "blocked", "error", "needs_attention"].some(function(value) {
            return runStatus.indexOf(value) >= 0
        })
        if (runtimeFailed) {
            failed = true
        } else if (!completed && ["success", "succeeded", "completed", "done"].indexOf(runStatus) >= 0) {
            completed = true
            observed.finish = true
            latestPhase = "finish"
        }

        const isRunning = bridge.running || bridge.goalRuntimeRunning
        const activeStatusKey = failed ? "attention"
            : isRunning ? (latestPhase || "thinking")
            : completed ? "finish" : ""
        const definitions = [
            { key: "ready", label: root.host.tr("Готовность", "Ready"), icon: "plan" },
            { key: "thinking", label: root.host.tr("Размышление", "Thinking"), icon: "subagents" },
            { key: "research", label: root.host.tr("Исследование", "Research"), icon: "search" },
            { key: "execution", label: root.host.tr("Выполнение", "Execution"), icon: "code" },
            { key: "verification", label: root.host.tr("Проверка", "Verify"), icon: "results" },
            { key: "finish", label: root.host.tr("Завершение", "Finish"), icon: "artifact" }
        ]
        if (failed)
            definitions.push({ key: "attention", label: root.host.tr("Внимание", "Attention"), icon: "results" })
        return definitions.map(function(phase) {
            let state = observed[phase.key] ? "done" : "pending"
            if (phase.key === "attention" && failed)
                state = "attention"
            else if (phase.key === activeStatusKey)
                state = isRunning ? "active" : "done"
            return {
                key: phase.key,
                label: phase.label,
                icon: phase.icon,
                state: state
            }
        })
    }

    ThemeTokens {
        id: themeTokens
        themeName: bridge.appearanceTheme
        light: bridge.isLightTheme
        compact: bridge.density === "compact"
        motion: bridge.motionEnabled
    }

    RowLayout {
        anchors.fill: parent
        spacing: 5 * root.host.densityScale

        Repeater {
            model: root.phaseStates
            delegate: Rectangle {
                required property var modelData
                objectName: "taskPhase_" + modelData.key
                property string phaseState: modelData.state
                Layout.fillWidth: true
                Layout.fillHeight: true
                radius: themeTokens.radiusPill
                color: modelData.state === "active"
                    ? themeTokens.aquaTint
                    : modelData.state === "done" ? themeTokens.surface2 : "transparent"
                border.color: modelData.state === "active" ? themeTokens.lineStrong
                    : modelData.state === "attention" ? themeTokens.fail : themeTokens.lineSoft
                opacity: modelData.state === "pending" ? 0.66 : 1
                Accessible.role: Accessible.StaticText
                Accessible.name: modelData.label + " · "
                    + (modelData.state === "done" ? root.host.tr("завершено", "complete")
                        : modelData.state === "active" ? root.host.tr("выполняется", "in progress")
                        : modelData.state === "attention" ? root.host.tr("требует внимания", "needs attention")
                        : root.host.tr("ожидает", "pending"))

                Behavior on color {
                    ColorAnimation { duration: bridge.motionEnabled ? 170 : 0 }
                }
                Behavior on border.color {
                    ColorAnimation { duration: bridge.motionEnabled ? 170 : 0 }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 7 * root.host.densityScale
                    anchors.rightMargin: 7 * root.host.densityScale
                    spacing: 5 * root.host.densityScale

                    SmartIcon {
                        Layout.preferredWidth: 17 * root.host.densityScale
                        Layout.preferredHeight: 17 * root.host.densityScale
                        kind: modelData.icon
                        accent: modelData.state === "attention" ? themeTokens.fail
                            : modelData.state === "done" ? themeTokens.mint
                            : modelData.state === "active" ? themeTokens.aqua : themeTokens.ink4
                        selected: modelData.state === "active"
                        ring: "transparent"
                    }
                    Text {
                        text: modelData.label
                        color: modelData.state === "attention" ? themeTokens.fail
                            : modelData.state === "active" ? themeTokens.ink
                            : modelData.state === "done" ? themeTokens.ink2 : themeTokens.ink4
                        font.family: themeTokens.text
                        font.pixelSize: Math.round(9 * root.host.textScale)
                        font.bold: modelData.state === "active"
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                    }
                    Item {
                        visible: modelData.state === "done" || modelData.state === "attention"
                        Layout.preferredWidth: 12 * root.host.densityScale
                        Layout.preferredHeight: 12 * root.host.densityScale
                        Rectangle {
                            visible: modelData.state === "done"
                            x: 1.2 * root.host.densityScale
                            y: 5.1 * root.host.densityScale
                            width: 4.3 * root.host.densityScale
                            height: 1.5 * root.host.densityScale
                            radius: height / 2
                            rotation: 45
                            color: themeTokens.mint
                        }
                        Rectangle {
                            visible: modelData.state === "done"
                            x: 4.1 * root.host.densityScale
                            y: 4.2 * root.host.densityScale
                            width: 7.0 * root.host.densityScale
                            height: 1.5 * root.host.densityScale
                            radius: height / 2
                            rotation: -47
                            color: themeTokens.mint
                        }
                        Rectangle {
                            visible: modelData.state === "attention"
                            x: 5.2 * root.host.densityScale
                            y: 1.0 * root.host.densityScale
                            width: 1.6 * root.host.densityScale
                            height: 6.4 * root.host.densityScale
                            radius: width / 2
                            color: themeTokens.fail
                        }
                        Rectangle {
                            visible: modelData.state === "attention"
                            x: 5.2 * root.host.densityScale
                            y: 8.5 * root.host.densityScale
                            width: 1.6 * root.host.densityScale
                            height: 1.6 * root.host.densityScale
                            radius: width / 2
                            color: themeTokens.fail
                        }
                    }
                }
            }
        }
    }
}
