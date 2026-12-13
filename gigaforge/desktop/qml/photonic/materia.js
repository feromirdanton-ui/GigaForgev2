.pragma library

// MATERIA: material identity is structural, never a runtime status. Linear
// interpolation in sRGB is deliberate: Qt and the browser proof share stops.
var materials = {
    navigation: {top:[20,33,43], mid:[11,23,33], base:[7,15,25], edge:[105,136,153]},
    neutral: {top:[22,38,49], mid:[13,25,36], base:[8,17,27], edge:[103,143,156]},
    chat: {top:[23,37,48], mid:[15,27,37], base:[10,19,29], edge:[129,153,163]},
    composer: {top:[22,45,49], mid:[13,32,38], base:[8,21,30], edge:[104,180,177]},
    graph: {top:[31,39,58], mid:[19,27,44], base:[11,18,31], edge:[139,151,192]},
    context: {top:[29,41,45], mid:[16,29,34], base:[9,19,27], edge:[139,165,155]},
    files: {top:[28,36,46], mid:[16,25,35], base:[9,17,27], edge:[146,158,174]},
    research: {top:[28,40,52], mid:[15,28,40], base:[9,19,31], edge:[128,166,193]},
    agents: {top:[32,39,54], mid:[18,27,42], base:[10,18,30], edge:[151,155,190]},
    monitoring: {top:[24,38,43], mid:[13,28,34], base:[8,18,26], edge:[120,164,159]},
    orchestration: {top:[33,40,51], mid:[19,28,40], base:[10,18,29], edge:[157,158,180]},
    overview: {top:[24,40,51], mid:[14,28,40], base:[8,18,29], edge:[123,159,181]},
    settings: {top:[24,35,46], mid:[15,25,35], base:[9,18,28], edge:[135,154,168]}
}
function clamp(x, lo, hi) { return Math.max(lo, Math.min(hi, Number.isFinite(x) ? x : lo)) }
function rgb(c,a) { return [c[0]/255,c[1]/255,c[2]/255,a] }
function mix(a,b,t) { return a.map(function(v,i){return v+(b[i]-v)*t}) }
function pageRole(page) {
    switch(page) {case "explore":return "research";case "orchestrate":return "orchestration";
    case "forge":return "chat";case "files":case "agents":case "monitoring":case "overview":case "settings":return page;default:return "neutral"}
}
function surface(role, focus) {
    const m=Object.prototype.hasOwnProperty.call(materials,role)?materials[role]:materials.neutral
    const f=clamp(focus,0,1)
    // Dense readable faces, with a tiny change in reflectance at focus.
    return { top:rgb(mix(m.top,m.edge,.035*f),.96), middle:rgb(m.mid,.98), bottom:rgb(m.base,.99),
        edge:rgb(m.edge,.40+.20*f), highlight:rgb(m.edge,.28+.26*f),
        shade:[0.015,0.027,0.045,.76], accent:rgb(m.edge,1) }
}
function control(role, selected, focused, hovered, pressed, enabled) {
    const m=Object.prototype.hasOwnProperty.call(materials,role)?materials[role]:materials.neutral
    const active=!!enabled && (!!selected || !!focused)
    const t = !enabled ? 0 : pressed ? .12 : active ? .20 : hovered ? .13 : .045
    return {top:rgb(mix(m.mid,m.edge,t),1),bottom:rgb(mix(m.base,m.edge,t*.65),1),
        edge:focused && enabled?[.72,.92,.98,1]:rgb(m.edge,active ? .86 : hovered && enabled ? .58 : .34),
        ridge:rgb(m.edge,enabled ? (pressed ? .12 : active ? .44 : .24) : .08),
        border:focused&&enabled?2:1}
}
function typeSize(role, scale, compact) {
    const s=clamp(scale,.85,1.65)
    const base=role==="title"?(compact?23:28):role==="eyebrow"?11:role==="tab"?10.5:role==="body"?13:role==="caption"?10.5:role==="input"?(compact?14:15):11
    return Math.round(base*s)
}
