const fs=require('fs'),assert=require('assert'),path=require('path');const s=fs.readFileSync(path.join(__dirname,'../gigaforge/desktop/qml/OrchestraGraph.js'),'utf8').replace('.pragma library','');const m={exports:{}};new Function('module',s)(m);const layout=m.exports.layout;
let cases=0;
for(let n=1;n<=100;n++)for(let width=1;width<=n;width++){
 let t=Array.from({length:n},(_,i)=>({id:String(i),title:'Task '+i,layer:1+Math.floor(i/width),state:'todo',blocked:i>=width?[''+(i-width)]:[],deps:i>=width?[''+(i-width)]:[]}));let g=layout(t);assert.equal(g.nodes.length,n);assert.equal(g.edges.length,n-width);for(let i=0;i<n;i++){let a=g.nodes[i];assert(a.x>=0&&a.y>=0&&a.x+a.w<=g.width&&a.y+a.h<=g.height);for(let j=i+1;j<n;j++){let b=g.nodes[j];assert(a.x+a.w<=b.x||b.x+b.w<=a.x||a.y+a.h<=b.y||b.y+b.h<=a.y)}}for(let e of g.edges)assert(e.from.x+e.from.w<e.to.x);cases++;
}
assert.equal(layout([]).nodes.length,0);console.log('ORCHESTRA graph: '+cases+' layered layouts, non-overlap and edge direction passed');
const focus=m.exports.focusTasks;
const fork=[{id:'a',deps:[]},{id:'b',deps:['a']},{id:'c',deps:['a']},{id:'d',deps:['b']},{id:'e',deps:['c','d']},{id:'f',deps:[]}];
assert.deepEqual(focus(fork,'b').map(t=>t.id),['a','b','d','e']);assert.deepEqual(focus(fork,'e').map(t=>t.id),['a','b','c','d','e']);assert.deepEqual(focus(fork,'f').map(t=>t.id),['f']);assert.deepEqual(focus(fork,'missing'),fork);
// Check reachability independently over 100 deterministic DAGs.
let focusCases=0;for(let n=1;n<=100;n++){let rows=Array.from({length:n},(_,i)=>({id:String(i),deps:Array.from({length:i},(_,j)=>j).filter(j=>(i*31+j*17)%19===0).map(String)}));let reach=(from,to)=>from===to||rows[Number(to)].deps.some(p=>reach(from,p));for(let i=0;i<n;i++){let expected=rows.filter(t=>reach(t.id,String(i))||reach(String(i),t.id));assert.deepEqual(focus(rows,String(i)),expected);focusCases++}}
console.log('MAGNUM OPUS: '+focusCases+' focused DAG views, source order and transitive reachability passed');
