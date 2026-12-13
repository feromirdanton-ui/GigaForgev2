const fs=require('fs'),vm=require('vm'),assert=require('assert/strict'),path=require('path');
const c=vm.createContext({});vm.runInContext(fs.readFileSync(path.join(__dirname,'../gigaforge/desktop/qml/GeniusNavigation.js'),'utf8').replace(/^\.pragma library\s*/,''),c);
const cmds=[{id:'overview',ru:'Обзор',en:'Overview'},{id:'orchestrate',ru:'Ход запуска',en:'Run timeline'},{id:'newChat',ru:'Новый чат',en:'New chat',disabled:true},{id:'currentFile',ru:'Открытый файл',en:'Current file'},{id:'focusWorkspace',ru:'Режим фокуса',en:'Focus workspace'}];
const files=[{path:'qml/Main.qml',name:'Main.qml'},{path:'tests/Main.qml',name:'Main.qml'},{path:'qml/Navigation.js',name:'Navigation.js'},{path:'qml',is_directory:true}];
const chats=[{id:'a',title:'Проект ёлка',active:true},{id:'b',title:'Программа',active:false}];
const agents=[{name:'researcher',role:'Research',roleRu:'Исследователь'}];
const library=[{path:'docs/architecture.md',name:'architecture.md',note:'Архитектура памяти'}];
const topics=[{id:'t',query:'Память системы',state:'ready'}];
const ix=c.index(cmds,files,chats,agents,library,topics,true,'ru',{running:true,page:'files',dirty:true,openPath:'qml/Main.qml'});
const rows=q=>c.search(ix,q,60).rows;
assert.equal(rows('')[0].value,'orchestrate');assert(rows('').every(x=>x.kind==='command'));
assert.equal(rows('/')[0].value,'qml/Main.qml');assert.equal(rows('/ qml main').length,2);
assert.equal(rows('/ tests main')[0].value,'tests/Main.qml');assert.equal(rows('/ navgtn')[0].value,'qml/Navigation.js');
// A dirty editor may regain focus but cannot be replaced by another file.
assert.equal(rows('/ qml main')[0].disabled,false);
assert.equal(rows('/ tests main')[0].disabled,true);
// Shells without knowledge search should permit a literal tilde in filenames.
assert.equal(c.parse('~notes',['command','chat','file','agent']).query,'~notes');
const actions=[{id:'help',kind:'command',title:'Сочетания клавиш'}];
const invoice={id:'invoice',kind:'file',title:'Счёт 00001.txt',disabled:true};
assert.equal(c.search(actions,'счет').rows[0].id,'help'); // abbreviation only
const exact=c.search([...actions,invoice],'счет').rows;
assert.equal(exact.length,1);assert.equal(c.nextEnabled(exact,-1,1),-1);
assert.equal(rows('@ елка')[0].value,'a');assert.equal(rows('@ программа')[0].disabled,true);
assert.equal(rows('# исследователь')[0].value,'researcher');assert.equal(rows('~ архитектура памяти')[0].value,'docs/architecture.md');assert.equal(rows('~ память системы')[0].value,'t');
assert.equal(rows('> focus workspace')[0].value,'focusWorkspace');assert.equal(rows('/ missing').length,0);
assert.equal(c.nextEnabled(rows('@'),0,1),0);assert.equal(c.nextEnabled(rows('@ программа'),-1,1),-1);
assert.equal(c.nextEnabled([{disabled:false},{disabled:false}],-1,-1),1);
assert.equal(ix.filter(x=>x.value==='qml').length,0);
assert.equal(c.parse(' / QML\\Main.qml ').query,'qml/main.qml');
const en=c.index(cmds,files,chats,agents,library,topics,false,'en',{});assert.equal(c.search(en,'> обзор',60).rows[0].title,'Overview');
let h={entries:[],cursor:-1};for(const p of ['overview','forge','files','files','agents'])h=c.record(h,p);
assert.equal(JSON.stringify(h.entries),JSON.stringify(['overview','forge','files','agents']));h=c.move(h,-1);assert.equal(h.entries[h.cursor],'files');h=c.record(h,'settings');assert.equal(JSON.stringify(h.entries),JSON.stringify(['overview','forge','files','settings']));
for(let i=0;i<100;i++)h=c.record(h,'p'+i);assert.equal(h.entries.length,40);assert.equal(h.cursor,39);assert.equal(c.move(h,999).cursor,39);assert.equal(c.move(h,-999).cursor,0);assert.equal(c.move({entries:[],cursor:-1},1).cursor,-1);
// Large mixed index: exact results and caps, plus invariant that typed scopes never leak.
const large=c.index(cmds,Array.from({length:1200},(_,i)=>({path:'src/part'+i+'/component.qml',name:'component.qml'})),chats,agents,library,topics,true,'ru',{});
let checks=0;for(let i=0;i<1200;i++){const r=c.search(large,'/ src/part'+i+'/component.qml',60);assert.equal(r.rows[0].value,'src/part'+i+'/component.qml');assert(r.rows.every(x=>x.kind==='file'));checks++;}
const limited=c.search(large,'/ component',60);assert.equal(limited.rows.length,60);assert.equal(limited.total,1200);
console.log(JSON.stringify({scopedExactSearchCases:checks,cap:limited.rows.length,total:limited.total,ranking:true,bilingual:true,disabledActions:true,history:true,keyboard:true,metadataOnly:true}));
