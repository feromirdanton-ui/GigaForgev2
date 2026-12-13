import QtQuick

// One window, one trusted project/provider, one empty-id slot for a new chat.
// Nothing goes to Settings, a transcript, the clipboard or a provider here.
QtObject {
    id: root
    required property var source
    required property Item primary
    required property Item floating
    property var parked: ({})
    property string scope: ""
    property string activeId: ""
    property bool initialized: false
    property bool restoring: false
    property bool submitting: false
    readonly property bool canSwitch: !submitting && !restoring && !source.credentialBusy
        && !primary.inputMethodComposing && !floating.inputMethodComposing
    readonly property bool hasParked: Object.keys(parked).length > 0
    signal switched()

    function scopeKey() {
        return JSON.stringify([source.projectPath, source.activeProvider, source.providerBaseUrl,
            source.activeProvider === "giga" ? source.credentialOauthUrl : ""])
    }

    function has(id) {
        // Prefix even validated session IDs: "__proto__" is a valid filename.
        return !!parked["#" + id]
    }

    function snapshot(editor) {
        if (!editor.length) return null
        return {text: editor.text, start: editor.selectionStart, end: editor.selectionEnd,
                cursor: editor.cursorPosition}
    }

    function restore(editor, draft) {
        // TextEdit.clear() is itself undoable. Replacing the document drops
        // undo + redo, even after deleting the last character by hand.
        const value = draft ? draft.text : ""
        if (editor.text === value && (editor.canUndo || editor.canRedo))
            editor.text = value ? "" : " "
        editor.text = value
        if (!draft) return
        if (draft.start === draft.end) editor.cursorPosition = draft.cursor
        else if (draft.cursor === draft.start) editor.select(draft.end, draft.start)
        else editor.select(draft.start, draft.end)
    }

    function sync() {
        if (!initialized || submitting || restoring) return
        // Read the complete committed route at once. Failed history loads and
        // renames keep the same ID and must not disturb focus or selection.
        const nextId = source.activeSessionId
        const nextScope = scopeKey()
        if (scope === nextScope && activeId === nextId) return
        restoring = true
        try {
            const sameScope = scope === nextScope
            const next = sameScope ? Object.assign({}, parked) : ({})
            if (sameScope && (primary.length || floating.length)) {
                next["#" + activeId] = {primary: snapshot(primary), floating: snapshot(floating)}
            }
            const incoming = next["#" + nextId]
            delete next["#" + nextId]
            parked = next
            activeId = nextId
            scope = nextScope
            restore(primary, incoming && incoming.primary)
            restore(floating, incoming && incoming.floating)
        } finally {
            restoring = false
        }
        switched()
    }

    function submit(field, prompt) {
        if (submitting || restoring) return false
        submitting = true
        let accepted = false
        try {
            accepted = source.submitPrompt(prompt)
            if (!accepted) return false
            field.text = ""
            return true
        } finally {
            // The first send can allocate an ID synchronously. It is the same
            // conversation, not a navigation: never park the submitted text
            // in the new-chat slot or lose the other editor's pending draft.
            if (accepted && !activeId && scope === scopeKey()) activeId = source.activeSessionId
            submitting = false
            sync()
        }
    }

    readonly property Connections routeChanges: Connections {
        target: root.source
        function onStateChanged() { root.sync() }
    }

    Component.onCompleted: {
        scope = scopeKey()
        activeId = source.activeSessionId
        initialized = true
    }
}
