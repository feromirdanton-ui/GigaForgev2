/* AUREA: bounded spatial hierarchy, independent of the photonic equations.
 * Pure functions shared by Qt and the offline browser composition proof. */
var PHI = (1 + Math.sqrt(5)) / 2;
function bound(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
function rhythm(width, scale) {
    var s = bound(Number(scale)||1, .75, 1.5);
    var unit = bound(Math.round(width/110), 8, 14)*s;
    return {gap:Math.round(unit), inset:Math.round(unit*PHI), small:Math.round(unit/PHI)};
}
function heroPlan(width, scale, textScale) {
    var w = Math.max(0,Number(width)||0), r=rhythm(w,scale), t=bound(Number(textScale)||1,.75,2);
    var gap=r.gap, showState=w>=Math.max(620,520*t),
        state=showState?bound(w*.23,150,210):0,
        core=bound(w*.20,88,158), available=Math.max(0,w-state-gap*(showState?2:1));
    core=Math.min(core,available*.32);
    var center=showState?bound(w/PHI,core/2+gap,w-state-gap-core/2):w-core/2;
    var copy=Math.max(0,center-gap-core/2);
    return {gap:gap,copy:copy,core:core,state:state,showState:showState,
        coreCenter:center, titleSize:bound(w/36,19,30),
        coreSize:Math.min(core*.82,120*bound(Number(scale)||1,.75,1.5))};
}
function graphPlan(width,height,count,scale) {
    var w=Math.max(0,Number(width)||0), h=Math.max(0,Number(height)||0), s=bound(Number(scale)||1,.75,1.5);
    var n=bound(Math.floor(Number(count)||0),0,6), nodeW=Math.min(158*s,w*.34), nodeH=Math.min(44*s,h*.16),
        x=nodeW/2+Math.min(8*s,w*.025), y=nodeH/2+Math.min(7*s,h*.025);
    var left=x, right=w-x, top=y, bottom=h-y, up=h*.34, down=h*.66;
    var positions=n===0?[]:n===1?[[w/2,top]]:n===2?[[left,h/2],[right,h/2]]:
       n===3?[[w/2,top],[left,down],[right,down]]:
       n===4?[[left,up],[right,up],[left,down],[right,down]]:
       n===5?[[w/2,top],[left,up],[right,up],[left,down],[right,down]]:
       [[w/2,top],[left,up],[right,up],[left,down],[right,down],[w/2,bottom]];
    var coreSize=Math.max(0,Math.min(120*s,w*.24,h*.28,Math.max(0,w-2*(nodeW+Math.min(8*s,w*.025)))*.80));
    return {positions:positions,nodeWidth:nodeW,nodeHeight:nodeH,coreSize:coreSize,compact:h<310*s||w<350*s};
}
// The label is optional at very small sizes. Never let it obscure a node.
function graphLabel(plan,width,height,labelWidth,labelHeight,gap) {
    var w=Number(width),h=Number(height),lw=Number(labelWidth),lh=Number(labelHeight);
    var g=Math.max(0,Number(gap)||0);
    if(!plan||![w,h,lw,lh,g].every(Number.isFinite)||w<=0||h<=0||lw<=0||lh<=0)
        return {visible:false,x:0,y:0};
    var x=(w-lw)/2,y=h/2+plan.coreSize/2+g;
    var visible=plan.positions.length>0&&x>=0&&y+lh<=h;
    for(var p of plan.positions){
        var left=p[0]-plan.nodeWidth/2,top=p[1]-plan.nodeHeight/2;
        if(x<left+plan.nodeWidth+g&&x+lw+g>left&&y<top+plan.nodeHeight+g&&y+lh+g>top)visible=false;
    }
    return {visible:visible,x:x,y:y};
}
function routeHierarchy(role, edge, active, typing) {
    // Architectural light, not another activity classifier. Side rails recede;
    // graph activity receives an accent only from actual lifecycle evidence.
    var table={hero:.91, composer:.80, graph:.86, chat:.49, context:.58, sidebar:.43, ambient:.60};
    var gain=table[role] === undefined?.68:table[role];
    if(edge) gain=active?1.12:.60;
    if(typing) gain*=role==='composer'?.84:role==='chat'?.58:.76;
    return gain;
}
function compositionApproach(current,target,dt,moving) {
    return moving?current+(target-current)*(1-Math.exp(-3.2*Math.max(0,dt))):target;
}
if(typeof module!=='undefined'&&module.exports)module.exports={rhythm,heroPlan,graphPlan,graphLabel,routeHierarchy,compositionApproach};

/* FORMA: attention is a composition constraint, never a task classifier.
 * Role budgets are dimensionless gain caps, not photometric measurements. */
var spatialRoles = ['hero','composer','graph','chat','context','sidebar','ambient'];
var roleRectsKeys = {hero:'hero',composer:'composer',graph:'orchestration',chat:'chat',context:'context',sidebar:'sidebar'};
function usableRect(r) {
    return !!r && [r.x,r.y,r.w,r.h].every(Number.isFinite) && r.w>0 && r.h>0;
}
function focusRole(rects, focus) {
    if (!usableRect(focus)) return '';
    var x=focus.x+focus.w/2,y=focus.y+focus.h/2,best='',area=Infinity;
    for (var role of spatialRoles) {
        var r=rects[roleRectsKeys[role]];
        if(!usableRect(r)||x<r.x||x>r.x+r.w||y<r.y||y>r.y+r.h)continue;
        // Ignore a root focus scope covering almost the entire panel.
        if(focus.w*focus.h>r.w*r.h*1.1)continue;
        if(r.w*r.h<area){area=r.w*r.h;best=role;}
    }
    return best;
}
function attentionPlan(input) {
    input=input||{};var rects=input.rects||{},visible={ambient:true};
    for(var role of spatialRoles)if(role!=='ambient')visible[role]=usableRect(rects[roleRectsKeys[role]]);
    var active=[];
    for(var i=0;i<6;i++)if(visible.graph&&usableRect(rects['node'+i])&&Array.isArray(input.activeAgents)&&input.activeAgents.indexOf(i)>=0)active.push(i);
    var state=Number(input.state), view=String(input.view||''), f=focusRole(rects,input.focus), mode='balance', primary='hero';
    if(input.typing===true&&visible.composer){mode='compose';primary='composer';}
    else if(input.reading===true&&visible.chat){mode='read';primary='chat';}
    else if(f==='sidebar'||f==='context'){mode='inspect';primary=f;}
    else if(f==='chat'){mode='read';primary='chat';}
    else if(f==='graph'||view==='orchestrate'||view==='agents'){mode='observe';primary='graph';}
    else if(view==='files'||view==='settings'||view==='intellectus'){mode='quiet';primary='ambient';}
    else if(state===4){mode='verify';primary='chat';}
    else if(active.length&&[1,2,3].indexOf(state)>=0){mode='observe';primary='graph';}
    else if(view==='research'||view==='deepResearch'||view==='explore'){mode='inspect';primary='context';}
    if(!visible[primary])primary=visible.chat?'chat':visible.hero?'hero':'ambient';
    var tables={
        balance:{hero:.64,composer:.65,graph:.70,chat:.46,context:.45,sidebar:.32,ambient:.38},
        compose:{hero:.32,composer:.94,graph:.43,chat:.29,context:.26,sidebar:.19,ambient:.22},
        read:{hero:.30,composer:.40,graph:.42,chat:.66,context:.30,sidebar:.20,ambient:.23},
        observe:{hero:.55,composer:.48,graph:1.04,chat:.43,context:.53,sidebar:.28,ambient:.34},
        verify:{hero:.45,composer:.45,graph:.69,chat:.70,context:.55,sidebar:.27,ambient:.32},
        inspect:{hero:.36,composer:.42,graph:.55,chat:.40,context:.76,sidebar:.36,ambient:.29},
        quiet:{hero:.32,composer:.40,graph:.37,chat:.34,context:.36,sidebar:.28,ambient:.22}
    };
    var limits={balance:3.60,compose:2.65,read:2.55,observe:3.70,verify:3.45,inspect:3.10,quiet:2.20};
    var gains={},sum=0;
    for(var role of spatialRoles){var v=tables[mode][role];if(mode==='inspect'&&primary==='sidebar'){if(role==='sidebar')v=.70;if(role==='context')v=.36;}
        gains[role]=visible[role]?v:0;sum+=gains[role];}
    var factor=Math.min(1,limits[mode]/Math.max(.00001,sum));
    for(var role of spatialRoles)gains[role]*=factor;
    // Allocate active edges from a bounded aggregate accent budget. No invented
    // transfers, no boosts to configured-but-idle nodes. User attention wins.
    var edgeBudget=mode==='compose'||mode==='read'||mode==='quiet'?.94:1.72;
    for(var i=0;i<6;i++)gains['edge'+i]=visible.graph&&usableRect(rects['node'+i])?(active.indexOf(i)>=0?Math.min(1.12,edgeBudget/Math.sqrt(active.length)): .23):0;
    return {mode:mode,primary:primary,gains:gains,roleBudget:limits[mode],activeCount:active.length,edgeBudget:edgeBudget};
}
if(typeof module!=='undefined'&&module.exports)Object.assign(module.exports,{attentionPlan,focusRole,spatialRoles});
