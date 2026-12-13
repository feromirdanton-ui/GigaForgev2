const assert=require('node:assert/strict');
const A=require('../gigaforge/desktop/qml/photonic/anatomy.js');
const activities=['neutral','dialogue','research','code','creation','document','orchestration','verification'];
const states=['awake','dormant','thinking','exploring','executing','verifying','completed','attention'];
let samples=0,geometries=0;for(const act of activities)for(const state of states)for(const t of [0,.5,1.85,120,4096])for(const [loops,steps] of [[15,64],[9,40]]){
  const p=A.anatomyProfile(act,state),g=A.geometry(t,p,loops,steps);let n=0;geometries++;
  for(const band of g)for(const list of band)for(const s of list){n++;samples++;assert.equal(s.length,4);for(const v of s)assert.ok(Number.isFinite(v)&&Math.abs(v)<1.12);}
  assert.equal(n,loops*steps);
  for(let k=0;k<loops;k++){const a=A.point(0,k,t,p),b=A.point(Math.PI*2,k,t,p);assert.ok(a.every((v,i)=>Math.abs(v-b[i])<1e-10));}
}
assert.notDeepEqual(A.geometry(1.85,A.anatomyProfile('research','executing'),13,48),A.geometry(1.85,A.anatomyProfile('code','executing'),13,48));
assert.ok(Math.abs(A.clockDelta(120,120.033)-.033)<1e-12);assert.equal(A.clockDelta(120,0),0);assert.equal(A.clockDelta(1,100),.30);
const roles={planner:'plan',coder:'build',reviewer:'review',tot:'plan',constitutional:'review',react:'discover',reflection:'review',self_consistency:'build',self_debug:'review',localizer:'discover',retrieval:'discover',summarizer:'memory',memory:'memory',subagents:'delegate'};
for(const [name,kind] of Object.entries(roles))for(const status of ['В каталоге','Работает','Завершил','Ошибка'])assert.equal(A.agentIdentity({name,group:name==='subagents'?'delegation':'core',status}).kind,kind);
assert.equal(A.agentIdentity({name:'coder',group:'subagent',stage:'runtime'}).kind,'general');
assert.equal(A.statusKind('Работает'),'active');assert.equal(A.statusKind('Завершил'),'done');assert.equal(A.statusKind('Ошибка'),'error');assert.equal(A.statusKind('В каталоге'),'idle');assert.equal(A.statusKind('Нет результата'),'no-result');assert.equal(A.statusKind('Состояние неизвестно'),'unknown');
const vm=require('node:vm'),fs=require('node:fs');const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../gigaforge/desktop/qml/JubileeReference.js'),'utf8').replace(/^\.pragma library\s*/,''),ctx);
assert.equal(ctx.sanitizeVisual({sculptedAnatomy:'true'}).sculptedAnatomy,false);
const preset=ctx.builtPresets.find(x=>x.name.startsWith('Anima'));const p=ctx.applyProfile({motion:false,left:283,right:325},preset.values);assert.equal(p.sculptedAnatomy,true);assert.equal(p.smartComposition,true);assert.equal(p.motion,false);assert.equal(p.left,283);assert.equal(p.right,325);assert.equal(ctx.applyProfile(p,ctx.builtPresets[0].values).sculptedAnatomy,false);
console.log(`PASS ${samples} projected segments, ${geometries} closed geometry samples, phase delta and 14 catalog roles, independent status and profile tests`);

for(const [state,shape] of Object.entries({running:'active',completed:'done',error:'error',queued:'queued',configured:'idle',unknown:'no-result',demo:'unknown'}))assert.equal(A.evidenceStatusKind(state),shape);
assert.equal(A.evidenceStatusKind('future-state'),'unknown');
