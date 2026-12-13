import QtQuick

Item {
    id: root
    property string path: ""
    property string kind: "file"
    property real size: 20

    readonly property string suffix: {
        const value = String(path || "").split("/").pop().toLowerCase()
        const dot = value.lastIndexOf(".")
        return dot > 0 ? value.slice(dot + 1) : ""
    }
    readonly property string glyph: {
        const type = String(kind || "").toLowerCase()
        if (type === "terminal" || type === "console") return "›_"
        if (type === "folder" || type === "directory") return ""
        if (type === "search") return "⌕"
        if (type === "browser") return "↗"
        if (type === "thought") return "✧"
        if (type === "milestone") return "✓"
        if (["bat", "cmd", "sh", "bash", "zsh", "ps1"].indexOf(suffix) >= 0) return "›_"
        if (["zip", "7z", "rar", "tar", "gz", "bz2", "xz"].indexOf(suffix) >= 0) return "ZIP"
        if (suffix === "py") return "Py"
        if (["js", "jsx", "mjs", "cjs"].indexOf(suffix) >= 0) return "JS"
        if (["ts", "tsx"].indexOf(suffix) >= 0) return "TS"
        if (suffix === "rs") return "Rs"
        if (["html", "htm"].indexOf(suffix) >= 0) return "<›"
        if (["css", "scss", "sass"].indexOf(suffix) >= 0) return "#"
        if (["json", "yaml", "yml", "toml"].indexOf(suffix) >= 0) return "{}"
        if (["qml"].indexOf(suffix) >= 0) return "Q"
        if (["md", "rst", "txt"].indexOf(suffix) >= 0) return "Aa"
        if (type === "tool") return "◇"
        return "·"
    }
    readonly property color tint: {
        const type = String(kind || "").toLowerCase()
        if (type === "terminal" || type === "console"
            || ["bat", "cmd", "sh", "bash", "zsh", "ps1"].indexOf(suffix) >= 0) return "#d9cafa"
        if (type === "folder" || type === "directory") return "#ffe3a3"
        if (type === "search") return "#cff1f0"
        if (type === "browser") return "#d6e5ff"
        if (type === "thought" || type === "milestone") return "#e4ddff"
        if (["zip", "7z", "rar", "tar", "gz", "bz2", "xz"].indexOf(suffix) >= 0) return "#f5d5b8"
        if (suffix === "py") return "#cce8ff"
        if (["js", "jsx", "mjs", "cjs"].indexOf(suffix) >= 0) return "#fff0a8"
        if (["ts", "tsx"].indexOf(suffix) >= 0) return "#d1e2ff"
        if (suffix === "rs") return "#f2d4bf"
        if (["html", "htm"].indexOf(suffix) >= 0) return "#ffd8c5"
        if (["css", "scss", "sass"].indexOf(suffix) >= 0) return "#e4d8ff"
        if (["json", "yaml", "yml", "toml"].indexOf(suffix) >= 0) return "#d2f0df"
        if (suffix === "qml") return "#c9f3e5"
        if (["md", "rst", "txt"].indexOf(suffix) >= 0) return "#deebf3"
        if (type === "tool") return "#e4ddff"
        return "#e4eaf0"
    }
    readonly property color ink: {
        const type = String(kind || "").toLowerCase()
        if (type === "terminal" || type === "console"
            || ["bat", "cmd", "sh", "bash", "zsh", "ps1"].indexOf(suffix) >= 0) return "#7555a9"
        if (type === "folder" || type === "directory") return "#9a721e"
        if (type === "search") return "#287e84"
        if (type === "browser") return "#3c67a8"
        if (type === "thought" || type === "milestone") return "#6552a4"
        if (["zip", "7z", "rar", "tar", "gz", "bz2", "xz"].indexOf(suffix) >= 0) return "#9c5930"
        if (suffix === "py") return "#27689c"
        if (["js", "jsx", "mjs", "cjs"].indexOf(suffix) >= 0) return "#806c18"
        if (["ts", "tsx"].indexOf(suffix) >= 0) return "#3562a7"
        if (suffix === "rs") return "#935329"
        if (["html", "htm"].indexOf(suffix) >= 0) return "#a14d24"
        if (["css", "scss", "sass"].indexOf(suffix) >= 0) return "#684db0"
        if (["json", "yaml", "yml", "toml"].indexOf(suffix) >= 0) return "#2d7960"
        if (suffix === "qml") return "#24785f"
        if (type === "tool") return "#6552a4"
        return "#61778b"
    }

    width: size
    height: size

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: root.tint
        border.color: Qt.darker(root.tint, 1.08)
        border.width: 0.6
    }
    Text {
        visible: root.glyph !== ""
        anchors.centerIn: parent
        text: root.glyph
        color: root.ink
        font.family: "Segoe UI"
        font.pixelSize: Math.max(7, root.size * (root.glyph.length > 2 ? 0.36 : 0.48))
        font.bold: true
    }
    Item {
        visible: root.glyph === ""
        anchors.fill: parent
        Rectangle {
            x: parent.width * 0.2
            y: parent.height * 0.42
            width: parent.width * 0.62
            height: parent.height * 0.39
            radius: Math.max(2, parent.width * 0.08)
            color: root.ink
        }
        Rectangle {
            x: parent.width * 0.24
            y: parent.height * 0.27
            width: parent.width * 0.31
            height: parent.height * 0.22
            radius: Math.max(1, parent.width * 0.06)
            color: root.ink
        }
    }
}
