/* ANIMA: pure geometry and shared Canvas painter (QML / Chromium / Node).
 * Artistic projection, not a simulation of physical photons or task progress. */
var TAU = Math.PI * 2;
var profiles = {
    neutral: [0.07,0.12,0.82,0.34], dialogue:[0.055,0.16,0.88,0.30],
    research:[0.16,0.31,1.00,0.58], code:[0.035,0.09,0.73,0.25],
    creation:[0.19,0.38,0.94,0.65], document:[0.065,0.16,0.80,0.40],
    orchestration:[0.12,0.26,0.98,0.52], verification:[0.045,-0.13,0.78,0.52]
};
function clamp(v,lo,hi) { return Math.max(lo,Math.min(hi,Number.isFinite(v)?v:lo)); }
function anatomyProfile(activity,state) {
    var p=profiles[activity]||profiles.neutral;
    if(state==='dormant') return [0.025,0.05,0.72,0.16];
    if(state==='completed') return [0.045,0.10,0.85,0.28];
    if(state==='attention') return [0.095,0.17,0.85,0.55];
    return p.slice();
}
function approach(a,b,dt) { return a+(b-a)*(-Math.expm1(-3.6*clamp(dt,0,10))); }
// Consume a clock delta rather than multiplying total time by current rate.
// A pause or renderer clock reset must not teleport the core.
function clockDelta(previous,next) {
    if(!Number.isFinite(previous)||!Number.isFinite(next))return 0;
    return clamp(next-previous,0,0.30);
}
function point(a,k,t,p) {
    var fold=p[0],twist=p[1],spread=p[2],complexity=p[3];
    // Three coherent ribbon families. Within each family the adjacent strands
    // share deformation, with graded offsets instead of unrelated random loops.
    var family=k%3,thread=Math.floor(k/3)-1.5;
    var az=family*2.399963229728653+(0.10+complexity*0.13)*thread;
    var inc=0.49+family*0.29+thread*0.075;
    var wave=fold*(0.74*Math.sin(3*a+family*1.12+thread*.15-t*0.31)+0.26*Math.sin(5*a-family*.55+thread*.10+t*0.19));
    var r=(0.80+wave+thread*.024)*spread;
    var theta=a+twist*Math.sin(2*a+family*.85+thread*.12+t*0.13);
    var x=r*Math.cos(theta), y=r*Math.sin(theta)*Math.cos(inc), z=r*Math.sin(theta)*Math.sin(inc);
    var ca=Math.cos(az),sa=Math.sin(az), xx=x*ca-y*sa; y=x*sa+y*ca;x=xx;
    var tilt=0.43+complexity*0.20+0.12*Math.sin(t*0.17), ct=Math.cos(tilt),st=Math.sin(tilt);
    var yy=y*ct-z*st;z=y*st+z*ct;y=yy;
    var spin=t*0.23,cs=Math.cos(spin),ss=Math.sin(spin);xx=x*cs+z*ss;z=-x*ss+z*cs;x=xx;
    var persp=1/(1-0.18*z);
    return [x*persp,y*persp,z];
}
function geometry(t,p,loops,steps) {
    var groups=[];for(var i=0;i<6;i++)groups.push([[],[],[]]);
    for(var k=0;k<loops;k++){
        var prev=point(0,k,t,p);
        for(var j=1;j<=steps;j++){
            var cur=point(TAU*j/steps,k,t,p), z=(prev[2]+cur[2])*0.5;
            var band=Math.floor(clamp((z+1)*3,0,5.999));
            groups[band][k%3].push([prev[0],prev[1],cur[0],cur[1]]);prev=cur;
        }
    }
    return groups;
}
function rgba(c,a) { return 'rgba('+Math.round(c[0]*255)+','+Math.round(c[1]*255)+','+Math.round(c[2]*255)+','+clamp(a,0,1)+')'; }
function mix(a,b,t){return [a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t,a[2]+(b[2]-a[2])*t];}
function disk(ctx,x,y,r){ctx.beginPath();ctx.arc(x,y,r,0,TAU);ctx.fill();}
function drawCore(ctx,w,h,opt) {
    if(w<2||h<2)return;
    var size=Math.min(w,h),r=size*.43,cx=w/2,cy=h/2,t=opt.phase||0,p=opt.shape||profiles.neutral;
    var e=clamp(opt.energy,0,1),a=opt.accent,b=opt.secondary,white=[.86,.97,1],dark=[.025,.055,.10];
    var colors=[a,b,mix(a,white,.58)],low=size<85,loops=low?9:15,steps=low?40:64;
    var g=geometry(t,p,loops,steps),breath=.5-.5*Math.cos(t*.85);
    ctx.save();ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.lineCap='round';
    var halo=ctx.createRadialGradient(cx,cy,0,cx,cy,r*1.15);
    halo.addColorStop(0,rgba(a,.16+e*.09));halo.addColorStop(.55,rgba(b,.10));halo.addColorStop(1,rgba(b,0));
    ctx.fillStyle=halo;disk(ctx,cx,cy,r*1.15);
    // Depth is created with a single glass body and separately sorted front/back fibers.
    var body=ctx.createRadialGradient(cx-r*.26,cy-r*.31,r*.04,cx,cy,r*.91);
    body.addColorStop(0,rgba(mix(a,white,.38),.24));body.addColorStop(.38,rgba(mix(a,dark,.66),.57));body.addColorStop(.77,rgba(dark,.91));body.addColorStop(1,rgba(mix(b,dark,.68),.80));
    ctx.fillStyle=body;disk(ctx,cx,cy,r*.87);
    for(var band=0;band<6;band++)for(var c=0;c<3;c++){
        var seg=g[band][c];if(!seg.length)continue;
        ctx.beginPath();for(var i=0;i<seg.length;i++){var s=seg[i];ctx.moveTo(cx+s[0]*r,cy+s[1]*r);ctx.lineTo(cx+s[2]*r,cy+s[3]*r);}
        var depth=(band+.5)/6;
        if(band>=3&&!low){ctx.strokeStyle=rgba(colors[c],(.046+e*.030)*depth);ctx.lineWidth=Math.max(2,r*.07);ctx.stroke();}
        ctx.strokeStyle=rgba(colors[c],(.08+.64*depth)*(.77+e*.23));ctx.lineWidth=Math.max(.42,r*(.010+.015*depth));ctx.stroke();
    }
    // Fine Fresnel rim; no full-screen blur, shadow or rapid flashes.
    ctx.lineWidth=Math.max(.55,r*.015);ctx.strokeStyle=rgba(mix(a,white,.3),.20+e*.18);
    ctx.beginPath();ctx.arc(cx,cy,r*.875,0,TAU);ctx.stroke();
    ctx.strokeStyle=rgba(white,.38+e*.12);ctx.lineWidth=Math.max(.65,r*.021);
    ctx.beginPath();ctx.arc(cx,cy,r*.875,3.55,4.95);ctx.stroke();
    // Discrete surface highlights are decorative, not unconfirmed network transfers.
    for(var k=0;k<(low?3:5);k++){
        var q=point(t*.31+k*1.7,k*2,t,p);if(q[2]<0)continue;
        ctx.fillStyle=rgba(colors[k%3],.60+e*.24);disk(ctx,cx+q[0]*r,cy+q[1]*r,Math.max(.7,r*.022));
    }
    var heart=ctx.createRadialGradient(cx,cy,0,cx,cy,r*.36);
    heart.addColorStop(0,rgba(mix(a,white,.72),.27+e*.18));heart.addColorStop(.58,rgba(a,.10+breath*.04));heart.addColorStop(1,rgba(a,0));ctx.fillStyle=heart;disk(ctx,cx,cy,r*.36);
    ctx.restore();
}
var roleColors={plan:'#b8a5ff',build:'#68d9f6',review:'#f4cc8c',discover:'#70dfc4',memory:'#a0c2f5',delegate:'#e5a5e9',general:'#a9bdcb'};
function agentIdentity(agent) {
    agent=agent||{};var name=String(agent.name||'').toLowerCase(),stage=String(agent.stage||'').toLowerCase(),group=String(agent.group||'').toLowerCase();
    var kind='general';
    if(group==='subagent')kind='general'; // runtime role is not known merely from its name
    else if(/^(planner|tot)$/.test(name)||/^plan/.test(stage))kind='plan';
    else if(/^(reviewer|constitutional|reflection|self_debug)$/.test(name)||/^(review|fix)/.test(stage))kind='review';
    else if(/^(coder|self_consistency)$/.test(name)||/^act/.test(stage))kind='build';
    else if(/^(localizer|retrieval|react)$/.test(name)||/^(slice|exploration)/.test(stage))kind='discover';
    else if(/^(memory|summarizer)$/.test(name)||/^(intake|summarize)/.test(stage))kind='memory';
    else if(group==='delegation'||/^fan_out/.test(stage))kind='delegate';
    return {kind:kind,color:roleColors[kind]};
}
function statusKind(status){var s=String(status||'');if(/^(Ошибка|Есть ошибки|failed|error)$/i.test(s))return 'error';if(/^(Работает|running|working)$/i.test(s))return 'active';if(/^(Завершил|completed|finished)$/i.test(s))return 'done';if(/^(Нет результата|no result)$/i.test(s))return 'no-result';if(/^(В каталоге|Ожидание|idle|pending|waiting|in catalog)$/i.test(s))return 'idle';return 'unknown';}
// The evidence store's state enum is authoritative, independent of language.
function evidenceStatusKind(state) {
    switch(state) {
    case 'running':return 'active';
    case 'completed':return 'done';
    case 'error':return 'error';
    case 'queued':return 'queued';
    case 'configured':return 'idle';
    case 'unknown':return 'no-result';
    default:return 'unknown';
    }
}
function drawGlyph(ctx,w,h,kind,color) {
    if(w<2||h<2)return;var s=Math.min(w,h),r=s*.41;ctx.save();ctx.translate(w/2,h/2);ctx.scale(r,r);
    ctx.lineWidth=Math.max(.085,1.1/r);ctx.lineCap='round';ctx.lineJoin='round';ctx.strokeStyle=color;
    function line(points){ctx.beginPath();for(var i=0;i<points.length;i++){if(i)ctx.lineTo(points[i][0],points[i][1]);else ctx.moveTo(points[i][0],points[i][1]);}ctx.stroke();}
    function circle(x,y,rad){ctx.beginPath();ctx.arc(x,y,rad,0,TAU);ctx.stroke();}
    if(kind==='plan'){line([[0,-.8],[.72,.47],[-.72,.47],[0,-.8]]);line([[0,-.8],[0,.47]]);circle(0,.1,.13);}
    else if(kind==='build'){line([[-.34,-.67],[-.84,0],[-.34,.67]]);line([[.34,-.67],[.84,0],[.34,.67]]);line([[.17,-.8],[-.17,.8]]);}
    else if(kind==='review'){line([[0,-.87],[.72,-.44],[.63,.40],[0,.86],[-.63,.40],[-.72,-.44],[0,-.87]]);line([[-.37,0],[-.10,.28],[.43,-.32]]);}
    else if(kind==='discover'){circle(-.12,-.12,.53);line([[.29,.29],[.77,.77]]);circle(-.12,-.12,.16);}
    else if(kind==='memory'){function oval(y,end){var pts=[];for(var j=0;j<=24;j++){var a=end*j/24;pts.push([.68*Math.cos(a),y+.26*Math.sin(a)]);}line(pts);}oval(-.50,TAU);line([[-.68,-.50],[-.68,.46]]);line([[.68,-.50],[.68,.46]]);oval(0,Math.PI);oval(.46,Math.PI);}
    else if(kind==='delegate'){line([[0,-.52],[0,.05],[-.62,.49]]);line([[0,.05],[.62,.49]]);circle(0,-.66,.15);circle(-.70,.57,.15);circle(.70,.57,.15);}
    else {circle(0,0,.65);line([[0,-.80],[.80,0],[0,.80],[-.80,0],[0,-.80]]);circle(0,0,.15);}
    ctx.restore();
}
function drawStatus(ctx,w,h,status,color){if(w<2||h<2)return;var r=Math.min(w,h)*.35;ctx.save();ctx.translate(w/2,h/2);ctx.strokeStyle=color;ctx.fillStyle=color;ctx.lineWidth=Math.max(1,r*.25);ctx.lineCap='round';
    if(status==='active'){disk(ctx,0,0,r*.72);}else if(status==='error'){ctx.beginPath();ctx.moveTo(-r,-r);ctx.lineTo(r,r);ctx.moveTo(r,-r);ctx.lineTo(-r,r);ctx.stroke();}else if(status==='done'){ctx.beginPath();ctx.moveTo(-r,0);ctx.lineTo(-r*.25,r*.65);ctx.lineTo(r,-r*.70);ctx.stroke();}else if(status==='queued'){ctx.beginPath();ctx.moveTo(0,-r);ctx.lineTo(r,0);ctx.lineTo(0,r);ctx.lineTo(-r,0);ctx.closePath();ctx.stroke();}else if(status==='no-result'){ctx.beginPath();ctx.moveTo(-r,0);ctx.lineTo(r,0);ctx.stroke();}else if(status==='unknown'){ctx.beginPath();ctx.moveTo(-r*.55,-r*.45);ctx.quadraticCurveTo(0,-r*1.35,r*.55,-r*.45);ctx.quadraticCurveTo(r*.7,0,0,r*.15);ctx.stroke();disk(ctx,0,r*.68,Math.max(.5,r*.18));}else{ctx.beginPath();ctx.arc(0,0,r*.75,0,TAU);ctx.stroke();}ctx.restore();}
if(typeof module!=='undefined'&&module.exports)module.exports={anatomyProfile,approach,clockDelta,point,geometry,drawCore,agentIdentity,statusKind,evidenceStatusKind,drawGlyph,drawStatus};
