/* TEMPO: evidence and temporal design, shared by QML, Node and the proof page.
 * These are observed events, never an estimated percentage of work. */
var phases = ['ready','thinking','research','execution','verification','finish'];
var checkKeys = ['passed','failed','skipped','unavailable'];
function lower(value){return String(value || '').toLowerCase();}
function isReport(row){
    var d=(row||{}).data||{};
    return row && row.kind==='say' && d.completion_report===true && ['agent','goal'].indexOf(lower(d.task_mode))>=0;
}
function scope(rows){
    rows=rows||[];var start=-1, report=-1;
    for(var i=0;i<rows.length;i++){
        var r=rows[i]||{},d=r.data||{};
        if(r.kind==='command'&&d.role==='user'){start=i;report=-1;}
        else if(isReport(r))report=i;
    }
    var command=start>=0?rows[start]:null;
    // Diagnostic keys only. Live acknowledgement is handled by TempoActivity in
    // the bridge, independent of history loading and the rolling row indices.
    var key=command?JSON.stringify([start,command.ts||command.timestamp||'',command.text||'']):'';
    return {start:start,report:report,taskKey:key,reportKey:report>=0?JSON.stringify([key,report,rows[report].ts||rows[report].timestamp||'']):''};
}
function evidence(report){
    report=report||{};
    var counts={passed:0,failed:0,skipped:0,unavailable:0},checks=Array.isArray(report.checks)?report.checks:[],requiredFailed=0,requiredUnconfirmed=0;
    for(var i=0;i<checks.length;i++){
        var c=checks[i]||{},s=lower(c.status);
        if(checkKeys.indexOf(s)<0)s='unavailable';counts[s]++;
        if(c.required!==false){if(s==='failed')requiredFailed++;if(s==='skipped'||s==='unavailable')requiredUnconfirmed++;}
    }
    var status=lower(report.verification_status),files=Array.isArray(report.files)?report.files:[];
    // Agent mode "accepted" is not the same claim as goal mode "passed".
    var verification=status==='passed'?'verified':status==='failed'?'failed':status==='unavailable'?'unavailable':'unconfirmed';
    var publication=files.length===0?'no-files':report.accepted===true?'accepted':report.accepted===false?'unpublished':'unknown';
    return {counts:counts,total:checks.length,verification:verification,publication:publication,files:files.length,
        requiredFailed:requiredFailed,requiredUnconfirmed:requiredUnconfirmed};
}
function phaseFor(row){
    var d=row.data||{},event=lower(d.event),kind=row.kind;
    if(/^subagents?\./.test(event))return '';
    if(kind==='thought'||kind==='reasoning')return 'thinking';
    if(kind!=='step'&&kind!=='tool')return '';
    var name=[event,d.node,d.action_type,d.name,d.phase].map(lower).join(' ');
    var command=lower(d.command);
    if(/verify|verif|validat|run_tests|review|critic|check\b|\btest\b/.test(name)||(/terminal|shell|run_command/.test(name)&&/\b(pytest|unittest|npm\s+test|cargo\s+test|ctest|ruff|eslint)\b/.test(command)))return 'verification';
    if(/research|search|explor|browser|source|read_file|read_range|grep|glob|web/.test(name))return 'research';
    if(/file_edit|write|edit|patch|terminal|shell|code|\bact\b|run_command|execut|publish|repair|create_file/.test(name))return 'execution';
    return kind==='step'?'thinking':'';
}
function trace(rows,running){
    rows=rows||[];var task=scope(rows),seen={},latest='',attention=false,completed=false,terminal=false;
    if(task.start>=0){seen.ready=true;latest='ready';}
    // No prior history is borrowed into the current task. An intermediate
    // failure is not a permanent failure if a subsequent report supersedes it.
    for(var i=task.start+1;i<rows.length;i++){
        var row=rows[i]||{},d=row.data||{};
        if(isReport(row)){
            var e=evidence(d),status=lower(d.status);
            attention=e.verification==='failed'||e.requiredFailed>0||/failed|blocked|error|attention|cancel/.test(status);
            if(e.total>0||e.verification==='verified'||e.verification==='failed')seen.verification=true;
            terminal=true;completed=!attention; seen.finish=true;latest='finish';
        }else if(row.kind==='error'){attention=true;}
        else {var p=phaseFor(row);if(p){seen[p]=true;latest=p;}}
    }
    var active=running&&!terminal?(latest==='ready'?'thinking':latest||'thinking'):'';
    var items=phases.map(function(key){return {key:key,state:key===active?'active':seen[key]?'observed':'pending'};});
    if(attention)items.push({key:'attention',state:'attention'});
    return {items:items,task:task,latest:latest,terminal:terminal,completed:completed,attention:attention};
}
function segments(counts,width,gap){
    width=Math.max(0,Number(width)||0);gap=Math.max(0,Number(gap)||0);
    var items=checkKeys.filter(function(key){return (counts[key]||0)>0;});
    var total=items.reduce(function(sum,key){return sum+counts[key];},0);
    if(!total||!width)return [];
    gap=Math.min(gap,width/(items.length*3));
    var usable=width-gap*(items.length-1),x=0;
    return items.map(function(key){var w=usable*counts[key]/total;var s={key:key,x:x,width:w,count:counts[key]};x+=w+gap;return s;});
}
function drawRail(ctx,width,height,counts,colors){
    if(width<=0||height<=0)return;
    ctx.save();ctx.clearRect(0,0,width,height);
    var items=segments(counts,width,3);
    if(!items.length){ctx.fillStyle=colors.empty;ctx.fillRect(0,height*.4,width,height*.2);ctx.restore();return;}
    items.forEach(function(s){
        ctx.fillStyle=colors[s.key];ctx.fillRect(s.x,0,s.width,height);
        if(s.key==='skipped'||s.key==='unavailable'){
            ctx.save();ctx.beginPath();ctx.rect(s.x,0,s.width,height);ctx.clip();ctx.strokeStyle=colors.hatch;ctx.lineWidth=1;
            for(var x=s.x-height;x<s.x+s.width;x+=5){ctx.beginPath();ctx.moveTo(x,height);ctx.lineTo(x+height,0);ctx.stroke();}ctx.restore();
        }
    });ctx.restore();
}
if(typeof module!=='undefined'&&module.exports)module.exports={scope,isReport,evidence,phaseFor,trace,segments,drawRail};
