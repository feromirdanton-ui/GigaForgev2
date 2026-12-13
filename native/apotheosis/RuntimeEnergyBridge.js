.pragma library
// Transport-neutral adapter. No synthetic events or background timers.
// The host supplies a directed edge list in the same order as GpuFiberItem.routes.
function create(sink, clock) {
    let links = [], generation = null, seen = new Set(), active = null
    function setTopology(revision, edges) {
        if (!Number.isSafeInteger(revision) || revision < 0 || !Array.isArray(edges) || edges.length > 12 || (generation !== null && revision <= generation)) return false
        const keys = new Set(), next = []
        for (const edge of edges) {
            if (!edge || typeof edge.source !== 'string' || typeof edge.target !== 'string' || !edge.source || !edge.target || edge.source.length > 128 || edge.target.length > 128 || edge.source === edge.target) return false
            const key = JSON.stringify([edge.source,edge.target]); if (keys.has(key)) return false
            keys.add(key); next.push(key)
        }
        sink.clearEnergyPulse(); links = next; generation = revision; seen.clear(); active = null; return true
    }
    function accept(e) {
        const now = clock()
        if (!e || e.version !== 1 || e.type !== 'transfer' || generation === null || e.revision !== generation || typeof e.id !== 'string' || !e.id || e.id.length > 128 || seen.has(e.id) || seen.size >= 4096 || typeof e.source !== 'string' || typeof e.target !== 'string' || !Number.isFinite(e.timestamp) || Math.abs(now-e.timestamp)>30000 || !Number.isFinite(e.progress) || e.progress<0 || e.progress>1) return false
        const index=links.indexOf(JSON.stringify([e.source,e.target])); if(index<0) return false
        if (!sink.setEnergyPulse(index,e.progress)) return false
        seen.add(e.id); active={timestamp:e.timestamp, expires:now+1500}; return true
    }
    function expire() { if (active && clock() >= active.expires) { sink.clearEnergyPulse(); active=null; return true } return false }
    function clear() { sink.clearEnergyPulse(); active=null }
    return {setTopology:setTopology,accept:accept,expire:expire,clear:clear}
}
