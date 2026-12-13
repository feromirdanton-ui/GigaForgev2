const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const ui = path.join(__dirname, "..", "gigaforge", "desktop", "qml");
const ctx = vm.createContext({});
const source = fs.readFileSync(path.join(ui, "JubileeReference.js"), "utf8");
vm.runInContext(source.replace(/^\.pragma library\s*/, ""), ctx);
assert.ok(ctx.builtPresets.some(p => p.name.startsWith("Harmonia")));
assert.ok(ctx.studioPresets.some(p => p.name.startsWith("Harmonia")));
for (const key of ["semanticChoreography","aureaComposition","smartComposition",
    "sculptedAnatomy","materialDesign","spatialMorph","luxOptics","harmonia"]) {
    assert.ok(ctx.studioKeys.includes(key));
    assert.equal(ctx.factoryVisual()[key], true);
    assert.equal(ctx.sanitizeVisual({[key]: "true"})[key], false);
    assert.equal(ctx.sanitizeVisual({[key]: false})[key], false);
}
assert.equal(ctx.factoryVisual().temporalDesign, false);
assert.equal(ctx.factoryVisual().renderer, "auto");
const reset = ctx.applyProfile({motion:false,theme:"photon",left:283}, ctx.factoryVisual());
assert.equal(reset.motion, false);
assert.equal(reset.theme, "photon");
assert.equal(reset.left, 283);
assert.equal(reset.materialDesign, true);
assert.equal(ctx.applyProfile(reset, ctx.builtPresets.find(p => p.name.startsWith("Lux")).values).harmonia,false);
assert.equal(ctx.applyProfile(reset, ctx.builtPresets.find(p => p.name.startsWith("Forma")).values).sculptedAnatomy,false);
for (const name of ["Jubilee Living", "Jubilee Prism", "Jubilee Focus"]) {
    assert.ok(ctx.studioPresets.some(p => p.name === name));
}
const focus = ctx.studioPresets.find(p => p.name === "Jubilee Focus");
const values = ctx.applyProfile({left: 80, right: 9999, motion: false}, focus.values);
assert.equal(values.left, 180);
assert.equal(values.right, 480);
assert.equal(values.motion, false);
assert.equal(values.profile, "focus");
assert.equal(ctx.sanitizeVisual({renderer: "native"}).renderer, "auto");
const malformed = JSON.parse('{"__proto__":{"bad":true},"speed":1e999,"motion":"false"}');
const sanitized = ctx.sanitizeVisual(malformed);
assert.ok(!sanitized.bad);
assert.equal(sanitized.speed, ctx.defaults.speed);
assert.ok(sanitized.motion);
const studio = fs.readFileSync(path.join(ui, "JubileeStudio.qml"), "utf8");
assert.match(studio, /JubileeReference\.unifiedVisual\(next\)/);
assert.doesNotMatch(studio, /studioPresets|applyPreset/);
for (const p of ctx.builtPresets) {
    const old = ctx.applyProfile({motion:false,left:283,right:325}, p.values);
    const unified = ctx.unifiedVisual(old);
    for (const key of ["semanticChoreography","aureaComposition","smartComposition",
        "sculptedAnatomy","materialDesign","spatialMorph","luxOptics","harmonia","neural","stateReactive"])
        assert.equal(unified[key], true, p.name + ": " + key);
    assert.equal(unified.renderer, "auto");
    assert.equal(unified.profile, "living");
    assert.equal(unified.adaptive, "auto");
    assert.equal(unified.motion, false);
    assert.equal(unified.left, 283);
    assert.equal(unified.right, 325);
    assert.deepEqual(ctx.unifiedVisual(unified), unified);
}
const stale = ctx.unifiedVisual({renderer:"qml",sculptedAnatomy:false,materialDesign:false,motion:false,quality:"eco",intensity:70});
assert.equal(stale.renderer,"auto");
assert.equal(stale.sculptedAnatomy,true);
assert.equal(stale.materialDesign,true);
assert.equal(stale.motion,false);
assert.equal(stale.quality,"eco");
assert.equal(stale.intensity,70);
const restored = ctx.resetUnifiedVisual(stale);
assert.equal(restored.motion,false);
assert.equal(restored.intensity,ctx.factoryVisual().intensity);
console.log("PASS studio profile validation, accessibility preferences and legacy presets");

assert.equal(ctx.unifiedVisual({safeGraphics:true, motion:true}).safeGraphics,true);
assert.equal(ctx.unifiedVisual({safeGraphics:"true"}).safeGraphics,false);
assert.equal(ctx.unifiedVisual({safeGraphics:true}).motion,true);
assert.equal(ctx.resetUnifiedVisual({safeGraphics:true}).safeGraphics,true);
assert.equal(ctx.unifiedVisual(ctx.unifiedVisual({safeGraphics:true})).safeGraphics,true);
