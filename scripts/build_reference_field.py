"""Build the optics-only host from the immutable standalone reference.
The original remains byte-for-byte unchanged. Rebuilding is deterministic.
Legacy snapshots (no semanticEnabled) retain the original arithmetic/geometry.
"""
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parents[1]
source = ROOT / 'docs/jubilee/TheReference.html'
folder = ROOT / 'gigaforge/desktop/qml/photonic'

# Only replace time multiplications that would otherwise teleport photons or
# rephase a wave when speed changes, plus the conditional state-route allocation.
# The spline, per-fiber displacement, perspective and optical passes stay intact.
PATCHES = [
    ('t*(.19+.04*bh.pulse)', '(.19*t+.04*(window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse))'),
    ('t*(.44+.08*bh.pulse)', '(.44*t+.08*(window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse))'),
    ('t*(.18+.04*bh.pulse)', '(.18*t+.04*(window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse))'),
    ('t*(.62+.10*bh.pulse)', '(.62*t+.10*(window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse))'),
    ('t*(.78+.16*bh.pulse)', '(.78*t+.16*(window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse))'),
    ('t*(.018+.022*hash(i+100+r.seed))*bh.pulse*(sig?sig.trail:1)*ch.flow*ch.dir',
     '(window.GFPhotonicHost?.transportTime(t)??t*bh.pulse*ch.flow*ch.dir)*(.018+.022*hash(i+100+r.seed))*(sig?sig.trail:1)'),
    ('uTime,uWidth,uSeed,uPower,uWarp,uBeat,uFreq', 'uTime,uWidth,uSeed,uPower,uWarp,uBeat,uPulseTime,uTransport,uFreq'),
    ('uTime*(.19+.04*uBeat)', '(.19*uTime+.04*uPulseTime)'),
    ('uTime*(.035+.04*h(i+100.+uSeed))*uFlow*uDir', 'uTransport*(.035+.04*h(i+100.+uSeed))'),
    ("this.f(p,'uDir',ch.dir);", "this.f(p,'uDir',ch.dir);this.f(p,'uPulseTime',window.GFPhotonicHost?.pulseTime(t)??t*bh.pulse);this.f(p,'uTransport',(window.GFPhotonicHost?.transportTime(t)??t*bh.pulse*ch.flow*ch.dir)*(sig?.trail||1));"),
    ('gain=Math.min(.9,amount*(1-a.dist/100)*(attentionWeights[p.role]??1))', 'gain=Math.min(.9,amount*(1-a.dist/100)*(attentionWeights[p.role]??1)*(window.GFPhotonicHost?.routeVisibility(a.r)??1))'),
    # FORMA: the secondary optical passes also respect the spatial budget.
    ('Math.min(.38,gain*.13)', 'Math.min(.38,gain*.13*(window.GFPhotonicHost?.panelGain(p.role)??1))'),
    ('Math.min(.76,gain*.42)', 'Math.min(.76,gain*.42*(window.GFPhotonicHost?.panelGain(p.role)??1))'),
    ('cfg.emissive/150*cfg.optics/150*power*(attentionWeights[p.role]??1)', 'cfg.emissive/150*cfg.optics/150*power*(attentionWeights[p.role]??1)*(window.GFPhotonicHost?.panelGain(p.role)??1)'),
    ('ctx.globalAlpha=gain*.30;ctx.strokeStyle=g;', 'ctx.globalAlpha=gain*.30*(window.GFPhotonicHost?.panelGain(p.role)??1);ctx.strokeStyle=g;'),
    ('ctx.globalAlpha=gain*.36;ctx.strokeStyle=sheen;', 'ctx.globalAlpha=gain*.36*(window.GFPhotonicHost?.panelGain(p.role)??1);ctx.strokeStyle=sheen;'),
    ('Math.min(.9,power*p*calm*(attentionWeights[a.r.role]??1))', 'Math.min(.9,power*p*calm*(attentionWeights[a.r.role]??1)*(window.GFPhotonicHost?.smartRouteGain(a.r)??1))'),
    ('(window.GFPhotonicHost?.routeVisibility(a.r)??1));if(gain<.02)', '(window.GFPhotonicHost?.routeVisibility(a.r)??1)*(window.GFPhotonicHost?.panelGain(p.role)??1));if(gain<.02)'),
    # HARMONIA: one final Canvas mask, including the architectural outlines.
    ("ctx.globalCompositeOperation='destination-out';ctx.globalAlpha=1;ctx.drawImage(readMaskCanvas,0,0,W,H);ctx.globalCompositeOperation=cfg.theme", "if(!window.GFPhotonicHost?.unifiedMask()){ctx.globalCompositeOperation='destination-out';ctx.globalAlpha=1;ctx.drawImage(readMaskCanvas,0,0,W,H);}ctx.globalCompositeOperation=cfg.theme"),
    ("ctx.globalCompositeOperation='source-over';ctx.globalAlpha=1;framePalette=null;}", "if(window.GFPhotonicHost?.unifiedMask()){ctx.globalCompositeOperation='destination-out';ctx.globalAlpha=1;ctx.drawImage(readMaskCanvas,0,0,W,H);}ctx.globalCompositeOperation='source-over';ctx.globalAlpha=1;framePalette=null;}"),
    ("const r=routes[row],agent=r.kind==='agent',steps=routeSteps19(r,q.steps),running=this.uniforms", "const r=routes[row];if(window.GFPhotonicHost?.skipRoute(r))continue;const agent=r.kind==='agent',steps=routeSteps19(r,q.steps),running=this.uniforms"),
        ("for(const r of routes){if(!r.policies)r.policies=", "for(const r of routes){if(window.GFPhotonicHost?.skipRoute(r)){r.forces=zeroForces;continue;}if(!r.policies)r.policies="),
        # MORPH: update only the spline texture during a spatial transition.
    ('this.routeRef=routes;this.forceWasActive=true;', 'this.routeRef=routes;this.morphRevision=window.GFPhotonicHost?.morphRevision()??0;this.forceWasActive=true;'),
    # Masks have their own lifetime: scrolling text must not rebuild spline textures.
    ('this.tex(this.force,g.RGBA32F,257,n,g.RGBA,g.FLOAT,this.forceData);const c=this.maskCanvas', 'this.tex(this.force,g.RGBA32F,257,n,g.RGBA,g.FLOAT,this.forceData);}if(this.maskRef!==masks){this.maskRef=masks;const c=this.maskCanvas'),
    ('  const forceActive=routes.some', '  const revision=window.GFPhotonicHost?.morphRevision()??0;if(this.morphRevision!==revision){const a=new Float32Array(257*n*4);routes.forEach((r,i)=>r.base.forEach((b,j)=>a.set(b,(i*257+j)*4)));g.bindTexture(g.TEXTURE_2D,this.base);g.texSubImage2D(g.TEXTURE_2D,0,0,0,257,n,g.RGBA,g.FLOAT,a);this.morphRevision=revision;}\n  const forceActive=routes.some'),
    ('uniform sampler2D src;uniform vec2 delta;uniform int extract;vec4 tap(vec2 p){vec4 c=texture(src,p);if(extract==1){', 'uniform sampler2D src,luxMask;uniform vec2 delta;uniform int extract,luxProtect;vec4 tap(vec2 p){vec4 c=texture(src,p);if(extract==1){if(luxProtect==1)c*=1.-texture(luxMask,vec2(p.x,1.-p.y)).r;'),
    ("this.i(p,'extract',1);g.drawArrays(g.TRIANGLES,0,3);", "this.i(p,'extract',1);this.i(p,'luxProtect',lux?1:0);this.bind(p,'luxMask',this.mask,1);g.drawArrays(g.TRIANGLES,0,3);"),
    ('uniform sampler2D scene,bloom,maskTex;uniform vec2 pixel;uniform float glow,glass,time;', 'uniform sampler2D scene,bloom,maskTex,wideBloom;uniform vec2 pixel;uniform float glow,glass,time,luxExposure,luxWide;uniform int luxEnabled;'),
    ('if(glow>0.)c+=texture(bloom,uv).rgb*glow;float peak=', 'if(glow>0.)c+=texture(bloom,uv).rgb*glow;if(luxEnabled==1&&luxWide>0.)c+=texture(wideBloom,uv).rgb*luxWide;float peak='),
    ('float energy=1.-exp(-peak*1.35);vec3 hue=c/max(peak,.0001);vec3 rgb=pow(clamp(hue,0.,1.),vec3(.72))*energy;', 'float energy=1.-exp(-peak*1.35*(luxEnabled==1?luxExposure:1.));vec3 hue=c/max(peak,.0001);vec3 rgb=pow(clamp(hue,0.,1.),vec3(luxEnabled==1?.85:.72))*energy;'),
    ('const [scene,halfA,halfB]=this.targets;this.targetBind(scene);', 'const [scene,halfA,halfB]=this.targets;const lux=window.GFPhotonicHost?.luxSettings();const wide=!!lux&&cfg.bloom>0&&effectBudget.optics>.40;if(wide&&this.targets.length===3){this.targets.push(this.target(Math.max(1,scene.w>>2),Math.max(1,scene.h>>2)));this.targets.push(this.target(Math.max(1,scene.w>>2),Math.max(1,scene.h>>2)));}this.targetBind(scene);'),
    ('  this.targetBind(null);const c=this.composite;', "  if(wide){const [a,b]=this.targets.slice(3);const p=this.blur;this.use(p);this.targetBind(a);this.bind(p,'src',halfB.t,0);this.v(p,'delta',2.2/a.w,0);this.i(p,'extract',0);g.drawArrays(g.TRIANGLES,0,3);this.targetBind(b);this.bind(p,'src',a.t,0);this.v(p,'delta',0,2.2/a.h);g.drawArrays(g.TRIANGLES,0,3);}\n  this.targetBind(null);const c=this.composite;"),
    ("this.f(c,'glow',effectBudget.optics>.18?cfg.bloom/100*.75*effectBudget.optics:0);", "this.i(c,'luxEnabled',lux?1:0);this.f(c,'luxExposure',lux?.exposure??1);this.bind(c,'wideBloom',wide?this.targets[4].t:halfB.t,3);this.f(c,'luxWide',wide?lux.far*effectBudget.optics*1.8:0);this.f(c,'glow',cfg.bloom>0&&effectBudget.optics>.18?(lux?lux.near*2:cfg.bloom/100*.75)*effectBudget.optics:0);"),
    ('if(selected===1)route(', 'if(selected===1||window.GFPhotonicHost?.semanticOn())route('),
    ('if(selected===2&&R)route(', 'if((selected===2||window.GFPhotonicHost?.semanticOn())&&R)route('),
    ('if(selected===3&&C)route(', 'if((selected===3||window.GFPhotonicHost?.semanticOn())&&C)route('),
    ('if(selected===4&&G)route(', 'if((selected===4||window.GFPhotonicHost?.semanticOn())&&G)route('),
    ('if(selected===6&&CH&&R)route(', 'if((selected===6||window.GFPhotonicHost?.semanticOn())&&CH&&R)route('),
    # Desktop-only resource limits; the immutable reference is unchanged.
    ("this.hdr=!!g.getExtension('EXT_color_buffer_float')&&!!g.getExtension('EXT_float_blend');", "this.hdr=!window.GFPhotonicHost?.safeLdr()&&!!g.getExtension('EXT_color_buffer_float')&&!!g.getExtension('EXT_float_blend');"),
    ("q.dpr,Math.sqrt(2800000/(W*H))", "q.dpr,Math.sqrt((window.GFPhotonicHost?.pixelBudget()??2800000)/Math.max(1,W*H))"),
    ("qualities[cfg.quality].dpr,Math.sqrt(2800000/(W*H))", "qualities[cfg.quality].dpr,Math.sqrt((window.GFPhotonicHost?.pixelBudget()??2800000)/Math.max(1,W*H))"),
    ("c.width=canvas.width;c.height=canvas.height;m.setTransform(dpr,0,0,dpr,0,0);", "if(c.width!==canvas.width||c.height!==canvas.height){c.width=canvas.width;c.height=canvas.height;}m.setTransform(1,0,0,1,0,0);m.clearRect(0,0,c.width,c.height);m.setTransform(dpr,0,0,dpr,0,0);"),
    # Stable backing stores, bounded masks and sticky desktop GPU fallback.
    ("canvas.width=Math.max(1,Math.round(W*dpr));canvas.height=Math.max(1,Math.round(H*dpr));ctx.setTransform(dpr,0,0,dpr,0,0);routes=[];", "const cw=Math.max(1,Math.round(W*dpr)),ch=Math.max(1,Math.round(H*dpr));if(canvas.width!==cw||canvas.height!==ch){canvas.width=cw;canvas.height=ch;}ctx.setTransform(dpr,0,0,dpr,0,0);routes=[];"),
    ("this.targets=[this.target(w,h),this.target(Math.max(1,w>>1),Math.max(1,h>>1)),this.target(Math.max(1,w>>1),Math.max(1,h>>1))];this.routeRef=null;", "this.targets=[this.target(w,h),this.target(Math.max(1,w>>1),Math.max(1,h>>1)),this.target(Math.max(1,w>>1),Math.max(1,h>>1))];this.routeRef=null;this.maskRef=null;"),
    ("c.width=Math.max(1,Math.ceil(W));c.height=Math.max(1,Math.ceil(H));m.fillStyle='#000';m.fillRect(0,0,c.width,c.height);m.strokeStyle='#00ff00';", "const mw=window.GFPhotonicHost?.safeLdr()?this.el.width:Math.max(1,Math.ceil(W)),mh=window.GFPhotonicHost?.safeLdr()?this.el.height:Math.max(1,Math.ceil(H));if(c.width!==mw||c.height!==mh){c.width=mw;c.height=mh;}m.setTransform(1,0,0,1,0,0);m.fillStyle='#000';m.fillRect(0,0,c.width,c.height);m.setTransform(mw/Math.max(1,W),0,0,mh/Math.max(1,H),0,0);m.strokeStyle='#00ff00';"),
    ("this.forceData=new Float32Array(a.length);this.tex(this.force", "this.baseData=a;this.forceData=new Float32Array(a.length);this.tex(this.force"),
    ("if(this.morphRevision!==revision){const a=new Float32Array(257*n*4);", "if(this.morphRevision!==revision){const a=this.baseData;a.fill(0);"),
    ("this.forceWasActive=forceActive;routes.forEach", "this.forceWasActive=forceActive;this.forceData.fill(0);routes.forEach"),
    ("const usingGPU=timedEffect('gpu',()=>gpuRender(budgetQuality(q,'fibers'),power,t));", "const usingGPU=timedEffect('gpu',()=>gpuRender(budgetQuality(q,'fibers'),power,t));if(!usingGPU&&window.GFPhotonicHost?.canvasBudget)Object.assign(q,window.GFPhotonicHost.canvasBudget(q));"),
    (" targetBind(t){const g=this.g;", " dispose(){const g=this.g;if(g.isContextLost())return;for(const t of this.targets){g.deleteFramebuffer(t.fb);g.deleteTexture(t.t)}this.targets=[];for(const t of [this.base,this.force,this.mask])g.deleteTexture(t);for(const p of [this.ribbon,this.photons,this.blur,this.composite])g.deleteProgram(p.p);g.deleteVertexArray(this.vao);}\n targetBind(t){const g=this.g;"),
    ("catch(e){gpuFailure=String(e.message||e);el.style.display='none';gpuActive=false;return false}", "catch(e){gpuFailure=String(e.message||e);try{gpu?.dispose()}catch(_){}gpu=null;el.style.display='none';gpuActive=false;return false}"),
    ("()=>{gpu=null;gpuFailure='';wake()});", "()=>{gpu=null;if(!window.GFPhotonicHost?.safeLdr())gpuFailure='';wake()});"),
]
SCRIPTS = '<script src="composition.js"></script><script src="semantic.js"></script><script src="morph.js"></script><script src="lux.js"></script><script src="harmonia.js"></script><script src="host-budget.js"></script><script src="host-adapter.js"></script>'

