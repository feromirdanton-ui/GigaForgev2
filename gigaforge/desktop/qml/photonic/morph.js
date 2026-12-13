/* Morphogenesis: a bounded, deterministic interpolation of reference route samples.
 * No new tasks, events, or agent connections are inferred. */
const Morphogenesis = (() => {
  const mix=(a,b,k)=>a+(b-a)*k;
  const clamp=x=>Math.max(0,Math.min(1,x));
  const ease=x=>{x=clamp(x);return x*x*x*(10+x*(-15+6*x));};
  const key=r=>r.edge?`edge:${r.edge.from}:${r.edge.to}`:`${r.kind}:${r.seed}`;
  const capture=r=>({base:r.base.map(p=>p.slice()),points:r.points.map(p=>p.slice()),width:r.width,gain:r.morphGain??1});
  function difference(a,b){let d=0;for(let i=0;i<a.base.length;i++)d=Math.max(d,Math.hypot(a.base[i][0]-b.base[i][0],a.base[i][1]-b.base[i][1]));return d;}
  function transition(from,to,fade=false){const distance=difference(from,to);return {from,to,elapsed:0,duration:Math.min(.72,Math.max(.24,.26+distance/900)),fade};}
  function apply(r,tr,k){
    const {from,to}=tr;
    if(k===1){r.base=to.base;r.width=to.width;r.morphGain=to.gain;}
    else if(k===0){r.base=from.base;r.width=from.width;r.morphGain=from.gain;}
    else {
      r.base=to.base.map((p,i)=>{const a=from.base[i];return [mix(a[0],p[0],k),mix(a[1],p[1],k),0,0];});
      // Derive a unit normal from the morphed tangent; never lerp opposite normals to zero.
      for(let i=0;i<r.base.length;i++){const a=r.base[Math.max(0,i-1)],b=r.base[Math.min(r.base.length-1,i+1)],dx=b[0]-a[0],dy=b[1]-a[1],l=Math.hypot(dx,dy);r.base[i][2]=l>1e-8?-dy/l:to.base[i][2];r.base[i][3]=l>1e-8?dx/l:to.base[i][3];}
      r.width=mix(from.width,to.width,k);r.morphGain=mix(from.gain,to.gain,k);
    }
    r.points=k===0?from.points:k===1?to.points:[0,-1].map(i=>{const a=from.points.at(i),b=to.points.at(i);return [mix(a[0],b[0],k),mix(a[1],b[1],k)];});r.policies=null;
  }
  function retarget(previous,next,animate){
    const old=new Map(previous.map(r=>[key(r),r]));
    const active=[];
    for(const r of next){
      const p=old.get(key(r));old.delete(key(r));r.morphGain=1;
      // Agent ports follow live nodes immediately; never retain an obsolete edge.
      if(!animate||r.edge)continue;
      const to=capture(r);const from=p?capture(p):{...to,gain:0};
      const existing=p?.morphTransition;
      if(existing&&!existing.fade&&difference(existing.to,to)<1e-7&&Math.abs(existing.to.width-to.width)<1e-7){
        r.morphTransition=existing;apply(r,existing,ease(existing.elapsed/existing.duration));active.push(r);continue;
      }
      if(difference(from,to)<1e-7&&Math.abs(from.width-to.width)<1e-7&&from.gain===1)continue;
      const tr=transition(from,to);r.morphTransition=tr;apply(r,tr,0);active.push(r);
    }
    if(animate)for(const p of old.values()){
      if(p.edge||(p.morphGain??1)<.001)continue;
      // Ambient-only afterglow, one entry per stable seed, bounded by the reference route set.
      const from=capture(p),to={...from,gain:0};const r={...p,retired:true};
      const tr=p.morphTransition?.fade?p.morphTransition:transition(from,to,true);r.morphTransition=tr;apply(r,tr,ease(tr.elapsed/tr.duration));next.push(r);active.push(r);
    }
    return active;
  }
  function advance(active,dt,moving){const finished=[];for(const r of active){const tr=r.morphTransition;tr.elapsed=moving?Math.min(tr.duration,tr.elapsed+Math.max(0,dt)):tr.duration;const k=tr.elapsed/tr.duration;apply(r,tr,ease(k));if(k>=1){delete r.morphTransition;finished.push(r);}}return {remaining:active.filter(r=>!finished.includes(r)),retired:finished.filter(r=>r.retired)};}
  return {key,ease,retarget,advance};
})();
