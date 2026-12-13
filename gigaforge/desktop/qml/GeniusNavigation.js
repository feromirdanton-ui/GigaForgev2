.pragma library

// Local, deterministic search over the already filtered workspace models.
// No disk traversal, content retrieval, network access or execution here.
var scopes = {">":"command", "/":"file", "@":"chat", "#":"agent", "~":"knowledge"}
function normalize(v) {
    return String(v === undefined || v === null ? "" : v).toLowerCase().replace(/ё/g,"е").replace(/\\/g,"/").trim()
}
function parse(query, availableScopes) {
    var q=normalize(query), scope=scopes[q.charAt(0)] || "all"
    if(availableScopes && availableScopes.indexOf(scope)<0) scope="all"
    if(scope!=="all") q=q.slice(1).trim()
    return {scope:scope, query:q, tokens:q ? q.split(/\s+/).slice(0,12) : []}
}
// Tolerate compact file/command abbreviations without letting them outrank an exact match.
function fuzzy(title, token) {
    if(token.length<3 || token.length>24 || /[^a-zа-я0-9]/.test(token)) return false
    for(var start=0;start<title.length;start++) {
        if(title.charAt(start)!==token.charAt(0) || (start>0 && /[a-zа-я0-9]/.test(title.charAt(start-1)))) continue
        var pos=start+1, j=1
        while(j<token.length && pos<title.length && pos-start<token.length+10) {
            if(title.charAt(pos)===token.charAt(j)) j++
            pos++
        }
        if(j===token.length) return true
    }
    return false
}
function score(row, p, match) {
    var title=normalize(row.title), detail=normalize(row.detail), aliases=normalize(row.aliases)
    if(!p.tokens.length) return 1 + (Number(row.priority)||0)
    var total=title===p.query?120:title.indexOf(p.query)===0?65:0
    for(var i=0;i<p.tokens.length;i++) {
        var token=p.tokens[i], at=title.indexOf(token)
        if(at>=0) total+=at===0?36:20
        else if(aliases.indexOf(token)>=0) total+=13
        else if(detail.indexOf(token)>=0) total+=8
        else if(fuzzy(title,token)) { if(match) match.fuzzy=true; total+=3 }
        else return -1
    }
    return total
}
function search(rows, query, limit, availableScopes) {
    var p=parse(query, availableScopes), found=[], fallback=[], seen=Object.create(null)
    for(var i=0;i<rows.length;i++) {
        var r=rows[i]
        if(!r || !r.id || !r.title || (p.scope!=="all" && r.kind!==p.scope)) continue
        // Unscoped empty query is an action launcher, not a dump of project files.
        if(p.scope==="all" && !p.query && r.kind!=="command") continue
        var hit = {row:r,index:i}
        hit.score = score(r,p,hit)
        if(hit.score<0 || seen[r.id]) continue
        seen[r.id]=true
        if(hit.fuzzy) fallback.push(hit)
        else found.push(hit)
    }
    // Abbreviations are a fallback, not competing actions. A literal file or
    // chat match must not be displaced by a fuzzy command when it is disabled.
    if(!found.length) found = fallback
    found.sort(function(a,b){return Number(!!a.row.disabled)-Number(!!b.row.disabled) || b.score-a.score || a.index-b.index})
    return {rows:found.slice(0,Math.max(1,Math.min(100,limit||60))).map(function(x){return x.row}),total:found.length,scope:p.scope}
}
function contextualPriority(command, context) {
    context=context||{}
    if(context.running && command==="orchestrate") return 20
    if(context.running && command==="synapseObserve") return 19
    if(context.staged && command==="synapseContext") return 19
    if(context.page==="forge" && command==="synapseCompose") return 13
    if(context.dirty && command==="currentFile") return 18
    if(command==="focusWorkspace") return 14
    if(context.page==="files" && (command==="currentFile" || command==="refreshFiles")) return 12
    if(context.page==="explore" && (command==="library" || command==="projectSearch")) return 12
    if(context.page==="orchestrate" && command==="goalHistory") return 12
    if(context.page==="forge" && command==="focusTask") return 12
    return 0
}
function index(commands, files, chats, agents, library, topics, running, language, context) {
    var en=language==="en", rows=[], i, x
    for(i=0;i<commands.length;i++) {
        x=commands[i]; rows.push({id:"command:"+x.id,kind:"command",value:x.id,title:en?x.en:x.ru,detail:x.key||"",aliases:x.ru+" "+x.en+" "+x.id+" "+(x.aliases||""),disabled:!!x.disabled,priority:contextualPriority(x.id,context)})
    }
    for(i=0;i<files.length;i++) {
        x=files[i]; if(!x.path || x.is_directory) continue
        var currentFile = context && context.openPath === x.path
        rows.push({id:"file:"+x.path,kind:"file",value:x.path,title:x.name||x.path.split("/").pop(),
                   detail:x.path,aliases:x.suffix||"",priority:currentFile?10:0,
                   disabled:!!(context && context.dirty && !currentFile)})
    }
    for(i=0;i<chats.length;i++) {
        x=chats[i]; if(!x.id) continue
        rows.push({id:"chat:"+x.id,kind:"chat",value:x.id,title:x.title||x.id,
                   updated:x.updated,active:!!x.active,detail:en?"Saved conversation":"Сохранённый диалог",
                   disabled:!!(running||(context&&context.staged))&&!x.active})
    }
    for(i=0;i<agents.length;i++) {
        x=agents[i]; if(!x.name) continue
        rows.push({id:"agent:"+x.name,kind:"agent",value:x.name,title:x.name,detail:(en?x.role:(x.roleRu||x.role))||"",aliases:(x.role||"")+" "+(x.roleRu||"")+" "+(x.group||"")+" "+(x.stage||"")})
    }
    for(i=0;i<library.length;i++) {
        x=library[i]; if(!x.path) continue
        rows.push({id:"knowledge:file:"+x.path,kind:"knowledge",value:x.path,action:"file",title:x.name||x.path,detail:x.path,aliases:x.note||""})
    }
    for(i=0;i<topics.length;i++) {
        x=topics[i]; if(!x.id || !x.query) continue
        rows.push({id:"knowledge:topic:"+x.id,kind:"knowledge",value:x.id,action:"topic",title:x.query,detail:en?"Research topic":"Тема исследования",aliases:x.state||""})
    }
    return rows
}
function record(history,page) {
    if(!page) return history
    var entries=history.entries.slice(0,history.cursor+1)
    if(entries[entries.length-1]!==page) entries.push(page)
    entries=entries.slice(-40)
    return {entries:entries,cursor:entries.length-1}
}
function move(history,delta) {
    return {entries:history.entries.slice(),cursor:history.entries.length?Math.max(0,Math.min(history.entries.length-1,history.cursor+delta)):-1}
}
function nextEnabled(rows,current,delta) {
    var n=rows.length;if(!n)return -1
    if(current<0 || current>=n) current=delta<0?0:-1
    for(var i=1;i<=n;i++) {var j=((current+delta*i)%n+n)%n;if(!rows[j].disabled)return j}
    return -1
}
