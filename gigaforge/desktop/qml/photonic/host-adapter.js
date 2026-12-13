/* Harness adapter: extends the original choreography and keeps its spatial equations.
 * The embedded page contains only the optical engine and transparent canvases.
 * Only local geometry, visual settings and bounded activity metadata enter it. */
(() => {
  'use strict';
  const originalGeometry = geometry;
  let morphActive=[], morphRevision=0, spatialInitialized=false;
  let luxLive=null,luxCanvas=false, harmonyReport=null,harmonyBudget=null;
  const harmonyOn=()=>snapshot?.harmonia===true;
  const luxOn=()=>snapshot?.luxOptics===true;
  const morphOn=()=>snapshot?.spatialMorph===true;
  let snapshot = null, geometryKey = '', maskKey = '', settingsKey = '', first = true;
  let rendered = 0, geometryBuilds=0, failure = '', hostFocus = null, lastClick=0;
  let maskPending=false, maskBuilds=0;
  // Only the native shell owns appearance. Do not select or persist another
  // visual profile in the renderer. Isolated legacy captures without optics
  // still use the original palette, spectrum, theme and semantic colours.
  const validHex = value => typeof value === 'string' && /^#[0-9a-f]{6}$/i.test(value);
  function cleanOptics(value) {
    if (!value || !['jubilee','graphite','verdant','pearl'].includes(value.theme)
        || !Array.isArray(value.stops) || value.stops.length !== 5) return null;
    const stops = Array.from(value.stops);
    return stops.every(validHex) ? {theme:value.theme, stops} : null;
  }
  let optics=null, materialBands=null, atmosphere=null;
  const legacyBands=rawPaletteSet, legacyFieldColor=uiFieldColor;
  rawPaletteSet=()=>materialBands || legacyBands();
  uiFieldColor=(i,fallback)=>optics ? optics.stops[i%5] : legacyFieldColor(i,fallback);
  const stateTint=i=>optics ? optics.stops[i%5] : originalTint(i);
  const panelStops={chat:3,graph:6,context:4,composer:2};
  function recolor(next) {
    const stops=next?.stops;
    optics=next;
    // Keep both bands on the same rim-to-rim ramp as the native fallback;
    // buildFramePalette still applies a distinct chromatic phase per band.
    materialBands=stops ? [stops,stops] : null;
    atmosphere=stops ? stops.map(c=>c+'0c') : null;
    // Snap only the colours, even when motion is disabled. Geometry, masks,
    // semantic phase, transport and the WebGL context remain live.
    liveTint=stateTint(selected);
    colorFloat=rgb(liveTint);
    paletteLive=null;
    for(const p of panelFields) {
      if(p.role==='hero') p.color=liveTint;
      else if(stops) p.color=stops[panelStops[p.role]%5];
    }
    for(const it of interactions) it.color=liveTint;
  }
  const originalAgentColor=getAgentColor;
  getAgentColor = i => {const c=snapshot?.colors?.[i];return validHex(c)?c:optics?optics.stops[i%5]:originalAgentColor(i);};
  // Use the reference's eight-sample glow on its actual spline. The real host
  // emits start/finish; unlike the demo it never invents lateral transfers.
  drawBridgeSignals = (power,t) => {
    if(!cfg.neural||!cfg.transfers||!motionAllowed())return;
    for(const e of (snapshot?.marks||[])){
      const v=clamp((Date.now()-e.timestamp)/1500,0,1);if(v<=0||v>=1)continue;
      const r=routes.find(r=>r.edge&&r.edge.from===-1&&r.edge.to===e.index);if(!r)continue;
      const c=e.failed?'#ff7189':e.direction==='in'?liveTint:getAgentColor(e.index);
      for(let k=0;k<8;k++){const u=clamp(v-k*.018,0,1),p=sample(r,e.direction==='in'?1-u:u,0,t);dotGlow(p[0],p[1],9-k*.8,c,Math.min(1,power*(harmonyOn()?Math.sqrt((r.harmonyGain??1)*Math.min(1,compositionGain(r))):1)*(1-k/8)*Math.sin(Math.PI*v)));}
    }
  };
  // The artistic grammar has two independent axes: the reference's phase,
  // and a task/activity signature. All continuous values are blended per frame.
  const originalChoreo=updateChoreo, originalTint=getStateColor;
  const originalPalette=buildFramePalette, originalWidth=sculptWidth, originalBend=sculptBend;
  const originalGain=routeGain;
  let semanticLive={width:1,bend:1,palette:0}, phaseWeights=Array(7).fill(0), agentGains=Array(6).fill(1);
  let colorFloat=null, semanticWasOn=false, clock=createClock();
  const phaseRoutes={120:1,121:2,122:3,123:4,124:6};
  const taskPalettes={
    dialogue:['#48efcf','#a4fff2','#22b8df','#8297ff','#b8ffe6'],
    research:['#8872ff','#557dff','#d29cff','#33dfff','#b9acff'],
    code:['#20cfff','#438cff','#a3faff','#38e6ce','#6c89ff'],
    creation:['#ec70df','#9c76ff','#ffc68d','#55dafa','#ff98d7'],
    document:['#a995ff','#d9b7ff','#68d8f6','#bdf7ea','#e6c6ff'],
    orchestration:['#ffc26e','#38e4dd','#8f9bff','#ff9e7d','#95f7d8'],
    verification:['#79e5ff','#b6faff','#449fff','#8be7d6','#deeaff']
  };
  let paletteLive=null;
  let compositionGains={}, smartPlan=null, planSnapshot=null;
  const smartOn=()=>snapshot?.compositionEnabled===true && snapshot?.smartComposition===true;
  function panelGain(role){return smartOn()?(compositionGains[role]??1):1;}
  function compositionGain(r){
    if(snapshot?.compositionEnabled!==true)return 1;
    const m=r.base?.[128], role=r.role||(m?roleAt(m[0],m[1]):'ambient');
    return compositionGains[r.edge?"edge"+r.edge.to:role]??compositionGains.ambient??1;
  }
  const originalRoleWeight=roleWeight, originalAttention=updateAttention;
  updateAttention=(dt,moving)=>{
    originalAttention(dt,moving);
    // Priority is derived from native coordinates and transcript intent.
    if(smartOn()&&smartPlan)attentionRole=smartPlan.primary;
  };
  roleWeight=role=>originalRoleWeight(role)*(snapshot?.compositionEnabled?Math.sqrt(compositionGains[role]??1):1);
  function updateComposition(dt,moving){
    if(!snapshot?.compositionEnabled){compositionGains={};smartPlan=null;planSnapshot=null;return;}
    if(smartOn()){
      if(planSnapshot!==snapshot || !smartPlan){smartPlan=attentionPlan(snapshot);planSnapshot=snapshot;}
      for(const [role,target] of Object.entries(smartPlan.gains))compositionGains[role]=compositionApproach(compositionGains[role]??target,target,dt,moving);
      return;
    }
    smartPlan=null;planSnapshot=null;
    for(const role of ['hero','composer','graph','chat','context','sidebar','ambient']){
      const target=routeHierarchy(role,false,false,snapshot.typing);
      compositionGains[role]=compositionApproach(compositionGains[role]??1,target,dt,moving);
    }
    for(let i=0;i<6;i++){
      const target=routeHierarchy('graph',true,(snapshot.activeAgents||[]).includes(i),snapshot.typing);
      compositionGains['edge'+i]=compositionApproach(compositionGains['edge'+i]??1,target,dt,moving);
    }
  }
  function semanticOn(){return snapshot?.semanticEnabled===true && !!snapshot.semantic && cfg.choreography && cfg.stateReactive;}
  function setColor(a,b,k){return a.map((v,i)=>v+(b[i]-v)*k);}
  function rgb(c){return [1,3,5].map(i=>parseInt(c.slice(i,i+2),16));}
  function asHex(a){return '#'+a.map(v=>Math.round(clamp(v,0,255)).toString(16).padStart(2,'0')).join('');}
  function resetSemantic(){clock=createClock();colorFloat=rgb(liveTint);phaseWeights=Array(7).fill(0);phaseWeights[selected]=1;agentGains=Array(6).fill(1);semanticLive={width:1,bend:1,palette:0};paletteLive=null;}
  function updateOptics(dt,moving){
    if(luxOn())luxLive=LuxOptics.approach(luxLive,LuxOptics.target({intensity:cfg.intensity,energy:liveChoreo.energy,agents:(snapshot.activeAgents||[]).length,mode:harmonyOn()&&smartPlan?smartPlan.mode:snapshot.typing?"compose":snapshot.reading?"read":smartPlan?.mode,profile:cfg.profile,bloom:cfg.bloom}),dt,moving);else luxLive=null;
  }
  updateChoreo=(dt,moving)=>{
    updateComposition(dt,moving);
    if(harmonyOn())harmonyBudget=Harmonia.approach(harmonyBudget,Harmonia.limits(smartPlan?.mode||"balance",smartPlan?.primary||"hero"),dt,moving);else harmonyBudget=null;
    if(!harmonyOn())updateOptics(dt,moving);
    if(morphActive.length){
      const result=Morphogenesis.advance(morphActive,dt,moving&&morphOn());
      for(const r of morphActive)measureRoute19(r);
      morphActive=result.remaining;morphRevision++;
      if(result.retired.length)routes=routes.filter(r=>!result.retired.includes(r));
    }
    const on=semanticOn();
    if(!on){if(semanticWasOn){resetSemantic();semanticWasOn=false;}originalChoreo(dt,moving);if(harmonyOn())updateOptics(dt,moving);return;}
    if(!semanticWasOn){resetSemantic();semanticWasOn=true;}
    const k=moving?1-Math.exp(-Math.max(0,dt)*4):1;
    const name=String(snapshot.semantic.activity||'neutral'), sig=signature(name);
    const base=stateBehaviors[selected], target=choreographyTable[selected];
    for(const key of Object.keys(base)){const v=base[key]*(key==='pulse'?Math.sqrt(sig.beat):1);liveBehavior[key]+=(v-liveBehavior[key])*k;}
    for(const key of Object.keys(target))if(typeof target[key]==='number'){
      const mode=snapshot.semantic.mode;
      const modeGain=mode==='goal'?(key==='graph'?1.08:key==='context'?1.04:1):mode==='chat'?(key==='chat'?1.06:key==='graph'?.94:1):1;
      const v=target[key]*(key==='dir'?1:(sig[key]??1))*modeGain;
      liveChoreo[key]+=(v-liveChoreo[key])*k;
    }
    liveChoreo.name=target.name+' · '+name;
    // Express task changes by borrowing a neighbouring stop of this material,
    // never a competing hard-coded task palette over the selected theme.
    const targetTint=hexMix(stateTint(selected),optics?stateTint(selected+1):sig.tint,Math.min(.86,sig.palette*1.35));
    colorFloat=setColor(colorFloat,rgb(targetTint),k);liveTint=asHex(colorFloat);
    for(const key of ['width','bend','palette'])semanticLive[key]+=(sig[key]-semanticLive[key])*k;
    const desired=optics?.stops||taskPalettes[name]||taskPalettes.dialogue;
    if(!paletteLive)paletteLive=desired.map(rgb);
    paletteLive=paletteLive.map((a,i)=>setColor(a,rgb(desired[i]),k));
    for(let i=0;i<7;i++)phaseWeights[i]+=(Number(i===selected)-phaseWeights[i])*k;
    for(let i=0;i<6;i++)agentGains[i]+=((snapshot.activeAgents||[]).includes(i)?1.8-agentGains[i]:1-agentGains[i])*k;
    if(harmonyOn())updateOptics(dt,moving);
  };
  getStateColor=(i=selected)=>semanticOn()&&i===selected?liveTint:stateTint(i);
  sculptWidth=r=>originalWidth(r)*(semanticOn()&&r.kind!=='agent'?semanticLive.width:1)*(r.kind!=='agent'?Math.pow(compositionGain(r),.22):1);
  sculptBend=r=>originalBend(r)*(semanticOn()&&r.kind!=='agent'?semanticLive.bend:1);
  routeGain=r=>originalGain(r)*(semanticOn()&&r.edge?(agentGains[r.edge.to]??1):1)*Math.sqrt(compositionGain(r));
  buildFramePalette=t=>{
    const result=originalPalette(t);if(!semanticOn()||!paletteLive)return result;
    const strength=semanticLive.palette*(cfg.palette==='custom'?.45:1);
    return result.map((a,j)=>a.map((c,i)=>hexMix(c,asHex(paletteLive[optics?i:(i+j*2)%5]),strength)));
  };
  const originalDraw = draw;
  const originalFrame = frame;
  const performanceState = JubileeBudget.create();
  let hostLastFrame=null, hostMode=JubileeBudget.select(performanceState,"balanced",false);
  let requestedQuality="balanced";
  // Snapshot updates mark the scene dirty, but must not defeat the frame cap.
  // Never run the expensive browser renderer at display-refresh speed.
  frame = now => {
    raf=0;
    if(!visible||performanceState.halted||!snapshot||snapshot.active===false||document.hidden)return;
    const moving=motionAllowed(), needsFrame=geoPending||dirty||moving;
    if(!needsFrame)return;
    hostMode=JubileeBudget.select(performanceState,requestedQuality,!!gpuFailure);
    if(!JubileeBudget.due(now,hostLastFrame,hostMode,needsFrame,moving)){
      raf=requestAnimationFrame(frame);return;
    }
    const previous=hostLastFrame, before=performance.now();
    hostLastFrame=now;
    if(previous===null)last=now; // Resume without a phase jump.
    dirty=true; // The outer scheduler owns the frame gate.
    // Apply the effective quality before allocating textures and drawing.
    if(cfg.quality!==performanceState.level){cfg.quality=performanceState.level;geoPending=true;}
    originalFrame(now);
    const spent=performance.now()-before;
    if(moving&&previous!==null&&!document.hidden)
      JubileeBudget.observe(performanceState,spent,now-previous,true,!!gpuFailure);
    if(failure||performanceState.halted){
      if(!failure)failure="sustained-render-overload";
      performanceState.halted=true;visible=false;
      if(raf)cancelAnimationFrame(raf);raf=0;
    }
  };
  // Host lifecycle: the embedding page has no demo initialization.
  visible=!document.hidden; cfg.motion=false;
  // Install wake sources only after the gated scheduler is in place: the page
  // must never start the demo's default HDR path before receiving a snapshot.
  const observer=new ResizeObserver(scheduleGeometry);
  observer.observe(shell);
  reduced.addEventListener('change',wake);
  document.addEventListener('visibilitychange',()=>{
    visible=!document.hidden;
    if(!visible){
      if(raf)cancelAnimationFrame(raf);
      raf=0;hostLastFrame=null;
    }else if(snapshot&&snapshot.active!==false)wake();
  });
  function validRect(v) {
    if (!v || ![v.x,v.y,v.w,v.h].every(Number.isFinite) || v.w<=0 || v.h<=0) return null;
    return {x:v.x,y:v.y,w:v.w,h:v.h,r:v.x+v.w,b:v.y+v.h,cx:v.x+v.w/2,cy:v.y+v.h/2};
  }
  rect = id => validRect(snapshot?.rects?.[id]);
  function applyHostMasks(){
    maskPending=false; maskBuilds++;
    masks=(snapshot.masks||[]).map(v=>{const r=validRect(v);return r?{...r,pad:Number.isFinite(v.pad)?v.pad:0}:null;}).filter(Boolean);
    rebuildReadMask();
  }
  geometry = () => {
    const previous=routes;
    originalGeometry();geometryBuilds++;
    // A restrained pair of persistent architectural filaments lives in the
    // real workspace gutters, even on pages with no composer or graph.
    const w=validRect(snapshot?.rects?.workspace);
    if(morphOn()&&w&&w.w>=100&&w.h>=100){
      const x=w.x-5,y=w.y,b=w.b,amp=Math.min(9,w.w*.014);
      route([[x,y-8],[x-amp,y+w.h*.18],[x+2,y+w.h*.38],[x-amp*.7,y+w.h*.67],[x,b-6]],9,.36,201,'ambient');
      route([[w.r+5,y-8],[w.r+amp,y+w.h*.25],[w.r+3,y+w.h*.50],[w.r+amp*.75,y+w.h*.76],[w.r+5,b+6]],8,.29,202,'ambient');
    }
    for(const r of routes){r.compositionBaseOpacity=r.opacity;if(morphOn()){const m=r.base[128];r.role=r.edge?'graph':roleAt(m[0],m[1]);}}
    if (!snapshot) return;
    // Native core and live agent graph remain owned by Harness, not the demo.
    orbs=[]; // The original graph routes remain; only the native-owned core is omitted.
    applyHostMasks();
    morphActive=Morphogenesis.retarget(previous,routes,morphOn()&&spatialInitialized&&motionAllowed());
    for(const r of morphActive)measureRoute19(r);
    spatialInitialized=true;
  };
  // Use real typing/view inputs, while leaving original adaptive equations intact.
  const origMotion = motionAllowed;
  motionAllowed = () => !!snapshot && snapshot.active!==false && origMotion();
  // Inject the native focus rectangle without constructing surrogate controls.
  const origFocus = updateFocusWells;
  updateFocusWells = () => {
    origFocus();
    const r=validRect(hostFocus);
    if(r && cfg.interactive && cfg.magnetic && motionAllowed()) {
      focusWells.push({x:r.cx,y:r.cy,r:clamp(Math.max(r.w,r.h)*.72+36,66,145),strength:1,color:getStateColor()});
    }
  };
  draw = () => { if (!snapshot) return; try {
    if(maskPending)applyHostMasks();
    if(semanticOn()){
      advanceClock(clock,simTime,behavior().pulse,choreography().flow,choreography().dir);
      // Allocate the full set of original phase-specific routes once. Fade
      // their emitted energy rather than tearing down and recreating geometry.

      for(const p of panelFields)if(p.role==='hero')p.color=liveTint;
    }
    for(const r of routes){
      const phaseGain=semanticOn()&&phaseRoutes[r.seed]!==undefined?phaseWeights[phaseRoutes[r.seed]]:1;
      r.opacity=(r.compositionBaseOpacity??r.opacity)*phaseGain*Math.sqrt(compositionGain(r))*(r.morphGain??1);
    }
    if(harmonyOn()){
      const ch=choreography();
      const result=Harmonia.allocate(routes.map(r=>({role:r.role,edge:!!r.edge,demand:r.opacity*routeGain(r)*ch.energy*(ch[r.role]||1)*(r.edge?.56:1)})),harmonyBudget||Harmonia.limits("balance","hero"));
      routes.forEach((r,i)=>{r.harmonyGain=result.factors[i];r.opacity*=r.harmonyGain;});
      harmonyReport={raw:result.raw,allocated:result.allocated,cap:result.globalCap,groups:result.groups,zeroRoutes:result.suppressed};
    }else{harmonyReport=null;for(const r of routes)r.harmonyGain=1;}
    originalDraw(); luxCanvas=!!(luxLive&&!gpuActive&&cfg.intensity>0&&LuxOptics.scatter(canvas,readMaskCanvas,cfg.bloom>0?luxLive:{...luxLive,near:0,far:0},dpr,effectBudget.optics)); rendered++; failure='';} catch(e) {failure=String(e);cfg.motion=false; console.error(e); } };
  function report(){return {optics,ok:rendered>0&&!failure,frames:rendered,error:failure,renderer:rendererLabel(),gpuFailure,performance:{requested:requestedQuality,effective:performanceState.level,halted:performanceState.halted,frameMs:frameMetrics.ms},phase:simTime,geometryBuilds,maskBuilds,harmonia:harmonyReport,morph:{enabled:morphOn(),active:morphActive.length,revision:morphRevision,retiring:routes.filter(r=>r.retired).length},lux:luxOn()?{...luxLive,canvasScattering:luxCanvas,mode:gpuActive?'GPU':'SDR'}:null,routes:routes.length,lod:effectiveScale,composition:snapshot?.compositionEnabled?{...compositionGains}:null,attention:smartPlan?{mode:smartPlan.mode,primary:smartPlan.primary,activeCount:smartPlan.activeCount}:null,semantic:semanticOn()?{activity:snapshot.semantic.activity,tint:liveTint,choreo:{...liveChoreo},width:semanticLive.width,transport:clock.transport,pulse:clock.pulse,phaseWeights:[...phaseWeights],agentGains:[...agentGains]}:null};}
  window.GFPhotonicHost = {
    update(input) {
      if(performanceState.halted)return report();
      if(!input || input.version!==1 || !input.rects || !Array.isArray(input.masks)) return {ok:false,error:'invalid geometry snapshot'};
      const nextOptics=cleanOptics(input.optics);
      if(input.optics!=null&&!nextOptics)return {ok:false,error:'invalid material optics'};
      // Desktop materials always use protected SDR targets, bounded backing
      // stores and masks, even for an older/incomplete settings snapshot.
      if(nextOptics&&input.harmonia!==true)input={...input,harmonia:true};
      const changed=nextOptics?.theme!==optics?.theme
        || !!nextOptics && nextOptics.stops.some((stop,i)=>stop!==optics.stops[i]);
      const nextState=Number.isInteger(input.state)?clamp(input.state,0,6):0;
      const nextSettings=validateVisual({...input.settings,renderer:input.renderer==='canvas'?'canvas':'auto'});
      nextSettings.motion=input.motion===true;
      requestedQuality=nextSettings.quality;
      hostMode=JubileeBudget.select(performanceState,requestedQuality,!!gpuFailure);
      nextSettings.quality=performanceState.level;
      const sk=JSON.stringify(nextSettings),semanticEnabled=input.semanticEnabled===true&&!!input.semantic&&nextSettings.choreography!==false&&nextSettings.stateReactive!==false, gk=JSON.stringify([input.rects,input.spatialMorph===true?null:input.masks,semanticEnabled?null:input.colors,semanticEnabled?null:nextState,semanticEnabled,input.spatialMorph===true,input.harmonia===true,input.harmonia===true?Harmonia.geometrySettings(nextSettings):sk]);
      snapshot=input; hostFocus=input.focus||null;
      hostEdges=Array.from({length:6},(_,i)=>i).filter(i=>validRect(input.rects['node'+i])).map(i=>({from:-1,to:i}));
      // Actual task state, never a demo pulse or a fake connection.
      if(nextState!==selected || first){selected=nextState;if(first){liveBehavior={...stateBehaviors[selected]};liveChoreo={...choreographyTable[selected]};liveTint=originalTint(selected);}}
      view=({forge:'chat',overview:'home',research:'research',explore:'research',intellectus:'files',deepResearch:'research',orchestrate:'orchestrate',agents:'agents',files:'files',settings:'files'})[input.view]||'chat';
      if(sk!==settingsKey||changed){
        cfg={...defaults,...nextSettings};settingsKey=sk;
        if(nextOptics){
          cfg.theme=nextOptics.theme==='pearl'?'photon':'symbiotic';
          cfg.palette='custom'; // both Canvas and WebGL read materialBands
        }
        if(changed){
          // Re-entering a legacy capture restores the original panel colours.
          if(!nextOptics)geoPending=true;
          recolor(nextOptics);
        }
        if(!cfg.frameBudget)resetEffectBudget();
      }
      if(input.pointer && Number.isFinite(input.pointer.x)&&Number.isFinite(input.pointer.y)){
        pointerField.x=input.pointer.x;pointerField.y=input.pointer.y;pointerField.active=input.pointer.active===true;
      } else pointerField.active=false;
      const mk=JSON.stringify(input.masks);
      if(gk!==geometryKey){geometryKey=gk;geoPending=true;}
      else if(morphOn()&&mk!==maskKey)maskPending=true;
      maskKey=mk;
      if(first){first=false;last=0;}
      if(input.active===false || !cfg.motion){interactions=[];pointerField.press=0;}
      if(cfg.motion && input.active!==false) for(const click of (input.clicks||[])){if(Number.isFinite(click.id)&&click.id>lastClick && Number.isFinite(click.x)&&Number.isFinite(click.y)){lastClick=click.id;if(!Number.isFinite(click.timestamp)||Date.now()-click.timestamp>1200)continue;pushInteractionRect({cx:click.x,cy:click.y,w:1,h:1},'click',1.05,getStateColor());}}
      if(input.active===false){
        hostLastFrame=null;dirty=true;
        if(raf)cancelAnimationFrame(raf);raf=0;
        return report();
      }
      wake(); return report();
    },
    report,
    typing:()=>snapshot?.typing===true,
    attentionArea(){
      const id=snapshot?.typing?'composer':smartOn()&&smartPlan?roleRectsKeys[smartPlan.primary]:null;
      return id?{id}:null;
    },
    atmosphere:()=>atmosphere,
    // Conservative SDR allocation for the embedded desktop compositor.
    // The standalone immutable reference retains its original HDR behavior.
    safeLdr:()=>!!snapshot?.harmonia,
    pixelBudget:()=>snapshot?.harmonia?hostMode.pixels:2800000,
    canvasBudget:q=>snapshot?.harmonia?{fibers:Math.min(q.fibers,18),steps:Math.min(q.steps,64),particles:Math.min(q.particles,15)}:q,
    semanticOn,
    luxSettings:()=>luxOn()?luxLive:null,
    morphRevision:()=>morphRevision,
    skipRoute:r=>harmonyOn()&&r.opacity<=0,
    unifiedMask:()=>harmonyOn(),
    panelGain,
    smartRouteGain(r){return (r.harmonyGain??1)*(r.morphGain??1)*(smartOn()?compositionGain(r)*(semanticOn()&&phaseRoutes[r.seed]!==undefined?phaseWeights[phaseRoutes[r.seed]]:1):1);},
    routeVisibility(r){return (r.harmonyGain??1)*(r.morphGain??1)*(semanticOn()&&phaseRoutes[r.seed]!==undefined?phaseWeights[phaseRoutes[r.seed]]:1);},
    pulseTime(t){return semanticOn()&&clock.initialized?clock.pulse:t*behavior().pulse;},
    transportTime(t){return semanticOn()&&clock.initialized?clock.transport:t*behavior().pulse*choreography().flow*choreography().dir;},
    // Test harness only: advance the actual clock and smoothing functions, then
    // render one frame, without relying on wall-clock/RAF scheduling.
    step(seconds){
      if(!snapshot)throw Error('host not initialized');
      cancelAnimationFrame(raf);raf=0;visible=false;
      if(geoPending)geometry();
      let left=clamp(Number(seconds)||0,0,5);
      while(left>1e-8){const dt=Math.min(.025,left);left-=dt;const moving=motionAllowed();updateAdaptive(dt,moving);updateChoreo(dt,moving);updateAttention(dt,moving);if(moving){simTime+=dt*(cfg.speed/100)*adaptiveSpeed*(.58+behavior().pulse*.42);if(semanticOn())advanceClock(clock,simTime,behavior().pulse,choreography().flow,choreography().dir);}}
      draw();if(gpuActive)gpu.g.finish();return report();
    },
    // Deterministic capture only, no alternate rendering implementation.
    capture(t) {
      if(!snapshot) throw Error('host not initialized');
      cancelAnimationFrame(raf);raf=0;geometry();
      effectiveScale=1;for(const k of budgetOrder)effectBudget[k]=1;
      adaptiveGain=adaptiveWidth=adaptiveSpeed=1;attentionWeights={};
      updateAdaptive(0,false);updateChoreo(0,false);updateAttention(0,false);
      simTime=t;if(semanticOn())clock=createClock();draw(); if(gpuActive)gpu.g.finish();return report();
    }
  };
})();
