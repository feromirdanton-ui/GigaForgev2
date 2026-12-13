const fs = require('fs'), vm = require('vm'), assert = require('assert'), path = require('path');
const qml = path.join(__dirname, '..', '..', '..', 'gigaforge', 'desktop', 'qml');
const ref = vm.createContext({});
vm.runInContext(fs.readFileSync(path.join(qml, 'JubileeReference.js'), 'utf8').replace(/^\.pragma library\s*/, ''), ref);
const previous = {palette:'custom', colorA:'#ff0000', motion:false, theme:'obsidian', left:300, speed:200, renderer:'native'};
const preset = ref.builtPresets.find(p => p.name==='Apotheosis Aurora');
const next=ref.applyProfile(previous,preset.values);
assert.equal(next.palette,'aurora'); assert.equal(next.renderer,'auto'); assert.equal(next.motion,false); assert.equal(next.theme,'obsidian'); assert.equal(next.left,300); assert.equal(next.speed,ref.defaults.speed);
const sanitized=ref.sanitizeVisual({quality:'bad', speed:Infinity, intensity:999, renderer:'native', colorA:'url(x)', transfers:'false', extra:1});
assert.equal(sanitized.quality,'balanced'); assert.equal(sanitized.speed,100); assert.equal(sanitized.intensity,150); assert.equal(sanitized.colorA,ref.defaults.colorA); assert.equal(sanitized.renderer,'native'); assert.equal(sanitized.transfers,true); assert(!('extra' in sanitized));
const payload = JSON.stringify({schema:'gigaforge.visual-preset',version:1,name:'Aurora',values:ref.visualSnapshot(next)});
assert.equal(ref.decodeProfile(payload).values.palette,'aurora'); assert.equal(ref.decodeProfile('{}'),null); assert.equal(ref.decodeProfile(payload.replace('"version":1','"version":2')),null);
// Extract real QML functions for deterministic geometry and mask tests without Qt.
const code = fs.readFileSync(path.join(qml,'LivingField.qml'),'utf8');
function extract(name) {const start=code.indexOf('function '+name+'('); assert(start>=0); let i=code.indexOf('{',start),depth=0; for(;i<code.length;i++){if(code[i]==='{')depth++;if(code[i]==='}'&&--depth===0)return code.slice(start,i+1)} throw Error(name);}
// Regex scanner above decrements only on close brace due short circuit.
function rect(x,y,width,height){return {x,y,width,height,right:x+width,bottom:y+height,centerX:x+width/2,centerY:y+height/2}}
const rects={chatHistoryPanel:rect(0,40,220,900),mainWorkspacePane:rect(230,40,940,900),contextPane:rect(1190,40,330,900),pageHeading:rect(230,65,940,140),heroCore:rect(690,80,100,100),taskComposerPanel:rect(230,820,940,130),forgeChatPane:rect(230,220,520,590),forgeAgentNetwork:rect(760,220,410,590),topbarNavigationRow:rect(0,0,1540,38),chatTranscript:rect(250,260,480,500),taskComposer:rect(240,850,900,80),forgeHeadingText:rect(245,75,220,30)};
const required=['chatHistoryPanel','contextPane','topbarNavigationRow','chatTranscript','taskComposer','forgeHeadingText','pageHeading'];
const env=vm.createContext({Math, width:1540,height:980,renderScale:1,canvasField:{width:1540,height:980},opticsBudget:.8,sceneGeometryRevision:1,sceneRect:name=>rects[name],sceneItemRect:name=>rects[name],setting:(k,v)=>v,beginSceneRectPass(){},heroProtectionNames:[],forgeProtectionNames:['forgeHeadingText'],protectedSceneNames:()=>required,Qt:{vector4d:(x,y,z,w)=>({x,y,z,w})}});
vm.runInContext(['drawSceneRoutes','nativeRoutes','nativeProtection'].map(extract).join('\n'),env); env.root=env;
const routes=env.nativeRoutes(); assert(routes.length>=6&&routes.length<=12);
for (const route of routes){assert(route.points.length>=4);assert(route.width>0&&route.width<=200);assert(route.opacity>0&&route.opacity<=1);for(const [x,y] of route.points){assert(Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x)<=2&&Math.abs(y)<=2)}}
const canvasCalls=[]; env.drawSceneRoute=(ctx,points,seed,w,a)=>canvasCalls.push({points,w,a}); env.drawSceneRoutes({},{}); assert.equal(canvasCalls.length,routes.length); assert.equal(canvasCalls[0].points[0][0]/1540,routes[0].points[0][0]);
const masks=env.nativeProtection(); assert(masks.length<=8); for(const name of required){const r=rects[name]; assert(masks.some(m=>m.x<=r.x/1540+1e-8 && m.y<=r.y/980+1e-8 && m.x+m.z>=r.right/1540-1e-8 && m.y+m.w>=r.bottom/980-1e-8),`unprotected ${name}`)}
console.log(JSON.stringify({status:'PASS',routes:routes.length,protectedGroups:masks.length,checks:['deterministic preset','preserved preferences','invalid values sanitized','profile schema roundtrip','Canvas/native route parity','normalized finite route geometry','all reading regions covered']}));
