// Exercise the actual embedded frame wrapper without a GPU or a browser.
const assert=require("node:assert/strict");
const fs=require("node:fs"),path=require("node:path");
const ui=path.join(__dirname,"../gigaforge/desktop/qml/photonic");
const budget=require(path.join(ui,"host-budget.js"));
const adapter=fs.readFileSync(path.join(ui,"host-adapter.js"),"utf8");
const wrapper=adapter.slice(adapter.indexOf("  const originalDraw = draw;"),adapter.indexOf("  // Host lifecycle:"));
const create=new Function("JubileeBudget",`
let calls=0, queued=0, nowMs=0, raf=0,last=0;
let snapshot={active:true},visible=true,dirty=true,geoPending=false,gpuFailure="",failure="";
const document={hidden:false},cfg={quality:"balanced"},performance={now:()=>nowMs};
let moving=true;
function motionAllowed(){return moving&&snapshot.active!==false}
function requestAnimationFrame(){return ++queued}
function cancelAnimationFrame(){}
function draw(){}
let frame=()=>{calls++;dirty=false;geoPending=false};
`+wrapper+`
return {step(now,active,hidden,move,mark){snapshot.active=active;document.hidden=hidden;moving=move;dirty=mark;frame(now);return {calls,queued,last}},pause(){hostLastFrame=null}};
`);
const f=create(budget);
for(let i=0;i<120;i++)f.step(i*10,false,false,true,true);
assert.equal(f.step(1200,false,false,true,true).calls,0);
for(let i=0;i<120;i++)f.step(1210+i*10,true,true,true,true);
assert.equal(f.step(2410,true,true,true,true).calls,0);
f.pause();
let first=f.step(30000,true,false,true,true);
assert.equal(first.calls,1);assert.equal(first.last,30000);
for(let i=1;i<=100;i++)f.step(30000+i*10,true,false,true,true);
let after=f.step(31010,true,false,false,false);
assert(after.calls<=27&&after.calls>=20);
let still=after.calls;
for(let i=0;i<100;i++)assert.equal(f.step(32000+i*10,true,false,false,false).calls,still);
assert.equal(f.step(34000,true,false,false,true).calls,still+1);
console.log("PASS actual host frame wrapper: pause, hidden window, resume, cap, static idle");
