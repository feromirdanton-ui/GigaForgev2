.pragma library

var defaults = {
    theme: "symbiotic", spectrum: "symbiotic", profile: "living", quality: "balanced",
    intensity: 100, speed: 100, motion: true, left: 244, right: 302, compact: false,
    ctx: true, stateReactive: true, aura: 100, strata: true, signatures: true,
    interactive: true, turbulence: 100, transfers: true, contextPhysics: true,
    magnetic: true, magnet: 85, choreography: true, renderer: "auto", bloom: 95,
    optics: 85, depth: 85, fluid: 70, caustics: 75, core3d: true, neural: true,
    adaptive: "auto", routing: 85, morph: 75, membrane: 85, graphShare: 43,
    topology: "adaptive", attention: 85, memory: 90, emissive: 85, plasticity: 90,
    fiberSilk: 90, scatter: 65, topologyMorph: 100, hierarchy: 85, palette: "native",
    colorA: "#25f8c8", colorB: "#16d8ff", colorC: "#8f66ff", colorD: "#ff63e7",
    colorE: "#41ffe5", flowWidth: 100, curvature: 100, flowDensity: 100,
    chromatic: 35, lightScale: 100, branching: 95, circulation: 70, microstructure: 80,
    reflection: 85, readingCalm: 85, densityMode: 0, harmony: 85, resonance: 75,
    glassDepth: 90, coreEvolution: 85, frameBudget: 100, aetherFlow: 85,
    silkFolds: 95, coreMorph: 80, lightFocus: 85, aetherGlass: 85,
    spectralBalance: 60, tessellation: 100
}

// Restored reference-field and ANIMA controls. Keep the remaining
// legacy data contracts hidden until their full shell wiring is restored.
var restoredKeys = ["semanticChoreography", "aureaComposition", "smartComposition",
    "sculptedAnatomy", "spatialMorph", "luxOptics", "harmonia"]
var legacyKeys = ["temporalDesign"]
restoredKeys.push("materialDesign")
for (const key of restoredKeys.concat(legacyKeys)) defaults[key] = false
// Keep schema defaults conservative for malformed imports and older presets.
// A separate factory profile is used only for fresh installations and Reset.

var qualities = {
    eco: { fibers: 18, steps: 64, particles: 15, dpr: 1, fps: 20 },
    balanced: { fibers: 54, steps: 108, particles: 42, dpr: 1.3, fps: 30 },
    high: { fibers: 96, steps: 170, particles: 88, dpr: 1.85, fps: 60 }
}

var ranges = {
    routing: [0, 150], morph: [0, 150], membrane: [0, 150], graphShare: [33, 58],
    attention: [0, 150], memory: [0, 150], emissive: [0, 150], plasticity: [0, 150],
    fiberSilk: [0, 150], scatter: [0, 150], topologyMorph: [0, 150], hierarchy: [0, 150],
    flowWidth: [30, 180], curvature: [0, 150], flowDensity: [30, 150],
    chromatic: [0, 100], lightScale: [35, 100], branching: [0, 150],
    circulation: [0, 150], microstructure: [0, 150], reflection: [0, 150],
    readingCalm: [0, 150], densityMode: [0, 100], harmony: [0, 150],
    resonance: [0, 150], glassDepth: [0, 150], coreEvolution: [0, 150],
    frameBudget: [0, 100], aetherFlow: [0, 150], silkFolds: [0, 150],
    coreMorph: [0, 150], lightFocus: [0, 150], aetherGlass: [0, 150],
    spectralBalance: [0, 100], tessellation: [0, 100],
    intensity: [0, 150], speed: [0, 200], aura: [0, 150], turbulence: [0, 150],
    magnet: [0, 150], bloom: [0, 150], optics: [0, 150], depth: [0, 150],
    fluid: [0, 150], caustics: [0, 150]
}

var visualKeys = Object.keys(defaults).filter(function(key) {
    return ["left", "right", "compact", "ctx", "graphShare"].indexOf(key) < 0
})

