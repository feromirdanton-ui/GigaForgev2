const assert=require("node:assert/strict");
const B=require("../gigaforge/desktop/qml/photonic/host-budget.js");
let s=B.create();assert.equal(B.select(s,"high",false).fps,30);
for(let i=0;i<5;i++)B.observe(s,90,90,true,false);
assert.equal(s.level,"balanced");
for(let i=0;i<5;i++)B.observe(s,90,90,true,false);
assert.equal(s.level,"eco");
for(let i=0;i<6;i++)B.observe(s,130,130,true,false);
assert.equal(s.halted,true);
s=B.create();B.select(s,"high",true);assert.equal(s.level,"eco");
for(let i=0;i<200;i++)B.observe(s,4,50,true,true);
assert.equal(s.level,"eco");assert.equal(s.halted,false);
for(let i=0;i<200;i++)B.observe(s,4,50,false,false);
assert.equal(s.level,"eco");
for(const level of ["eco","balanced","high"]){
 const state=B.create(),mode=B.select(state,level,false);
 let last=null,count=0;
 for(let now=0;now<10000;now+=1000/144){if(B.due(now,last,mode,true,true)){last=now;count++;}}
 assert(count<=mode.fps*10+4);
 assert(!B.due(100,0,mode,false,false));
}
s=B.create();B.select(s,"balanced",false);for(let i=0;i<100;i++)B.observe(s,3,2000,true,false);assert.equal(s.level,"balanced");
console.log("PASS host frame cap, overload degradation, fallback and background gaps");