# The standalone reference is an entire demo application. The embedded host
# needs only its math, shaders and two transparent layers. Extract sections by
# unique markers so a source revision fails loudly instead of silently pulling
# the demo's CSS, example chat, controls, storage or event handlers into Qt.
HOST_SHELL = """<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>GigaForge · Optics</title>
<style>
html,body,#shell,canvas{position:absolute;inset:0;width:100%;height:100%;margin:0;overflow:hidden;background:transparent;pointer-events:none}
#gpuField{display:none}
</style></head>
<body aria-hidden="true"><div id="shell" inert><canvas id="gpuField"></canvas><canvas id="field"></canvas></div>
<script>
'use strict';
const $=id=>document.getElementById(id);
"""


def _section(source: str, start: str, end: str) -> str:
    for marker in (start, end):
        if source.count(marker) != 1:
            raise ValueError(f'Unexpected optics section marker: {marker}')
    return source[source.index(start):source.index(end, source.index(start) + len(start))]


def _optics_page(raw: str) -> str:
    # Keep visual validation and the original frame governor. Only native Qt
    # supplies geometry, masks, graph events, focus, state and motion settings.
    script = ''.join((
        _section(raw, 'const states=[', 'const nav=['),
        _section(raw, 'const defaults={', 'try{cfg={...cfg,'),
        "\nlet selected=0,view='chat',simPulse=-99,simTime=0,neuralStart=-99;\n",
        _section(raw, 'const reduced=matchMedia(', 'const visualSnapshot='),
        _section(raw, 'let topologyGhosts=', 'const save='),
        'function activeFor(){return null}\n',
        _section(raw, '// Living Flow Engine:', 'function setText20('),
        _section(raw, 'function frame(now)', "setText20('engineStatus'"),
        '}if(moving||geoPending||dirty)raf=requestAnimationFrame(frame)}\n',
        _section(raw, '// Quantum Fiber Renderer', '// Preset studio:'),
    ))
    # Remove demo-only branches while retaining all spline, transport, timing,
    # exposure and masking code. There is deliberately no synthetic/focus DOM.
    for start, end, replacement in (
        ('const el=document.activeElement;', 'if(pointerField.active)add(', ''),
        ("const node=document.querySelector('.graph-node.running')", "function fieldForceAt(", "}\n"),
        ('function enterDemo()', 'const edgeKey=', ''),
        ('function topologyEdges()', 'function buildNetwork(', 'function topologyEdges(){return hostEdges.slice()}\n'),
        ('function rect(el)', 'function catmull(', 'function rect(id){return null}\n'),
        ('const active=document.activeElement,area=', 'focusTarget=area?', 'const area=window.GFPhotonicHost?.attentionArea();'),
        ('const el=$(({hero:', 'function geometry()', '}}\n'),
        ('// Protect all navigation text,', 'buildSovereignGeometry(A,C,L,R);', ''),
        ('// Local demo network.', 'function opticalMembranes(', 'function drawBridgeSignals(power,t){}\n'),
    ):
        script = script.replace(_section(script, start, end), replacement, 1)
    for old, new in (
        ("let bridgeSource='demo'", "let bridgeSource='host'"),
        ("&&!document.querySelector('dialog[open]')", ''),
        ("visible=!document.hidden", "visible=false"),
        ('!!document.activeElement?.closest("#prompt,input,textarea,[contenteditable=true]")', 'window.GFPhotonicHost?.typing()'),
        ("document.querySelectorAll('.graph-node').forEach((n,i)=>{const r=rect(n);", "hostEdges.forEach(({to:i})=>{const r=rect('node'+i);"),
        ('updateNetworkLabel();', ''),
        ('buildSovereignGeometry(A,C,L,R);rebuildReadMask();', 'buildSovereignGeometry(A,C,L,R);'),
        ('drawNeural(power,t);', 'drawBridgeSignals(power,t);'),
        ('if($("studioDiagnostics")&&$("settingsDialog").open)updateStudioDiagnostics();', ''),
        ('if(spectrumOn())addStops(bg,', 'if(window.GFPhotonicHost?.atmosphere())addStops(bg,window.GFPhotonicHost.atmosphere());else if(spectrumOn())addStops(bg,'),
    ):
        if script.count(old) != 1:
            raise ValueError(f'Unexpected host-only marker: {old}')
        script = script.replace(old, new, 1)
    # Pass IDs rather than DOM elements. No fake buttons / nodes are needed.
    for name in ('sidebar', 'context', 'hero', 'composer', 'graphArea', 'heroCore',
                 'graphCore', 'graphFoot', 'chat', 'orchestration'):
        script = script.replace(f"$('{name}')", f"'{name}'")
    return HOST_SHELL + script + '</script>' + SCRIPTS + '</body></html>\n'


def build(raw: str) -> str:
    for old,new in PATCHES:
        assert raw.count(old)==1, f'Unexpected reference patch anchor: {old}'
        raw=raw.replace(old,new,1)
    return _optics_page(raw)

if __name__ == '__main__':
    raw=source.read_bytes()
    (folder/'reference-field.html').write_bytes(build(raw.decode('utf-8')).encode('utf-8'))
    print('Immutable reference SHA256:',hashlib.sha256(raw).hexdigest())
