// Run the packaged optics engine, material adapter and real shader uniform path.
// Canvas / GL are recording stubs, not a graphics driver or a pixel comparison.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const dir = path.join(__dirname, '../gigaforge/desktop/qml/photonic');
const html = fs.readFileSync(path.join(dir, 'reference-field.html'), 'utf8');
assert.equal((html.match(/<canvas /g) || []).length, 2);
assert.doesNotMatch(html, /<(button|input|dialog|form|textarea|select)\b|localStorage|GigaForgeFlow|\.innerHTML/);
assert.match(html, /default-src 'none'/);

const noop = () => {};
const gradient = () => ({addColorStop: noop});
const makeCanvas = () => {
    const ctx = new Proxy({createLinearGradient:gradient, createRadialGradient:gradient},
        {get(obj, key) {return obj[key] ?? noop;}});
    return {style:{}, getContext(kind) {assert.equal(kind, '2d'); return ctx;}};
};
const elements = {field:makeCanvas(), gpuField:makeCanvas(), shell:{
    getBoundingClientRect:()=>({width:980,height:660}), classList:{contains:()=>false},
}};
elements.gpuField.addEventListener = noop;
let resize;
const realm = vm.createContext({
    performance, console, innerWidth:980, devicePixelRatio:1,
    requestAnimationFrame:()=>1, cancelAnimationFrame:noop,
    matchMedia:()=>({matches:false,addEventListener:noop}),
    ResizeObserver:class {constructor(callback){resize=callback;} observe(){}},
    document:{
        hidden:false, addEventListener:noop,
        createElement(tag){assert.equal(tag,'canvas');return makeCanvas();},
        getElementById(id){assert(Object.hasOwn(elements,id));return elements[id];},
    },
});
const run = source => vm.runInContext(source, realm);
run('window=globalThis');
for(const [,file,content] of html.matchAll(/<script(?: src="([a-z-]+\.js)")?>([\s\S]*?)<\/script>/g))
    run(file ? fs.readFileSync(path.join(dir,file),'utf8') : content);
const host = realm.GFPhotonicHost;
resize();
run('frame(150)');
assert.equal(host.report().frames,0); // no demo startup before a native snapshot

const rect = (x,y,w,h) => ({x,y,w,h});
const snapshot = {
    version:1, active:true, motion:true, renderer:'canvas', state:2, view:'forge',
    settings:{quality:'eco',intensity:78,palette:'aurora',adaptive:'auto'},
    rects:{hero:rect(180,32,780,140),heroCore:rect(600,50,100,95),
        composer:rect(180,460,780,150),chat:rect(180,182,780,265),
        sidebar:rect(8,50,160,550),workspace:rect(170,50,800,550),
        graphArea:rect(660,200,270,240),graphCore:rect(750,300,30,30),
        node0:rect(690,215,100,40)},
    masks:[rect(204,200,410,220)], semanticEnabled:true,
    semantic:{activity:'research'}, activeAgents:[0], spatialMorph:true,
    compositionEnabled:true, smartComposition:true, luxOptics:true,
};
const material = (theme, color) => ({theme,stops:Array(5).fill(color)});
const palettes = [
    material('jubilee','#ff0000'), material('verdant','#00ff00'),
    material('graphite','#0000ff'), material('pearl','#404040'),
];
let previous;
for(const optics of palettes) {
    host.update({...snapshot,optics});
    const report = previous ? host.step(.025) : host.capture(1.5);
    assert(report.ok,report.error);
    assert.equal(report.optics.theme,optics.theme);
    assert.equal(report.semantic.tint,optics.stops[0]);
    assert.equal(run('cfg.theme'),optics.theme==='pearl'?'photon':'symbiotic');
    assert(run('buildFramePalette(1).flat().every(c=>c===liveTint)'));
    assert(run('panelFields.length>1 && panelFields.every(p=>p.color===liveTint)'));
    assert(run('routes.some(r=>r.edge&&r.edge.to===0)'));
    assert(host.safeLdr() && host.unifiedMask() && host.pixelBudget()<=650000);
    assert(report.harmonia.allocated<=report.harmonia.cap+1e-10);
    if(previous) {
        assert(report.phase>previous.phase);
        assert.equal(report.geometryBuilds,previous.geometryBuilds);
        assert.equal(report.maskBuilds,previous.maskBuilds);
        assert.equal(report.routes,previous.routes);
    }
    // The WebGL path must not silently fall back to the original Aurora palette.
    const gpuColors=run(`(()=>{
        let colors;
        const sink={i(){},f(){},u(){},el:{width:980},g:{uniform3fv(_,a){colors=Array.from(a)}}};
        framePalette=buildFramePalette(simTime);
        QuantumGPU.prototype.uniforms.call(sink,{},routes[0],0,qualities.eco,1,simTime);
        framePalette=null;
        return colors;
    })()`);
    assert(gpuColors.length>=15);
    gpuColors.forEach((value,i)=>{
        const offset=1+2*(i%3);
        const channel=parseInt(optics.stops[0].slice(offset,offset+2),16);
        assert(Math.abs(value-(channel/255)**1.65)<1e-6);
    });
    previous=report;
}
for(const optics of [material('unknown','#112233'),material('pearl','#00112233'),
    material('pearl','var(--unused)'),{theme:'pearl',stops:Array(5)},
    {theme:'pearl',stops:['#fff']}]) {
    assert.equal(host.update({...snapshot,optics}).error,'invalid material optics');
    assert.equal(host.report().optics.theme,'pearl');
}
const stops=['#123456','#abcdef','#112233','#556677','#aabbcc'];
host.update({...snapshot,optics:{theme:'pearl',stops},motion:false,typing:true});
const paused=host.step(.25);
assert.equal(paused.phase,previous.phase);
assert.equal(paused.geometryBuilds,previous.geometryBuilds);
assert.equal(paused.attention.mode,'compose');
assert.deepEqual(Array.from(run('rawPaletteSet()[0]')),stops);
assert.deepEqual(Array.from(run('rawPaletteSet()[1]')),stops);
host.update(snapshot);
const legacy=host.step(.025);
assert(legacy.ok && !legacy.optics);
assert.equal(run('rawPaletteSet()[0][0]'),'#25f8c8');
console.log('PASS: optics only; four materials, semantic/GL tint, in-place geometry, pause, validation and legacy fallback');
