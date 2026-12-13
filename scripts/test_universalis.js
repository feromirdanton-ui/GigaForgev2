const fs=require('fs'),vm=require('vm'),assert=require('assert');
const ctx=vm.createContext({});vm.runInContext(fs.readFileSync('gigaforge/desktop/qml/Universalis.js','utf8').replace('.pragma library',''),ctx);
vm.runInContext(`
let rows=[];
for(let i=0;i<4;i++){let r=add(rows,{kind:'file',id:'f'+i,title:'File '+i});if(!r.ok)throw Error('add');rows=r.rows;}
if(add(rows,{kind:'file',id:'f4',title:'File 4'}).ok)throw Error('limit');
if(!add(rows,rows[0]).unchanged)throw Error('duplicate');
if(move(rows,rows[0].key,-1)!==rows)throw Error('boundary');
let count=0;
for(let width=240;width<=2000;width+=4)for(let n=0;n<=4;n++)for(const single of [true,false]){if(columns(width,n,single)!==(!single&&width>=680&&n>1?2:1))throw Error('layout');count++;}
let m=move(rows,rows[1].key,-1);if(m[0].id!=='f1'||rows[0].id!=='f0')throw Error('immutable reorder');
if(remove(m,m[0].key).length!==3)throw Error('remove');
if(candidates([{kind:'page',id:'forge',title:'Forge'},rows[0],{kind:'mission',id:'m',title:'M'}],rows).length!==1)throw Error('candidates');
if(modelRow({kind:'mission',id:'m'},{tasks:[{id:'m'}]}).id!=='m')throw Error('model');
if(modelRow({kind:'run',id:'none'}, {})!==null)throw Error('missing');
`,ctx);console.log('Universalis: 4410 responsive cases, reference operations passed');
