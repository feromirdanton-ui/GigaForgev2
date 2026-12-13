const assert = require("node:assert/strict")
const fs = require("node:fs")
const path = require("node:path")
const vm = require("node:vm")

const api = vm.createContext({})
const source = path.join(__dirname, "../gigaforge/desktop/qml/AgentEvidence.js")
vm.runInContext(fs.readFileSync(source, "utf8").replace(/^\.pragma library\s*/, ""), api)

const command = {kind: "command", data: {role: "user"}}
const event = (name, data) => ({kind: "step", data: {event: name, ...data}})
const role = {name: "reviewer", role: "Review", status: "Завершил"}
const start = event("subagent.start", {name: role.name, spawn_index: 0})
const finish = event("subagent.finish", {name: role.name, spawn_index: 0, ok: true, duration_ms: 0})
const plan = event("pipeline.plan", {plan: ["plan"]})
const batch = event("subagents.spawn", {count: 4})

// Current-command boundary: stale activity, tools named like roles, batch
// summaries and scripted demonstrations never prove a worker was started.
const history = [command, plan, start, finish, command, batch,
    {kind: "tool", data: {name: role.name}},
    event("subagent.start", {name: role.name, simulated: true})]
const current = api.snapshot(history, [role], true)
assert.equal(current.participants.length, 0)
assert.equal(current.configured[0].state, "configured")
assert.equal(current.plan, null)
assert.equal(current.events.length, 3)
assert.equal(current.events[2].state, "demo")
assert.equal(current.dispatched, 4)
assert.equal(api.snapshot([command, plan], [], true).plan.plan[0], "plan")

const queued = event("subagent.queued", {name: role.name, spawn_index: 0})
const other = event("subagent.start", {name: role.name, spawn_index: 1})
const error = event("subagent.finish", {name: role.name, spawn_index: 1, ok: false, duration_ms: 4.7})
const sequence = [command, batch, queued, start, other, error, finish]
const progress = n => api.snapshot(sequence.slice(0, n), [role], true)
assert.equal(progress(3).counts.queued, 1)
assert.equal(progress(5).counts.running, 2)
assert.equal(progress(6).counts.error, 1)
assert.equal(progress(6).counts.running, 1)
const done = progress(sequence.length)
assert.equal(done.counts.completed, 1)
assert.equal(done.counts.error, 1)
assert.equal(done.participants[0].trace.length, 3)
assert.equal(done.participants[1].trace.length, 2)
assert.notEqual(done.participants[0].id, done.participants[1].id)
assert.equal(api.detail(done.participants[0].trace[0]), "subagent.finish [0] · 0 ms")
assert.equal(api.detail(done.participants[1].trace[0]), "subagent.finish [1] · 5 ms")
assert.equal(api.snapshot([...sequence, batch, start], [], true).participants.length, 3)

const unwitnessed = event("subagent.finish", {name: "coder", ok: "false"})
const stopped = api.snapshot([command, start, unwitnessed], [], false)
assert.equal(stopped.counts.unknown, 2)
assert.equal(stopped.counts.running, 0)
const lost = event("subagents.no_worktree", {name: "reviewer"})
assert.equal(api.snapshot([command, start, lost], [], false).participants.length, 1)
assert.equal(api.snapshot([command, start, lost], [], false).counts.error, 1)

// Window rollover: a summarized participant may be recovered without
// pretending there is a detailed trace. The batch coordinator is not one.
const summary = api.snapshot([], [role, {name: "subagents", status: "Работает"}], false)
assert.equal(summary.participants.length, 1)
assert.equal(summary.participants[0].trace.length, 0)
assert.equal(summary.participants[0].state, "completed")
assert.equal(api.label("completed", "en"), "Completed")
assert.equal(api.label("queued", "ru"), "В очереди")
assert.equal(role.status, "Завершил")
const demoStart = {kind: "command", data: {role: "user", mode: "demo"}}
assert.equal(api.snapshot([demoStart, start, finish], [role], false).participants.length, 0)
const raw = "DO_NOT_DISPLAY".repeat(4096)
const privateEvent = {kind: "error", text: raw, data: {name: raw, summary: raw, event: raw}}
const trace = api.snapshot([command, privateEvent], [], false).events[0]
assert.equal(api.caption(trace, "en"), "#1 · Error")
assert.equal(api.detail(trace), "error")
assert(!JSON.stringify(trace).includes("DO_NOT_DISPLAY"))
console.log("PASS agent evidence: turn boundaries, replay, concurrent slots, queue, outcomes and demo isolation")
