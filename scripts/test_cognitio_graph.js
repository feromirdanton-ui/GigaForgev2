const fs=require('fs'),assert=require('assert'),path=require('path');
const src=fs.readFileSync(path.join(__dirname,'../gigaforge/desktop/qml/CognitioGraph.js'),'utf8').replace('.pragma library','');
const m={exports:{}};new Function('module',src)(m);const layout=m.exports.layout;
assert.deepStrictEqual(layout('',{}),{nodes:[],edges:[],hidden:0});let cases=0;
for(let t=0;t<=20;t++)for(let f=0;f<=20;f++){
 let links={topics:Array.from({length:t},(_,i)=>({id:'t'+i,query:'Topic '+i})),related:Array.from({length:f},(_,i)=>'dir/file'+i)};
 let g=layout('main.qml',links);assert.strictEqual(g.nodes.length,1+Math.min(4,t)+Math.min(4,f));assert.strictEqual(g.edges.length,g.nodes.length-1);assert.strictEqual(g.hidden,Math.max(0,t-4)+Math.max(0,f-4));
 assert.strictEqual(new Set(g.nodes.map(n=>n.id)).size,g.nodes.length);
 for(let e of g.edges){assert(e.from==='source');assert(g.nodes.some(n=>n.id===e.to));}
 for(let h of [208,240,300])for(let w of [320,480,800])for(let i=0;i<g.nodes.length;i++)for(let j=i+1;j<g.nodes.length;j++){
  let a=g.nodes[i],b=g.nodes[j];assert(Math.abs(a.x-b.x)*w>=w*.285||Math.abs(a.y-b.y)*h>=32);
 }
 cases++;
}
const g=layout('same',{topics:[{id:'one',query:'One'},{id:'one',query:'duplicate'},null],related:['same','a','a','b','']});assert.strictEqual(g.edges.length,3);assert(g.nodes.every(n=>n.value!=='duplicate'));
console.log(`COGNITIO graph: ${cases} node-count combinations; 3969 layout variants; duplicate and self-link guards passed`);
