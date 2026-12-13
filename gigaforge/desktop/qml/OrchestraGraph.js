.pragma library
// OPUS dependency graph, not observed runtime dependencies. Stable layers.
function layout(tasks, viewportWidth, viewportHeight) {
    var groups={},nodes=[],edges=[],byId=Object.create(null),w=188,h=64,gx=40,gy=20,pad=20;
    (tasks||[]).forEach(function(t){var l=t.layer; if(!groups[l])groups[l]=[];groups[l].push(t)});
    var layers=Object.keys(groups).map(Number).sort(function(a,b){return a-b}), maxRows=0;
    layers.forEach(function(l){maxRows=Math.max(maxRows,groups[l].length)});
    if(layers.length && viewportWidth>0)w=Math.min(188,Math.max(148,Math.floor((viewportWidth-2*pad-(layers.length-1)*gx)/layers.length)));
    var top=Math.max(pad,Math.floor(((viewportHeight||0)-(maxRows*(h+gy)-gy))/2));
    layers.forEach(function(l,i){groups[l].forEach(function(t,j){var n={id:t.id,title:t.title,state:t.state,blocked:t.blocked.length>0,layer:l,x:pad+i*(w+gx),y:top+(j+(maxRows-groups[l].length)/2)*(h+gy),w:w,h:h};nodes.push(n);byId[n.id]=n})});
    (tasks||[]).forEach(function(t){(t.deps||[]).forEach(function(d){if(byId[d]&&byId[t.id])edges.push({from:byId[d],to:byId[t.id]})})});
    return {nodes:nodes,edges:edges,width:Math.max(1,2*pad+layers.length*(w+gx)-gx),height:Math.max(1,top+pad+maxRows*(h+gy)-gy,viewportHeight||0)};
}
// Ancestors and descendants only: unrelated sibling branches stay outside focus.
// This is an induced view; source task data and original layer numbers stay intact.
function focusTasks(tasks, selected) {
    var rows=tasks||[], byId=Object.create(null), children=Object.create(null), keep=Object.create(null);
    rows.forEach(function(t){byId[t.id]=t;children[t.id]=[]});
    if(!byId[selected])return rows;
    rows.forEach(function(t){(t.deps||[]).forEach(function(d){if(children[d])children[d].push(t.id)})});
    function walk(next){var seen=Object.create(null),pending=[selected];while(pending.length){var id=pending.pop();if(seen[id]||!byId[id])continue;seen[id]=true;keep[id]=true;next(id).forEach(function(d){pending.push(d)})}}
    walk(function(id){return byId[id].deps||[]});walk(function(id){return children[id]});
    return rows.filter(function(t){return keep[t.id]});
}
if(typeof module!=='undefined'&&module.exports)module.exports={layout:layout,focusTasks:focusTasks};
