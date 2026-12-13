.pragma library
// One latest explicit pulse per directed edge. No synthetic transfers.
function create(sink, clock) {
    let links = [], generation = null, seen = new Set(), active = []
    function publish(next) { return sink.setEnergyPulses(next.map(p => p ? p.progress : -1)) }
    function setTopology(revision, edges) {
        if (!Number.isSafeInteger(revision) || revision < 0 || (generation !== null && revision <= generation) || !Array.isArray(edges) || edges.length > 12) return false
        const keys = new Set(), next = []
        for (const edge of edges) {
            if (!edge || typeof edge.source !== 'string' || typeof edge.target !== 'string' || !edge.source || !edge.target || edge.source.length > 128 || edge.target.length > 128 || edge.source === edge.target) return false
            const key = JSON.stringify([edge.source,edge.target]); if (keys.has(key)) return false
            keys.add(key); next.push(key)
        }
        // Host must install renderer routes in the same order before calling this method.
        const empty = next.map(() => null)
        if (!publish(empty)) return false
        links = next; generation = revision; seen.clear(); active = empty; return true
    }
    function accept(e) {
        const now = clock()
        if (!Number.isFinite(now) || !e || e.version !== 1 || e.type !== 'transfer' || generation === null || e.revision !== generation || typeof e.id !== 'string' || !e.id || e.id.length > 128 || seen.has(e.id) || seen.size >= 4096 || typeof e.source !== 'string' || typeof e.target !== 'string' || !Number.isFinite(e.timestamp) || Math.abs(now-e.timestamp)>30000 || !Number.isFinite(e.progress) || e.progress<0 || e.progress>1) return false
        const index = links.indexOf(JSON.stringify([e.source,e.target])); if(index<0) return false
        if (active[index] && e.timestamp < active[index].timestamp) return false
        const next = active.map(p => p && p.expires > now ? p : null)
        next[index] = { timestamp:e.timestamp, expires:now+1500, progress:e.progress }
        if (!publish(next)) return false
        seen.add(e.id); active = next; return true
    }
    function expire() {
        const now=clock(); if(!Number.isFinite(now))return false
        const next=active.map(p=>p && p.expires>now?p:null)
        if(next.every((p,i)=>p===active[i]) || !publish(next))return false
        active=next;return true
    }
    function clear(){sink.clearEnergyPulse();active=links.map(()=>null)}
    function diagnostics(){return {revision:generation, edges:links.length, active:active.filter(Boolean).length, seen:seen.size}}
    return {setTopology,accept,expire,clear,diagnostics}
}
