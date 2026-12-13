.pragma library
// Ordered, bounded canvas references. No runtime actions or file reads here.
var kinds=['file','mission','session','run'];
function key(r){return r.kind+':'+r.id;}
function add(rows,r){
    if(!r||kinds.indexOf(r.kind)<0||!r.id||!r.title)return {ok:false,rows:rows};
    if(rows.some(x=>key(x)===key(r)))return {ok:true,rows:rows,unchanged:true};
    if(rows.length>=4)return {ok:false,rows:rows};
    return {ok:true,rows:rows.concat([{key:key(r),kind:r.kind,id:r.id,title:r.title}])};
}
function remove(rows,k){return rows.filter(r=>key(r)!==k);}
function move(rows,k,delta){
    var i=rows.findIndex(r=>key(r)===k),j=i+delta;
    if(i<0||j<0||j>=rows.length||Math.abs(delta)!==1)return rows;
    var copy=rows.slice(),r=copy[i];copy[i]=copy[j];copy[j]=r;return copy;
}
function columns(width,count,single){return !single&&width>=680&&count>1?2:1;}
function modelRow(row,data){
    var field={mission:'tasks',session:'sessions',run:'runs'}[row.kind];
    return field?(data[field]||[]).find(x=>x.id===row.id)||null:null;
}
function candidates(pins,rows){return (pins||[]).filter(r=>kinds.indexOf(r.kind)>=0&&!rows.some(x=>key(x)===key(r)));}
