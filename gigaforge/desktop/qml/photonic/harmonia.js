/* HARMONIA: coherent attention and nominal emission allocation.
 * These are dimensionless route amplitudes, NOT pixel luminance or GPU timing. */
const Harmonia=(()=>{
  const finite=(v,d=0)=>Number.isFinite(v)?v:d;
  const quiet=new Set(['read','compose','quiet']);
  const roles=['hero','composer','graph','chat','context','sidebar','ambient','edges'];
  function limits(mode,primary){
    const calm=quiet.has(mode), globalCap=calm?1.50:mode==='observe'?2.15:1.90;
    return {globalCap,groups:Object.fromEntries(roles.map(group=>[group,group==='edges'?(calm?.50:mode==='observe'?1.10:.82):group===primary?(calm?.96:1.24):(calm?.66:.90)]))};
  }
  function approach(old,next,dt,moving){
    if(!old||!moving)return next;
    const k=1-Math.exp(-Math.max(0,Math.min(.12,finite(dt)))*4.2),mix=(a,b)=>a+(b-a)*k;
    return {globalCap:mix(old.globalCap,next.globalCap),groups:Object.fromEntries(roles.map(r=>[r,mix(old.groups[r],next.groups[r])]))};
  }
  function allocate(items,budget){
    const {globalCap}=budget;
    const groups=new Map(), demands=items.map(x=>Math.max(0,finite(x.demand)));
    items.forEach((x,i)=>{const group=x.edge?'edges':x.role||'ambient';groups.set(group,(groups.get(group)||0)+demands[i]**2);});
    const groupScale=new Map();
    for(const [group,squared] of groups){
      const cap=budget.groups[group]??budget.groups.ambient;
      groupScale.set(group,Math.min(1,cap/Math.max(1e-12,Math.sqrt(squared))));
    }
    const local=items.map(x=>groupScale.get(x.edge?'edges':x.role||'ambient')??1);
    const raw=Math.hypot(...demands),afterLocal=Math.hypot(...demands.map((v,i)=>v*local[i]));
    const global=Math.min(1,globalCap/Math.max(1e-12,afterLocal));
    const factors=local.map(v=>v*global),allocated=afterLocal*global;
    return {factors,raw,allocated,globalCap,global,groups:Object.fromEntries(groupScale),suppressed:demands.filter(v=>v===0).length};
  }
  // Deliberately conservative: omit only controls known to affect paint/time,
  // not base splines, panel colours, mask radius or canvas size.
  const paintOnly=new Set(['intensity','speed','bloom','motion','frameBudget','scatter','fiberSilk','silkFolds','lightFocus','readingCalm','microstructure','circulation','depth','fluid','caustics','tessellation','flowDensity','flowWidth','curvature']);
  function geometrySettings(settings){return Object.fromEntries(Object.entries(settings).filter(([k])=>!paintOnly.has(k)).sort(([a],[b])=>a.localeCompare(b)));}
  return {allocate,limits,approach,geometrySettings};
})();
if(typeof module!=='undefined')module.exports=Harmonia;