var studioKeys = visualKeys.filter(function(key) { return legacyKeys.indexOf(key) < 0 })

var sections = [
    { key: "appearance", ru: "Стиль", en: "Appearance",
      keys: ["theme", "spectrum", "profile", "palette", "colorA", "colorB", "colorC",
          "colorD", "colorE", "spectralBalance"] },
    { key: "sculpt", ru: "Волны", en: "Sculpt",
      keys: ["tessellation", "flowWidth", "curvature", "flowDensity", "branching",
          "circulation", "microstructure", "harmony", "resonance", "aetherFlow",
          "routing", "morph", "membrane", "topology", "topologyMorph", "hierarchy",
          "plasticity", "attention", "memory", "emissive"] },
    { key: "optics", ru: "Оптика", en: "Optics",
      keys: ["silkFolds", "coreMorph", "lightFocus", "aetherGlass", "glassDepth",
          "coreEvolution", "aura", "bloom", "optics", "depth", "fluid", "caustics",
          "chromatic", "lightScale", "reflection", "fiberSilk", "scatter", "densityMode"] },
    { key: "behavior", ru: "Поведение", en: "Behavior",
      keys: ["intensity", "speed", "turbulence", "magnet", "motion", "stateReactive",
          "strata", "signatures", "interactive", "transfers", "contextPhysics",
          "magnetic", "choreography", "semanticChoreography", "aureaComposition",
          "smartComposition", "sculptedAnatomy", "materialDesign", "spatialMorph", "luxOptics", "harmonia", "readingCalm"] },
    { key: "workspace", ru: "Пресеты", en: "Presets", keys: [] },
    { key: "system", ru: "Диагностика", en: "System",
      keys: ["quality", "adaptive", "renderer", "frameBudget", "core3d", "neural"] }
]

