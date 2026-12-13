const assert=require('node:assert/strict');
const T=require('../gigaforge/desktop/qml/photonic/tempo.js');
const cmd=(text='build',ts='t1')=>({kind:'command',text,ts,data:{role:'user'}});
const step=(event,extra={})=>({kind:'step',data:{event,...extra}});
const report=(status='passed',accepted=true,checks=[],extra={})=>({kind:'say',ts:'report',data:{completion_report:true,task_mode:'goal',status:'completed',verification_status:status,accepted,files:[{path:'app.qml'}],checks,...extra}});
const check=(status,required=true)=>({status,required});
const old=[cmd('old','t0'),step('goal.verify_start'),report()];
const next=old.concat(cmd());
assert.equal(T.scope(next).report,-1);
assert.equal(T.trace(next,true).items.find(x=>x.key==='verification').state,'pending');
assert.equal(T.trace(next,true).items.find(x=>x.key==='thinking').state,'active');
assert.equal(T.scope([report()]).report,0); // restored report-only history
let rows=next.concat(step('goal.verify_start'),step('subagent.finish',{name:'researcher'}));
assert.equal(T.trace(rows,true).latest,'verification');
assert.equal(T.trace(rows,true).items.find(x=>x.key==='verification').state,'active');
rows=rows.concat(report('failed',false,[check('failed')]));
assert.equal(T.trace(rows,false).attention,true);
assert.equal(T.trace(rows,false).items.find(x=>x.key==='finish').state,'observed');
assert.equal(T.trace(rows.concat(report()),false).attention,false);
assert.equal(T.trace(rows,false).items.some(x=>x.state==='done'),false);
assert.equal(T.phaseFor({kind:'tool',data:{name:'run_command',command:'pytest -q'}}),'verification');
assert.equal(T.phaseFor({kind:'tool',data:{name:'write_file',command:'research notes'}}),'execution');
assert.equal(T.phaseFor(step('goal.verify_start')),'verification');
assert.equal(T.phaseFor(step('subagent.finish',{name:'reviewer'})),'');
assert.equal(T.trace([cmd(),{kind:'error'},report()],false).attention,false);
const a=T.evidence(report('accepted',true,[check('passed'),check('unavailable'),check('failed',false),check('skipped',false)]).data);
assert.equal(a.verification,'unconfirmed');assert.equal(a.publication,'accepted');assert.equal(a.requiredUnconfirmed,1);assert.equal(a.requiredFailed,0);
assert.deepEqual(a.counts,{passed:1,failed:1,skipped:1,unavailable:1});
assert.equal(T.evidence(report('passed',false).data).publication,'unpublished');
assert.equal(T.evidence({files:[{}]}).publication,'unknown');
assert.equal(T.evidence({}).publication,'no-files');
assert.equal(T.evidence({checks:[null,{},check('weird')]}).counts.unavailable,3);
let n=0;
for(let p=0;p<=4;p++)for(let f=0;f<=4;f++)for(let s=0;s<=4;s++)for(let u=0;u<=4;u++)for(const w of [0,1,7,24,80,240,600,1080]){
  const counts={passed:p,failed:f,skipped:s,unavailable:u},r=T.segments(counts,w,3);
  assert.equal(r.reduce((a,b)=>a+b.count,0),w?p+f+s+u:0);
  for(let i=0;i<r.length;i++){assert.ok(r[i].width>0);assert.ok(r[i].x>=0);assert.ok(r[i].x+r[i].width<=w+1e-8);if(i)assert.ok(r[i].x>=r[i-1].x+r[i-1].width-1e-8);}
  if(r.length)assert.ok(Math.abs(r.at(-1).x+r.at(-1).width-w)<1e-8);n++;
}
const vm=require('node:vm'),fs=require('node:fs');const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(require('node:path').join(__dirname,'../gigaforge/desktop/qml/JubileeReference.js'),'utf8').replace(/^\.pragma library\s*/,''),ctx);
const preset=ctx.builtPresets.find(p=>p.name==='Tempo · Living Sequence');assert.ok(preset);assert.equal(ctx.applyProfile({motion:false},preset.values).motion,false);assert.equal(ctx.applyProfile({},preset.values).temporalDesign,true);assert.equal(ctx.sanitizeVisual({temporalDesign:'true'}).temporalDesign,false);assert.equal(ctx.applyProfile(preset.values,ctx.builtPresets.find(p=>p.name.startsWith('Anima')).values).temporalDesign,false);
console.log(`PASS ${n} evidence-rail layouts; task boundaries, phase attribution, evidence and preset tests`);
