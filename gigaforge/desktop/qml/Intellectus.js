.pragma library
// Project-scoped shortcuts. The underlying editor, conversation and saved objects
// remain the only sources of truth; these entries never hold document contents.
var kinds = ['page','file','chat','mission','session','run'];
var pages = ['overview','forge','explore','orchestrate','files','agents','monitoring','settings','intellectus'];
function str(v){return v===null||v===undefined?'':String(v);}
function norm(v){return str(v).toLowerCase().replace(/ё/g,'е');}
function key(kind,id){return kind+':'+id;}
function pin(rows,kind,id,title){
    id=str(id); title=str(title).trim().slice(0,160);
    if(kinds.indexOf(kind)<0||!id||id.length>1024||!title||(kind==='page'&&pages.indexOf(id)<0))return {ok:false,rows:rows};
    var k=key(kind,id), index=rows.findIndex(function(r){return r.key===k;});
    if(index>=0){var next=rows.slice();next[index]={key:k,kind:kind,id:id,title:title};return {ok:true,rows:next};}
    if(rows.length>=8)return {ok:false,rows:rows};
    return {ok:true,rows:rows.concat([{key:k,kind:kind,id:id,title:title}])};
}
function remove(rows,k){return rows.filter(function(r){return r.key!==k;});}
function has(rows,kind,id){return rows.some(function(r){return r.key===key(kind,id);});}
function available(row,models){
    if(row.kind==='page')return pages.indexOf(row.id)>=0;
    var source={file:'files',chat:'chats',mission:'tasks',session:'sessions',run:'runs'}[row.kind];
    if(!source || !models || !Array.isArray(models[source]))return false;
    return models[source].some(function(r){return row.kind==='file'?r.path===row.id&&!r.is_directory:r.id===row.id;});
}
function summary(data){
    var err=data.errors||{}, t=data.tasks||[], runs=data.runs||[];
    return {total:err.board?null:t.length,ready:err.board?null:t.filter(function(r){return r.state==='todo'&&!r.blocked.length;}).length,
        doing:err.board?null:t.filter(function(r){return r.state==='doing'&&!r.blocked.length;}).length,
        blocked:err.board?null:t.filter(function(r){return !!r.blocked.length;}).length,
        done:err.board?null:t.filter(function(r){return r.state==='done';}).length,
        review:err.execution?null:runs.filter(function(r){return (r.displayState==='ended'||r.displayState==='runtime_error')&&r.review==='unreviewed';}).length,
        uncertain:err.execution?null:runs.filter(function(r){return r.displayState==='unconfirmed';}).length,
        sessions:err.sessions?null:(data.sessions||[]).length, artifacts:err.board?null:(data.artifacts||[]).length};
}
// Metadata relevance only. Exact path tokens, saved sources, current file,
// explicitly related artifact and staged flags are reported as reasons.
function materials(files,library,artifacts,attachments,openPath,query,mission,missionTitle,limit){
    var map=Object.create(null), rows=[], q=norm(query).trim().split(/\s+/).filter(Boolean).slice(0,12),
        hints=norm(missionTitle).split(/[^a-zа-я0-9_]+/).filter(function(t){return t.length>=3;}).slice(0,12);
    function add(x,flag){
        if(!x||!x.path||x.is_directory)return;
        var p=str(x.path); if(!map[p]){map[p]={path:p,name:str(x.name)||p.split('/').pop(),saved:false,artifact:false,related:false,staged:false,current:p===openPath};rows.push(map[p]);}
        var r=map[p]; if(flag==='saved')r.saved=true; if(flag==='artifact'){r.artifact=true;if(mission&&x.task===mission)r.related=true;}
    }
    (files||[]).forEach(function(r){add(r,'file');});(library||[]).forEach(function(r){add(r,'saved');});(artifacts||[]).forEach(function(r){add(r,'artifact');});
    (attachments||[]).forEach(function(a){if(a.relative&&map[a.relative])map[a.relative].staged=true;});
    rows=rows.filter(function(r){var p=norm(r.path);return q.every(function(t){return p.indexOf(t)>=0;});});
    rows.forEach(function(r){var p=norm(r.path);r.matches=hints.filter(function(t){return p.indexOf(t)>=0;}).length;
        r.score=(r.related?120:0)+(r.current?75:0)+(r.staged?40:0)+(r.saved?25:0)+(r.artifact?15:0)+r.matches*10+(q.length&&norm(r.name)===q.join(' ')?90:0);});
    rows.sort(function(a,b){return b.score-a.score||a.path.localeCompare(b.path);});
    return {rows:rows.slice(0,Math.max(1,Math.min(100,limit||60))),total:rows.length};
}
function reason(r,en){var a=[];if(r.related)a.push(en?'Linked to mission':'Связан с миссией');if(r.current)a.push(en?'Open file':'Открытый файл');if(r.staged)a.push(en?'Staged':'В контексте');if(r.saved)a.push(en?'Saved source':'Источник');if(r.artifact&&!r.related)a.push(en?'Registered artifact':'Артефакт');if(r.matches)a.push(en?'Name match':'Совпадение имени');return a.join(' · ');}
