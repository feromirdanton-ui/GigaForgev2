.pragma library

// Recognize only standalone, closed triple-backtick pairs. Never evaluate
// markup, expand links or load resources. Unknown syntax stays literal.
// Bound both work and the number of QML objects one reply can create.
function split(text) {
    if (text.length > 65536 || text.indexOf("```") < 0) return []
    const blocks = []
    let language = ""
    let start = 0
    let inCode = false
    let count = 0
    const markers = /^```([^\n]*)/gm
    let marker
    while ((marker = markers.exec(text)) !== null) {
        if (marker[1].length > 64) return []
        const label = marker[1].replace(/[ \t\r]+$/, "")
        const part = text.slice(start, marker.index)
        if (inCode) {
            if (label || !part.trim()) return []
            blocks.push({code: true, language: language, text: part.replace(/\r?\n$/, "")})
        } else {
            if (++count > 8 || !/^[a-zA-Z0-9_+#.-]{0,24}$/.test(label)) return []
            const prose = part.replace(/^\r?\n/, "").replace(/(\r?\n){1,2}$/, "")
            if (prose) blocks.push({code: false, text: prose})
            language = label
        }
        inCode = !inCode
        start = markers.lastIndex + 1
    }
    if (inCode || !count) return []
    const rest = text.slice(start).replace(/^\r?\n/, "")
    if (rest) blocks.push({code: false, text: rest})
    return blocks
}
