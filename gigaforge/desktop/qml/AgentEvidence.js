.pragma library

// Project the bridge's bounded event window, not a workflow prediction.
// Batch counts never create named agents. A stopped run is not proof of success.
function stateOf(value) {
    switch (String(value || "").trim().toLowerCase()) {
    case "pending": case "queued": case "waiting": case "в очереди": return "queued"
    case "running": case "working": case "in_progress": case "работает": return "running"
    case "completed": case "success": case "succeeded": case "finished": case "завершил": return "completed"
    case "error": case "failed": case "partial": case "ошибка": case "есть ошибки": return "error"
    case "unknown": case "no result": case "нет результата": case "состояние неизвестно": return "unknown"
    default: return "configured"
    }
}

function label(state, language) {
    const english = language === "en"
    switch (state) {
    case "queued": return english ? "Queued" : "В очереди"
    case "running": return english ? "Running" : "Работает"
    case "completed": return english ? "Completed" : "Завершил"
    case "error": return english ? "Error" : "Ошибка"
    case "configured": return english ? "In catalog" : "В каталоге"
    case "demo": return english ? "Demo" : "Демо"
    default: return english ? "No result" : "Нет итога"
    }
}

function ink(state, tokens) {
    switch (state) {
    case "running": return tokens.aquaInk
    case "queued": return tokens.amberInk
    case "completed": return tokens.mintInk
    case "error": return tokens.redInk
    default: return tokens.ink3
    }
}

function agentState(data) {
    switch (data.event) {
    case "subagent.queued": return "queued"
    case "subagent.start": return "running"
    case "subagents.no_worktree": return "error"
    case "subagent.finish":
        if (data.ok === true) return "completed"
        if (data.ok === false) return "error"
        const status = stateOf(data.status)
        return status === "completed" || status === "error" ? status : "unknown"
    default: return ""
    }
}

function simulated(event) {
    const data = event.data || {}
    return data.simulated === true || event.simulated === true || data.mode === "demo"
        || event.mode === "demo" || data.status === "simulated"
}

// Keep only known labels. Never put an error body, tool arguments or a provider
// response into the trace model, even when the event lacks a recognized code.
function eventTag(code) {
    switch (code) {
    case "agent.action": case "pipeline.plan": case "subagents.spawn": case "subagents.finish":
    case "subagent.queued": case "subagent.start": case "subagent.finish": case "subagents.no_worktree":
    case "goal.cycle_start": case "goal.verify_start": case "goal.verify_finish": case "goal.finish":
    case "goal.publish": case "goal.rate_limited": case "goal.budget_exceeded": case "goal.cancelled":
        return code
    default: return ""
    }
}

function snapshot(events, catalog, running) {
    events = events || []
    catalog = catalog || []
    let boundary = events.length - 1
    while (boundary >= 0) {
        const event = events[boundary] || {}
        if (event.kind === "command" && (event.data || {}).role === "user") break
        boundary--
    }
    const roles = Object.create(null)
    const configured = []
    function actor(name, id, state) {
        const row = roles[name] || {}
        return {id: id, name: name, state: state, role: row.role || "", roleRu: row.roleRu || "",
                group: row.group || "subagent", trace: []}
    }
    for (const role of catalog) {
        if (!role || !role.name) continue
        roles[role.name] = role
        if (role.group !== "subagent" && role.stage !== "runtime")
            configured.push(actor(role.name, "catalog:" + role.name, "configured"))
    }

    const named = Object.create(null)
    const participants = []
    const timeline = []
    let plan = null
    let batch = 0
    let dispatched = null
    const demoCommand = boundary >= 0 && simulated(events[boundary])
    let demo = demoCommand
    for (let i = boundary + 1; i < events.length; ++i) {
        const event = events[i] || {}
        const isDemo = demoCommand || simulated(event)
        demo = demo || isDemo
        if (event.kind !== "step" && event.kind !== "tool" && event.kind !== "error") continue
        const data = event.data || {}
        const step = event.kind === "step" && !isDemo
        if (step && data.event === "pipeline.plan" && Array.isArray(data.plan))
            plan = {plan: data.plan.slice(0, 24), strategy: data.strategy, score: data.score, judge: data.judge}
        if (step && data.event === "subagents.spawn") {
            ++batch
            dispatched = Number.isInteger(data.count) && data.count >= 0 ? data.count : null
        }
        const state = step ? agentState(data) : ""
        const name = state && typeof data.name === "string" ? data.name.trim().slice(0, 96) : ""
        const slot = Number.isSafeInteger(data.spawn_index) ? data.spawn_index : null
        const elapsed = Number.isFinite(data.duration_ms) && data.duration_ms >= 0
            ? Math.round(data.duration_ms) : null
        const row = {
            number: timeline.length + 1, kind: event.kind, tag: eventTag(data.event),
            name: name, slot: slot, elapsed: elapsed,
            state: isDemo ? "demo" : event.kind === "error" ? "error" : state || stateOf(data.status)
        }
        timeline.push(row)
        if (!state || !name) continue
        // Several workers may share a catalog role. Keep simultaneous slots
        // separate, even when the next batch reuses the same spawn_index.
        const key = JSON.stringify([batch, name, slot])
        let agent = named[key]
        if (!agent && slot === null) {
            // no_worktree has a name but not always a slot. Never guess between siblings.
            const candidates = participants.filter(function(p) {
                return p.batch === batch && p.name === name && p.state === "running"
            })
            if (candidates.length > 1) continue
            if (candidates.length === 1) agent = candidates[0]
        }
        if (!agent) {
            agent = actor(name, key, state)
            agent.slot = slot
            agent.batch = batch
            named[key] = agent
            participants.push(agent)
        }
        agent.state = state
        agent.trace.unshift(row)
    }

    // The bridge retains only 250 events. When the command boundary has
    // rolled out, its run-scoped agent summary may be the only evidence left.
    if (boundary < 0 && !demo) {
        for (const role of catalog) {
            if (!role || !role.name || role.name === "subagents") continue
            const state = stateOf(role.status)
            if (state !== "configured" && !participants.some(function(a) { return a.name === role.name }))
                participants.push(actor(role.name, "summary:" + role.name, state))
        }
    }

    const counts = {running: 0, queued: 0, completed: 0, error: 0, unknown: 0}
    for (const agent of participants) {
        if (!running && (agent.state === "running" || agent.state === "queued"))
            agent.state = "unknown"
        counts[agent.state]++
    }
    return {boundary: boundary, configured: configured, participants: participants,
            events: timeline, counts: counts, plan: plan, dispatched: dispatched, demo: demo}
}

function caption(event, language) {
    const state = event.tag === "subagent.start" && event.state === "running"
        ? (language === "en" ? "Started" : "Приступил")
        : event.state === "configured" ? event.kind : label(event.state, language)
    return "#" + event.number + " · " + (event.name ? event.name + " · " : "") + state
}

function detail(event) {
    const duration = event.elapsed === null ? "" : " · " + event.elapsed + " ms"
    const index = event.slot === null ? "" : " [" + event.slot + "]"
    return (event.tag || event.kind) + index + duration
}
