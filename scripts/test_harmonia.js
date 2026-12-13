const H=require('../gigaforge/desktop/qml/photonic/harmonia.js'),assert=require('assert'),vm=require('vm'),fs=require('fs');
let cases=0,steps=0;
for(const mode of ['balance','compose','read','observe','verify','inspect','quiet'])for(const primary of ['hero','composer','graph','chat','context','sidebar','ambient'])for(const n of [0,1,2,3,6,12,25])for(const amplitude of [0,.15,.55,1,3]){
  const b=H.limits(mode,primary),items=Array.from({length:n},(_,i)=>({role:i%3===0?primary:'hero',edge:i%4===0,demand:amplitude*(i%3+1)/2})),a=H.allocate(items,b);
  assert(a.allocated<=b.globalCap+1e-10);assert(a.factors.every(v=>Number.isFinite(v)&&v>=0&&v<=1));
  for(const [role,cap] of Object.entries(b.groups)){const actual=Math.hypot(...items.map((v,i)=>(v.edge?'edges':v.role)===role?v.demand*a.factors[i]:0));assert(actual<=cap+1e-10);}
  assert(Math.abs(Math.hypot(...items.map((v,i)=>v.demand*a.factors[i]))-a.allocated)<1e-10);cases++;
}
const start=H.limits('observe','graph'),end=H.limits('read','chat');let a=start;
for(let i=0;i<200;i++){const old=a;a=H.approach(a,end,.025,true);assert(a.globalCap<=old.globalCap&&a.globalCap>=end.globalCap);assert(a.groups.edges<=old.groups.edges&&a.groups.edges>=end.groups.edges);steps++;}
assert(Math.abs(a.globalCap-end.globalCap)<1e-8);assert.deepEqual(H.approach(start,end,.025,false),end);
const x={intensity:94,speed:100,bloom:94,motion:true,quality:'balanced',routing:85,plasticity:90},y={...x,intensity:50,speed:25,bloom:20,motion:false};assert.deepEqual(H.geometrySettings(x),H.geometrySettings(y));assert.notDeepEqual(H.geometrySettings(x),H.geometrySettings({...x,routing:40}));assert.notDeepEqual(H.geometrySettings(x),H.geometrySettings({...x,quality:'eco'}));
const c=vm.createContext({});vm.runInContext(fs.readFileSync(__dirname+'/../gigaforge/desktop/qml/JubileeReference.js','utf8').replace(/^\.pragma library\s*/,''),c);const p=c.builtPresets.find(p=>p.name.startsWith('Harmonia'));assert(c.applyProfile({},p.values).harmonia);assert(!c.applyProfile({harmonia:true},c.builtPresets.find(p=>p.name.startsWith('Lux')).values).harmonia);assert.equal(c.sanitizeVisual({harmonia:'true'}).harmonia,false);
console.log(JSON.stringify({cases,steps,profileCompatibility:true,geometryKey:true}));
