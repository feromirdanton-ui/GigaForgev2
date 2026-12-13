const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const c=vm.createContext({});vm.runInContext(fs.readFileSync(path.join(__dirname,'../gigaforge/desktop/qml/Synapse.js'),'utf8').replace(/^\.pragma library\s*/,''),c);
const plain=v=>JSON.parse(JSON.stringify(v));
const files=Array.from({length:1200},(_,i)=>({path:`src/p${i}/Main.qml`,name:'Main.qml'}));
const library=[{path:'src/p12/Main.qml',note:'Архитектура ядра',related:['src/p2/Main.qml','src/p12/Main.qml']},{path:'notes/plan.md',note:'План'}];
assert.equal(c.contextRows(files,library,'','all','src/p42/Main.qml').rows[0].path,'src/p42/Main.qml');
assert.equal(c.contextRows(files,library,'','all','').total,1201);
assert.equal(c.contextRows(files,library,'','all','').rows.length,100);
assert.equal(c.contextRows(files,library,'архитектура','saved','').rows[0].path,'src/p12/Main.qml');
assert.equal(c.contextRows([{path:'dir',is_directory:true}],[],'','all','').total,0);
let searches=0;for(let i=0;i<1200;i++){let r=c.contextRows(files,library,`src/p${i}/Main.qml`,'all','');assert.equal(r.total,1);assert.equal(r.rows[0].path,files[i].path);searches++;}
assert.equal(c.staged([{relative:'a/x.txt'},{relative:''}],'a/x.txt'),true);assert.equal(c.staged([{relative:'a/x.txt'}],'b/x.txt'),false);
assert.equal(c.structured('code',' ','test','','',false),'');
for(const p of c.profiles){for(const en of [true,false]){let d=c.structured(p.id,'objective','result','constraint','test',en);for(const field of ['objective','result','constraint','test'])assert(d.includes(field));}}
assert.deepEqual(plain(c.workspace('code')),{page:'files',focus:true});assert.deepEqual(plain(c.workspace('research')),{page:'explore',focus:false});
assert.equal(c.append('existing',' draft '),'existing\n\ndraft');assert.equal(c.append('existing',' '),'existing');
const text='a\nb\nc\n"</textarea>\n```\n';let sn=c.snapshot('src/main.qml',text,2,6,true);assert.equal(sn.startLine,2);assert.equal(sn.endLine,3);assert.equal(sn.text,'b\nc\n');assert.equal(sn.dirty,true);assert.equal(c.snapshot('x','a'.repeat(6001),0,6001,false),null);assert.equal(c.snapshot('x','  ',0,2,false),null);
let selections=0;for(let a of c.actions){for(let en of [true,false]){const d=c.selectionDraft(a.id,c.snapshot('x',text,0,text.length,true),en);const obj=JSON.parse(d.slice(d.indexOf('{')));assert.equal(obj.excerpt,text);assert.equal(obj.unsaved,true);const ans=c.selectionDraft(a.id,c.answerSnapshot(text),en);assert.equal(JSON.parse(ans.slice(ans.indexOf('{'))).source,'assistant answer');selections+=2;}}
const topics=[{id:'one',query:'test',state:'ready',results:[{path:'src/p12/Main.qml',related:['src/p3/Main.qml','src/p2/Main.qml']}]}];let k=c.knowledge('src/p12/Main.qml',library,topics);assert.deepEqual(plain(k.related),['src/p2/Main.qml','src/p3/Main.qml']);assert.equal(k.topics[0].id,'one');assert.equal(c.knowledge('unknown',library,topics).topics.length,0);
const command=(text)=>({kind:'command',text,data:{role:'user'}});const report={kind:'say',data:{completion_report:true,task_mode:'agent',accepted:true}};
let rows=[command('old'),report,command('new'),{kind:'step',data:{event:'pipeline.plan',plan:['Read','Verify']}},{kind:'tool',text:'Read'},{kind:'error',text:'Oops'}];
let o=c.observatory(rows,true);assert.equal(o.task,'new');assert.equal(o.report,null);assert.deepEqual(plain(o.counts),{step:1,tool:1,error:1});assert.deepEqual(plain(o.plan),['Read','Verify']);assert.equal(o.rows[0].kind,'error');assert.equal(c.observatory(rows.slice(3),true).known,false);assert.equal(c.observatory([...rows,report],false).report.accepted,true);
let long=[command('long'),...Array.from({length:1200},(_,i)=>({kind:'step',text:String(i)}))];assert.equal(c.observatory(long,true).counts.step,1200);assert.equal(c.observatory(long,true).rows.length,40);assert.equal(c.observatory(long.slice(-250),true).known,false);
console.log(JSON.stringify({exactFileSearches:searches,selectionCases:selections,profiles:c.profiles.length,structuredDrafts:c.profiles.length*2,longEvents:1200,knowledgeDedup:true,oldReportExcluded:true,missingBoundarySafe:true}));
