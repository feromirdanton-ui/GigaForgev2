const assert=require('node:assert/strict');
const {attentionPlan,focusRole,spatialRoles,compositionApproach}=require('../gigaforge/desktop/qml/photonic/composition.js');
const box=(x,y,w=100,h=100)=>({x,y,w,h});
const rects={hero:box(110,0,220),sidebar:box(0,0,100,400),chat:box(110,110),orchestration:box(220,110),context:box(330,0,100,400),composer:box(110,220,210)};
for(let i=0;i<6;i++)rects['node'+i]=box(230+i*5,130+i*5,10,10);
const base={rects,view:'forge',state:2,activeAgents:[0]};
assert.equal(attentionPlan(base).mode,'observe');
assert.equal(attentionPlan({...base,typing:true,reading:true}).primary,'composer');
assert.equal(attentionPlan({...base,reading:true}).mode,'read');
assert.equal(attentionPlan({...base,state:4}).mode,'verify');
assert.equal(attentionPlan({...base,focus:box(335,20,20,20)}).primary,'context');
assert.equal(attentionPlan({...base,view:'files'}).mode,'quiet');
assert.equal(attentionPlan({...base,view:'intellectus'}).mode,'quiet');
assert.equal(attentionPlan({...base,view:'explore',state:0,activeAgents:[]}).mode,'inspect');
assert.equal(focusRole(rects,box(0,0,440,440)),'');
let n=0;
for(const typing of [false,true])for(const reading of [false,true])for(const state of [0,1,2,3,4,5,6])for(const view of ['forge','overview','agents','settings','files','research','orchestrate','intellectus','explore'])for(let count=0;count<=6;count++)for(const hidden of [false,true]){
  const r={...rects};if(hidden)delete r.orchestration;
  const p=attentionPlan({rects:r,view,state,typing,reading,activeAgents:Array.from({length:count},(_,i)=>i)});
  assert.ok(spatialRoles.reduce((v,k)=>v+p.gains[k],0)<=p.roleBudget+1e-10);
  for(const [k,v] of Object.entries(p.gains))assert.ok(Number.isFinite(v)&&v>=0&&v<=1.12);
  assert.ok(Math.sqrt(Array.from({length:p.activeCount},(_,i)=>p.gains['edge'+i]**2).reduce((a,b)=>a+b,0))<=p.edgeBudget+1e-10);
  if(hidden){assert.equal(p.gains.graph,0);assert.equal(p.activeCount,0);}
  if(typing)assert.equal(p.mode,'compose');else if(reading)assert.equal(p.mode,'read');n++;
}
const a=attentionPlan(base),b=attentionPlan({...base,typing:true});
assert.ok(b.gains.hero<a.gains.hero&&b.gains.composer>a.gains.composer);
for(const key of Object.keys(a.gains)){let v=a.gains[key];for(let i=0;i<40;i++)v=compositionApproach(v,b.gains[key],.025,true);assert.ok(Math.abs(v-compositionApproach(a.gains[key],b.gains[key],1,true))<1e-12);}
const vm=require('node:vm'),fs=require('node:fs');const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../gigaforge/desktop/qml/JubileeReference.js'),'utf8').replace(/^\.pragma library\s*/,''),ctx);
assert.equal(ctx.sanitizeVisual({smartComposition:'true'}).smartComposition,false);
const p=ctx.applyProfile({motion:false,left:283,right:325},ctx.builtPresets[0].values);assert.equal(p.smartComposition,true);assert.equal(p.motion,false);assert.equal(p.left,283);assert.equal(p.right,325);assert.equal(ctx.applyProfile(p,ctx.builtPresets[1].values).smartComposition,false);
console.log(`PASS ${n} combinations of user focus, task phase, page, agent count and visibility; transition and profile tests`);
