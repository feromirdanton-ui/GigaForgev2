const fs=require('fs'),vm=require('vm'),assert=require('assert');
const base=__dirname+'/../gigaforge/desktop/qml/';
const c=vm.createContext({});vm.runInContext(fs.readFileSync(base+'photonic/morph.js','utf8')+';this.M=Morphogenesis;',c);const M=c.M;
function route(seed,x,y,edge=false){const base=Array.from({length:257},(_,i)=>[x+i,y+Math.sin(i/30)*10,0,1]);return {seed,kind:edge?'agent':'ambient',edge:edge?{from:-1,to:seed}:null,base,points:[[x,y],[x+256,y]],width:12,opacity:.8};}
let configurations=0, samples=0;
for(let dx of [-500,-100,-10,0,10,100,500])for(let dy of [-250,-20,0,20,250])for(let dt of [.01,.025,.1,.3,.8]){
  const a=route(1,0,0),b=route(1,dx,dy),expected=JSON.stringify(b.base),points=JSON.stringify(b.points),n=[b];let active=M.retarget([a],n,true);assert.equal(JSON.stringify(a.base),JSON.stringify(b.base));
  for(let i=0;i<100&&active.length;i++){const res=M.advance(active,dt,true);active=res.remaining;for(const p of b.base){assert(p.every(Number.isFinite));assert(Math.abs(Math.hypot(p[2],p[3])-1)<1e-8);samples++;}}
  assert.equal(active.length,0);assert.equal(JSON.stringify(b.base),expected);assert.equal(JSON.stringify(b.points),points);configurations++;
}
let a=route(1,0,0),b=route(1,100,0),arr=[b];let active=M.retarget([a],arr,true);M.advance(active,.1,true);const start=JSON.stringify(b.base);let d=route(1,100,0);active=M.retarget([b],[d],true);assert.equal(JSON.stringify(d.base),start);assert.equal(d.morphTransition.elapsed,.1);let e=route(1,300,0);active=M.retarget([d],[e],true);assert.equal(JSON.stringify(e.base),start);assert.equal(M.advance(active,.01,false).remaining.length,0);assert.equal(e.base[0][0],300);
const target=[route(2,0,0),route(3,0,0,true)];active=M.retarget([route(1,0,0),route(4,0,0,true)],target,true);assert(!target.some(r=>r.seed===4));assert(target.some(r=>r.seed===1&&r.retired));assert.equal(target.find(r=>r.seed===2).morphGain,0);assert.equal(target.find(r=>r.seed===3).morphGain,1);const done=M.advance(active,1,true);assert.deepEqual(Array.from(done.retired,r=>r.seed),[1]);
// Rapid updates remain bounded and retain rendered positions.
let prev=[route(1,0,0)];for(let i=0;i<500;i++){let next=[route(1,i*2,0),route(2,0,0,true)];const old=JSON.stringify(prev[0].base);active=M.retarget(prev,next,true);assert.equal(JSON.stringify(next[0].base),old);M.advance(active,.025,true);assert(next.length<=2);prev=next;}
vm.runInContext(fs.readFileSync(base+'JubileeReference.js','utf8').replace(/^\.pragma library\s*/,''),c);const p=c.builtPresets.find(p=>p.name.startsWith('Morphos'));assert(p);assert(c.applyProfile({motion:false},p.values).spatialMorph);assert(!c.applyProfile({spatialMorph:true},c.builtPresets.find(p=>p.name.startsWith('Materia')).values).spatialMorph);assert.equal(c.sanitizeVisual({spatialMorph:'true'}).spatialMorph,false);
console.log(JSON.stringify({configurations,samples,rapidRetargets:500,retiredAgentRemoved:true,reducedMotion:true,presetCompatibility:true}));
