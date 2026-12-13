const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const ctx=vm.createContext({});vm.runInContext(fs.readFileSync(path.join(__dirname,'../gigaforge/desktop/qml/Intellectus.js'),'utf8').replace(/^\.pragma library\s*/,''),ctx);
let pins=[];for(let i=0;i<8;i++){const r=ctx.pin(pins,'chat','chat-'+i,'Chat '+i);assert(r.ok);pins=r.rows;}
assert(!ctx.pin(pins,'chat','new','New').ok);assert(ctx.pin(pins,'chat','chat-0','Renamed').ok);assert(!ctx.pin(pins,'page','unknown','x').ok);assert(ctx.remove(pins,pins[2].key).length===7);
assert(ctx.available(pins[0],{chats:[{id:'chat-0'}]}));assert(!ctx.available(pins[0],{chats:[]}));assert(ctx.available({kind:'page',id:'intellectus'},{}));
const tasks=[{id:'a',state:'done',blocked:[]},{id:'b',state:'todo',blocked:[]},{id:'c',state:'doing',blocked:[]},{id:'d',state:'todo',blocked:['c']}];
let s=ctx.summary({tasks,runs:[{displayState:'ended',review:'unreviewed'},{displayState:'runtime_error',review:'changes_requested'},{displayState:'unconfirmed',review:'unreviewed'}],sessions:[{}],artifacts:[{}]});assert(s.total===4&&s.ready===1&&s.doing===1&&s.blocked===1&&s.done===1&&s.review===1&&s.uncertain===1&&s.sessions===1);
s=ctx.summary({tasks,errors:{board:'broken',execution:'unavailable',sessions:'broken'}});assert(s.total===null&&s.review===null&&s.sessions===null&&s.artifacts===null);
let files=Array.from({length:1200},(_,i)=>({path:`src/feature_${i}.qml`,name:`feature_${i}.qml`}));files.push({path:'src',is_directory:true});let library=[{path:'src/feature_7.qml'},{path:'research.md'}],artifacts=[{path:'src/feature_42.qml',task:'m'},{path:'src/feature_43.qml',task:'other'}],attachments=[{relative:'src/feature_7.qml'}];
let m=ctx.materials(files,library,artifacts,attachments,'src/feature_3.qml','','m','Feature 42',80);assert(m.total===1201&&m.rows.length===80&&m.rows[0].path==='src/feature_42.qml');let r=m.rows.find(r=>r.path==='src/feature_7.qml');assert(r.saved&&r.staged);assert(ctx.reason(r,false).includes('В контексте'));
for(let i=0;i<1200;i++){let result=ctx.materials(files,library,artifacts,attachments,'',`feature_${i}.qml`,'','',80);assert(result.rows[0].path===`src/feature_${i}.qml`);assert(result.total===1);}
assert(ctx.materials([{path:'тест/Ёлка.qml'}],[],[],[],'','елка','','',20).total===1);assert(ctx.materials(files,[],[],[],'','no-match','','',80).total===0);
// Object keys like __proto__ are data, not inherited map entries.
assert(ctx.materials([{path:'__proto__'}],[],[],[],'','','','',80).total===1);
console.log(JSON.stringify({exactFileSearches:1200,pinCap:8,duplicates:true,staleReferences:true,summaryUnknown:true,metadataReasons:true,relatedArtifacts:true,bilingual:true}));
