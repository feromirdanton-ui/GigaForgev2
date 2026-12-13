/* Shared pure semantic vocabulary; QML, browser and Node use this file. */
var signatures = {
    neutral:       { tint:'#33efd0', width:1,    bend:1,    warp:1,    flow:1,    beat:1,    energy:1,    palette:0,   hero:1, graph:1, chat:1, context:1, composer:1, sidebar:1 },
    dialogue:      { tint:'#48efcf', width:1.04, bend:.82,  warp:.80,  flow:.76,  beat:.80,  energy:.90,  palette:.40,hero:1.12, graph:.80, chat:1.18, context:.90, composer:1.08, sidebar:1 },
    research:      { tint:'#a48cff', width:1.22, bend:1.18, warp:1.20, flow:.94,  beat:.87,  energy:1.06, palette:.62,hero:1, graph:1.10, chat:.93, context:1.18, composer:.88, sidebar:1.06 },
    code:          { tint:'#36cfff', width:.86,  bend:.70,  warp:.82,  flow:1.18, beat:1.08, energy:1.04, palette:.56,hero:.96, graph:1.10, chat:.96, context:1.04, composer:1.18, sidebar:.95 },
    creation:      { tint:'#ed83eb', width:1.18, bend:1.24, warp:1.16, flow:.96,  beat:1.12, energy:1.04, palette:.61,hero:1.10, graph:.95, chat:1.10, context:1, composer:1.12, sidebar:.94 },
    document:      { tint:'#e6b9ff', width:1.08, bend:.94,  warp:.92,  flow:.84,  beat:.87,  energy:.93,  palette:.48,hero:1.05, graph:.90, chat:1.14, context:1.10, composer:1, sidebar:.94 },
    orchestration: { tint:'#f7bf76', width:1.14, bend:1.10, warp:1.13, flow:1.10, beat:1.06, energy:1.08, palette:.52,hero:1.08, graph:1.20, chat:.92, context:1, composer:1.03, sidebar:.96 },
    verification:  { tint:'#89e8ff', width:.90,  bend:.84,  warp:.92,  flow:.88,  beat:1.14, energy:1,    palette:.56,hero:.98, graph:1.16, chat:.94, context:1.12, composer:.90, sidebar:.94 }
};
function text(v) { return String(v || '').toLowerCase(); }
function matches(v, re) { return re.test(text(v)); }
function taskFamily(kind, mode) {
    return ({code:'code',artifact:'creation',artifact_edit:'creation',mixed:'code',answer:'dialogue',analysis:'research',document:'document'})[kind] || (mode==='chat'?'dialogue':'neutral');
}
function classify(rows, options) {
    rows=rows&&typeof rows.length==='number'?rows:[]; options=options||{};
    var start=-1, data={}, row=null, running=!!options.running, mode=text(options.mode), family=taskFamily(options.taskKind,mode), phase='awake';
    for(var i=rows.length-1;i>=0;i--) if(rows[i] && rows[i].kind==='command' && (rows[i].data||{}).role==='user'){start=i;break;}
    if(start>=0){var command=rows[start].data||{};mode=text(command.task_mode||mode);family=taskFamily(command.task_kind||options.taskKind,mode);}
    var agents={}, group=false;
    for(var j=start+1;j<rows.length;j++){
        var r=rows[j]||{}, d=r.data||{}, e=text(d.event), name=text(d.name), key=String(d.spawn_index===undefined?name:d.spawn_index+':'+name);
        if(e==='subagents.spawn')group=true;
        if(e==='subagents.finish'){group=false;agents={};}
        if(e==='subagent.start'&&name)agents[key]=name;
        if(e==='subagent.finish'&&name)delete agents[key];
        if(r.kind==='snapshot'||(r.kind==='tool'&&name==='snapshot'))continue;
        if(['thought','tool','step','error','say'].indexOf(r.kind)>=0){row=r;data=d;}
    }
    var activeNames=Object.keys(agents).map(function(k){return agents[k];}).filter(function(n,i,a){return a.indexOf(n)===i;});
    var lifecycle=matches(data.event,/^subagents?\./);
    var event=(lifecycle?[data.event]:[data.event,data.action,data.action_type,data.node,data.name,data.phase]).map(text).join(' ');
    var failed=matches(data.goal_status||data.run_status||((mode==='chat')?'':options.status),/failed|error|blocked|attention|cancelled|ошиб|заблок/);
    if(row&&row.kind==='error')phase='attention';
    else if(options.terminal)phase=running&&matches(event,/run_tests|pytest|verify|verif|review/)?'verifying':'executing';
    else if(options.search)phase='exploring';
    else if(running){
        if(matches(event,/verify|verif|review|critic|run_tests|pytest|check(?:ing|s|\b)|проверк|реценз/))phase='verifying';
        else if(matches(event,/research|explor|search|browser|web|source|read_file|read_range|read_structure|grep|исслед/))phase='exploring';
        else if(matches(event,/file_edit|write|edit|patch|terminal|shell|run_command|repair|create_file|execut|subagent|goal\.publish/))phase='executing';
        else phase='thinking';
    } else if(row&&row.kind==='say'&&String(row.text||'').trim()&&!failed)phase='completed';
    else if(failed&&row)phase='attention';
    else if(row&&matches(options.status,/^(success|succeeded|completed|done)$/))phase='completed';
    else phase=options.connected===false?'dormant':'awake';
    var activity=family;
    if(phase==='verifying')activity='verification';
    else if(options.search||phase==='exploring')activity='research';
    else if(options.terminal)activity='code';
    else if(running&&(group||activeNames.length))activity='orchestration';
    else if(running&&matches(event,/file_edit|write_file|edit_file|edit_function|create_file|terminal|shell|run_command/)&&family==='neutral')activity='code';
    if(['awake','dormant','completed','attention'].indexOf(phase)>=0)activity='neutral';
    return {phase:phase, family:family, activity:activity, mode:mode, activeNames:running?activeNames:[], parallel:running&&(group||activeNames.length>1)};
}
function signature(name){return signatures[name]||signatures.neutral;}
function approach(current,target,dt,rate){return current+(target-current)*(-Math.expm1(-Math.max(0,dt)*rate));}
function hexMix(a,b,k){return '#'+[1,3,5].map(function(i){return Math.round(parseInt(a.slice(i,i+2),16)*(1-k)+parseInt(b.slice(i,i+2),16)*k).toString(16).padStart(2,'0');}).join('');}
function createClock(){return {transport:0,pulse:0,last:0,initialized:false};}
// Integrate velocity, not absolute time * velocity. The unwrapped phase is
// retained through zero speed, reversal and pause; no particle is respawned.
function advanceClock(clock,t,pulse,flow,dir){
    if(!clock.initialized){clock.transport=t*pulse*flow*dir;clock.pulse=t*pulse;clock.last=t;clock.initialized=true;return;}
    var dt=Math.max(0,t-clock.last);clock.last=t;
    clock.transport+=dt*pulse*flow*dir;clock.pulse+=dt*pulse;
}
if(typeof module!=='undefined'&&module.exports)module.exports={classify,signature,approach,hexMix,createClock,advanceClock};
