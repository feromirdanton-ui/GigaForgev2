.pragma library
// A bounded, navigable star map of explicit relations only. Coordinates are
// normalized to the layout; full source lists remain available below the map.
function layout(path, links) {
    if (!path) return {nodes:[], edges:[], hidden:0};
    links=links||{};
    var nodes=[{id:'source',kind:'source',title:String(path).split('/').pop(),value:String(path),x:.5,y:.5}],edges=[];
    function add(rows, kind, x) {
        var seen=Object.create(null), valid=[];
        (rows||[]).forEach(function(r){
            var value=kind==='topic'?(r&&r.id):r;
            if(typeof value!=='string'||!value.trim()||seen[value]||(kind==='file'&&value===path))return;
            seen[value]=true;valid.push({value:value,title:kind==='topic'?String(r.query||value):value.split('/').pop()});
        });
        var show=valid.slice(0,4);
        show.forEach(function(r,i){
            var id=kind+':'+r.value;
            nodes.push({id:id,kind:kind,title:r.title,value:r.value,x:x,y:show.length===1?.5:.13+i*.74/(show.length-1)});
            edges.push({from:'source',to:id});
        });
        return valid.length-show.length;
    }
    var hidden=add(links.topics,'topic',.166)+add(links.related,'file',.834);
    return {nodes:nodes,edges:edges,hidden:hidden};
}
if(typeof module!=='undefined'&&module.exports) module.exports={layout:layout};
