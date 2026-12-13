const fs=require('fs'),vm=require('vm'),assert=require('assert');
const base=__dirname+'/../gigaforge/desktop/qml/';
function load(path){let c={};vm.createContext(c);vm.runInContext(fs.readFileSync(base+path,'utf8').replace(/^\.pragma library\s*/,''),c);return c}
const M=load('photonic/materia.js'),R=load('JubileeReference.js');
const roles=Object.keys(M.materials),inks=['e8f4fa','b6cbd5','a1bdc9','91aab8'].map(h=>[0,2,4].map(i=>parseInt(h.slice(i,i+2),16)/255));
function l(c){return c.slice(0,3).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4).reduce((s,v,i)=>s+v*[.2126,.7152,.0722][i],0)}
function contrast(a,b){return (Math.max(l(a),l(b))+.05)/(Math.min(l(a),l(b))+.05)}
function composite(c,b){return c.slice(0,3).map((v,i)=>v*c[3]+b[i]*(1-c[3]))}
let min=Infinity,controlMin=Infinity,checks=0,controls=0;
for(const role of roles){for(let i=0;i<=100;i++){const m=M.surface(role,i/100);for(const stop of ['top','middle','bottom']){const c=m[stop];assert(c.every(v=>Number.isFinite(v)&&v>=0&&v<=1));for(const bg of [[0,0,0],[1,1,1]])for(const ink of inks){const x=contrast(ink,composite(c,bg));min=Math.min(x,min);assert(x>=4.5,[role,stop,x]);checks++}}}
for(let n=0;n<32;n++){const b=Array.from({length:5},(_,i)=>!!(n&(1<<i)));const c=M.control(role,...b);for(const stop of ['top','bottom']){for(const ink of inks.slice(0,2)){const x=contrast(ink,c[stop]);controlMin=Math.min(x,controlMin);assert(x>=4.5);controls++}}assert.equal(c.border,b[1]&&b[4]?2:1);if(b[1]&&b[4])assert(contrast(c.edge,c.top)>=3);}}
assert.deepEqual(M.surface('constructor',0),M.surface('neutral',0));assert.deepEqual(M.surface('chat',-99),M.surface('chat',0));assert.deepEqual(M.surface('chat',Infinity),M.surface('chat',0));
for(const page of ['overview','forge','files','agents','monitoring','explore','orchestrate','settings'])assert(roles.includes(M.pageRole(page)));
assert.equal(R.sanitizeVisual({}).materialDesign,false);assert.equal(R.sanitizeVisual({materialDesign:'true'}).materialDesign,false);const p=R.builtPresets.find(p=>p.name.startsWith('Materia'));assert(p);assert(R.applyProfile({motion:false},p.values).materialDesign);assert.equal(R.applyProfile({motion:false},p.values).motion,false);assert.equal(R.applyProfile({materialDesign:true},R.builtPresets.find(p=>p.name.startsWith('Tempo')).values).materialDesign,false);
for(let s of [.85,1,1.2,1.65])assert(M.typeSize('title',s,false)>M.typeSize('body',s,false)&&M.typeSize('body',s,false)>=M.typeSize('caption',s,false));
console.log(JSON.stringify({roles:roles.length,surfaceContrastChecks:checks,minimumSurfaceContrast:min,controlContrastChecks:controls,minimumControlContrast:controlMin,controlStates:roles.length*32,presetCompatibility:true}));