var studioPresets = [
    { name: "Harmonia · Unified Atelier", values: { semanticChoreography:true, aureaComposition:true, smartComposition:true, sculptedAnatomy:true, materialDesign:true, spatialMorph:true, luxOptics:true, harmonia:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Genesis Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 115, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Genesis Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 115, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Apotheosis Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 105, flowWidth: 160, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 115, bloom: 115, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Apotheosis Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 105, flowWidth: 160, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 115, bloom: 115, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Hyperion Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 155, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 115, bloom: 110, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Hyperion Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 155, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 115, bloom: 110, branching: 135, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Singularity Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 115, branching: 125, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Singularity Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 115, branching: 125, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Quantum Native Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 105, branching: 125, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Quantum Native Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 150, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 120, bloom: 105, branching: 125, microstructure: 110, reflection: 115, tessellation: 100, quality: "balanced" } },
    { name: "Luminous Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 110, branching: 125, microstructure: 110, reflection: 110, tessellation: 100, quality: "balanced" } },
    { name: "Luminous Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 110, lightFocus: 110, branching: 125, microstructure: 110, reflection: 110, tessellation: 100, quality: "balanced" } },
    { name: "Living Optics Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 100, branching: 125, microstructure: 110, reflection: 110, tessellation: 100, quality: "balanced" } },
    { name: "Living Optics Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 100, branching: 125, microstructure: 110, reflection: 110, tessellation: 100, quality: "balanced" } },
    { name: "Photonic Aurora", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 100, bloom: 95, tessellation: 100, glassDepth: 120, quality: "balanced" } },
    { name: "Photonic Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 120, silkFolds: 115, resonance: 100, bloom: 95, tessellation: 100, glassDepth: 120, quality: "balanced" } },
    { name: "Jubilee Native Signature", values: { spectrum: "symbiotic", palette: "aurora", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 110, silkFolds: 90, bloom: 95, tessellation: 100, glassDepth: 120, quality: "balanced" } },
    { name: "Jubilee Native Prism", values: { spectrum: "kinetic", palette: "prism", profile: "immersive", adaptive: "auto", intensity: 108, flowWidth: 140, curvature: 105, flowDensity: 100, fiberSilk: 110, silkFolds: 90, bloom: 95, tessellation: 100, glassDepth: 120, quality: "balanced" } },
    { name: "Jubilee Living", values: { spectrum: "symbiotic", palette: "aurora", profile: "living", adaptive: "auto", intensity: 100, speed: 100, tessellation: 100, flowWidth: 128, quality: "balanced", silkFolds: 85 } },
    { name: "Jubilee Prism", values: { palette: "prism", spectrum: "kinetic", profile: "immersive", adaptive: "auto", intensity: 110, speed: 100, tessellation: 85, flowWidth: 140, quality: "high", silkFolds: 100 } },
    { name: "Jubilee Focus", values: { spectrum: "symbiotic", palette: "aurora", profile: "focus", adaptive: "calm", intensity: 60, speed: 65, tessellation: 100, quality: "eco", silkFolds: 20, readingCalm: 120 } },
    { name: "Aether Living", values: { palette: "aurora", profile: "living", aetherFlow: 105, silkFolds: 110, coreMorph: 90, lightFocus: 85, aetherGlass: 110, spectralBalance: 65, flowWidth: 125, quality: "balanced" } },
    { name: "Aether Prism", values: { palette: "prism", spectrum: "kinetic", profile: "immersive", adaptive: "off", aetherFlow: 120, silkFolds: 125, coreMorph: 110, lightFocus: 105, aetherGlass: 120, spectralBalance: 55, flowWidth: 140, fiberSilk: 115, quality: "high" } },
    { name: "Aether Focus", values: { profile: "focus", adaptive: "calm", aetherFlow: 30, silkFolds: 20, coreMorph: 25, lightFocus: 25, aetherGlass: 45, spectralBalance: 70, quality: "eco", readingCalm: 120 } },
    { name: "Harmonic Living", values: { palette: "aurora", profile: "living", harmony: 105, resonance: 80, glassDepth: 110, coreEvolution: 100, branching: 120, flowWidth: 125, quality: "balanced" } },
    { name: "Harmonic Prism", values: { palette: "prism", spectrum: "kinetic", profile: "immersive", adaptive: "off", harmony: 120, resonance: 105, glassDepth: 120, coreEvolution: 120, branching: 140, flowWidth: 138, quality: "high" } },
    { name: "Harmonic Focus", values: { profile: "focus", adaptive: "calm", harmony: 60, resonance: 20, glassDepth: 60, coreEvolution: 40, branching: 25, flowDensity: 70, quality: "eco" } },
    { name: "Sovereign Living", values: { palette: "aurora", profile: "living", adaptive: "auto", branching: 100, circulation: 85, microstructure: 90, reflection: 110, readingCalm: 85, flowWidth: 120, flowDensity: 90, fiberSilk: 105, quality: "balanced" } },
    { name: "Sovereign Prism", values: { palette: "prism", spectrum: "kinetic", profile: "immersive", adaptive: "off", branching: 135, circulation: 110, microstructure: 125, reflection: 120, flowWidth: 135, curvature: 110, flowDensity: 95, fiberSilk: 115, quality: "high" } },
    { name: "Sovereign Work", values: { profile: "focus", adaptive: "calm", branching: 25, circulation: 15, microstructure: 20, reflection: 35, readingCalm: 120, densityMode: 65, quality: "eco" } },
    { name: "Unified Living", values: { palette: "aurora", profile: "living", adaptive: "auto", flowWidth: 115, curvature: 95, flowDensity: 90, chromatic: 35, lightScale: 100, fiberSilk: 105, scatter: 85, quality: "balanced" } },
    { name: "Unified Prism", values: { palette: "prism", spectrum: "kinetic", profile: "immersive", adaptive: "off", flowWidth: 125, curvature: 115, flowDensity: 100, chromatic: 55, lightScale: 100, fiberSilk: 115, quality: "high" } },
    { name: "Transcendent Aurora", values: { palette: "aurora", profile: "living", adaptive: "auto", fiberSilk: 110, scatter: 85, hierarchy: 100, spectrum: "symbiotic" } },
    { name: "Transcendent Prism", values: { palette: "prism", profile: "immersive", adaptive: "off", fiberSilk: 120, scatter: 95, hierarchy: 85, spectrum: "kinetic", intensity: 105 } },
    { name: "Quiet Focus", values: { palette: "native", fiberSilk: 45, scatter: 35, profile: "focus", adaptive: "calm", intensity: 72, speed: 65, quality: "eco", spectrum: "symbiotic", bloom: 65, membrane: 45 } },
    { name: "Emergent Living", values: { palette: "native", fiberSilk: 90, scatter: 65, profile: "living", adaptive: "auto", intensity: 100, speed: 100, quality: "balanced", spectrum: "symbiotic", bloom: 95, membrane: 85 } },
    { name: "Kinetic Immersive", values: { palette: "native", fiberSilk: 110, scatter: 85, profile: "immersive", adaptive: "off", intensity: 115, speed: 115, quality: "high", spectrum: "kinetic", bloom: 110, membrane: 105 } }
]

var palettes = {
    aurora: ["#25f8c8", "#6bff99", "#24bdff", "#8175ff", "#da8bff"],
    solar: ["#f85376", "#ff9849", "#ffe29b", "#e96e9f", "#985dff"],
    prism: ["#ff506e", "#ffab47", "#ffe873", "#54f6a1", "#36ceff", "#9274ff", "#fa74d9"]
}

var spectrumPalettes = {
    symbiotic: ["#25f8c8", "#16d8ff", "#8f66ff", "#41ffe5"],
    kinetic: ["#ff556b", "#ffaf45", "#ffe85a", "#59ff8e", "#37d8ff", "#8c6cff", "#ff63e7"]
}

function optionValues(key) {
    var values = {
        theme: ["symbiotic", "obsidian", "photon"],
        spectrum: ["symbiotic", "kinetic"],
        profile: ["living", "immersive", "focus"],
        quality: ["eco", "balanced", "high"],
        adaptive: ["auto", "calm", "off"],
        renderer: ["auto", "reference", "reference-canvas", "qml", "canvas"],
        topology: ["adaptive", "ring", "star"],
        palette: ["native", "aurora", "solar", "prism", "custom"]
    }
    return values[key] || []
}

function paletteFor(settings) {
    var config = settings || defaults
    var key = String(config.palette || "native")
    if (key === "native")
        return spectrumPalettes[config.spectrum === "kinetic" ? "kinetic" : "symbiotic"]
    if (key === "custom")
        return ["colorA", "colorB", "colorC", "colorD", "colorE"].map(function(colorKey) {
            return String(config[colorKey] || defaults[colorKey])
        })
    return palettes[key] || palettes.aurora
}


var legacyPresets = [
    { name: "Forma · Adaptive Atelier", values: { aureaComposition:true, smartComposition:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Aurea · Living Architecture", values: { aureaComposition:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Anima · Sculpted Intelligence", values: { aureaComposition:true, smartComposition:true, sculptedAnatomy:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Tempo · Living Sequence", values: { aureaComposition:true, smartComposition:true, sculptedAnatomy:true, temporalDesign:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Materia · Optical Atelier", values: { aureaComposition:true, smartComposition:true, sculptedAnatomy:true, temporalDesign:true, materialDesign:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Lux · Spectral Atelier", values: { aureaComposition:true, smartComposition:true, sculptedAnatomy:true, temporalDesign:true, materialDesign:true, spatialMorph:true, luxOptics:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Morphos · Living Continuity", values: { aureaComposition:true, smartComposition:true, sculptedAnatomy:true, temporalDesign:true, materialDesign:true, spatialMorph:true, renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"living", adaptive:"auto", intensity:94, flowWidth:134, curvature:108, fiberSilk:118, silkFolds:112, bloom:94, resonance:105, branching:112, readingCalm:125, quality:"balanced" } },
    { name: "Noesis · Semantic Aurora", values: { renderer:"auto", spectrum:"symbiotic", palette:"aurora", profile:"immersive", adaptive:"auto", intensity:105, flowWidth:145, curvature:108, fiberSilk:118, silkFolds:112, bloom:108, resonance:110, branching:120, readingCalm:105, quality:"balanced" } }
]
var builtPresets = legacyPresets.concat(studioPresets)

function factoryVisual() {
    return sanitizeVisual(Object.assign({}, defaults, studioPresets[0].values, {
        intensity:78, flowWidth:112, bloom:60, aura:48, caustics:20, emissive:32,
        reflection:36, lightFocus:35, fluid:40, branching:70, microstructure:45,
        silkFolds:80, memory:35, readingCalm:140, frameBudget:100
    }))
}

// Historical presets remain data for compatibility/testing, not modes of the
// live shell. One composition owns all artistic subsystems. Only practical
// user preferences can cross this boundary, including reduced motion.
var userVisualKeys = ["motion", "left", "right", "compact", "ctx", "graphShare",
    "quality", "intensity", "speed"]

function unifiedVisual(values) {
    const next = factoryVisual()
    const previous = sanitizeVisual(values)
    for (const key of userVisualKeys)
        if (values && Object.prototype.hasOwnProperty.call(values, key))
            next[key] = previous[key]
    // Cap legacy presentation intensity; keep accessibility and layout intact.
    next.intensity = Math.min(100, next.intensity)
    next.safeGraphics = !!values && values.safeGraphics === true
    return next
}

function resetUnifiedVisual(values) {
    const next = factoryVisual()
    const previous = sanitizeVisual(values)
    for (const key of ["motion", "left", "right", "compact", "ctx", "graphShare"])
        next[key] = previous[key]
    // Resetting aesthetics must not unexpectedly restart an unsafe GPU path.
    next.safeGraphics = !!values && values.safeGraphics === true
    return next
}

// A portable profile is data, never QML/JavaScript. Drop unknown fields,
// validate each known field and preserve explicitly chosen layout/motion.
function sanitizeVisual(values) {
    const input = values && typeof values === "object" && !Array.isArray(values) ? values : ({})
    const result = Object.assign({}, defaults)
    for (const key of Object.keys(defaults)) {
        if (!Object.prototype.hasOwnProperty.call(input, key)) continue
        const value = input[key]
        if (typeof defaults[key] === "boolean") {
            if (typeof value === "boolean") result[key] = value
        } else if (typeof defaults[key] === "number") {
            const limit = ranges[key] || ({left:[180,420],right:[240,480]})[key]
            if (typeof value === "number" && Number.isFinite(value) && limit)
                result[key] = Math.max(limit[0], Math.min(limit[1], value))
        } else if (/^color[A-E]$/.test(key)) {
            if (typeof value === "string" && /^#[0-9a-fA-F]{6}$/.test(value)) result[key] = value
        } else if (optionValues(key).indexOf(value) >= 0) {
            result[key] = value
        }
    }
    return result
}

function applyProfile(current, profile) {
    const next = Object.assign({}, defaults, profile || ({}))
    const previous = sanitizeVisual(current)
    const preserve = ["theme", "motion", "left", "right", "compact", "ctx", "graphShare"]
    for (const key of preserve) next[key] = previous[key]
    return sanitizeVisual(next)
}

function visualSnapshot(values) {
    const source = sanitizeVisual(values)
    const result = ({})
    for (const key of visualKeys) result[key] = source[key]
    return result
}

function decodeProfile(text) {
    if (typeof text !== "string" || text.length > 65536) return null
    try {
        const item = JSON.parse(text)
        if (!item || item.schema !== "gigaforge.visual-preset" || item.version !== 1
                || typeof item.name !== "string" || !item.name.trim()
                || !item.values || typeof item.values !== "object" || Array.isArray(item.values)) return null
        if (!visualKeys.some(function(key) { return Object.prototype.hasOwnProperty.call(item.values, key) })) return null
        return {name: item.name.trim().slice(0, 80), values: visualSnapshot(item.values)}
    } catch (error) { return null }
}
