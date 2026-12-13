/* LUX: bounded optical adaptation and SDR scattering. No framebuffer readback.
   Exposure is estimated from runtime intent and emitted power, not a histogram. */
const LuxOptics=(()=>{
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const number=(v,d)=>Number.isFinite(v)?v:d;
  function target({intensity=100,energy=1,agents=0,mode='',profile='',bloom=100}={}){
    const load=clamp(number(intensity,100)/100,0,1.5)*clamp(number(energy,1),.3,1.8);
    const n=clamp(number(agents,0),0,6), quiet=['read','compose','silence','quiet','contemplation','composition'].includes(String(mode).toLowerCase())||profile==='focus';
    const exposure=clamp(1.05/Math.sqrt(Math.max(.75,load)*(1+n*.075)),.68,1.12)*(quiet?.88:1);
    const amount=clamp(number(bloom,100)/100,0,1.5);
    return {exposure,near:amount*(quiet?.16:.26),far:amount*(quiet?.075:.16),quiet};
  }
  function approach(old,next,dt,moving){
    if(!old||!moving)return {...next};
    const k=1-Math.exp(-clamp(number(dt,0),0,.12)* (next.exposure<old.exposure?5:2.5));
    return {exposure:old.exposure+(next.exposure-old.exposure)*k,near:old.near+(next.near-old.near)*k,far:old.far+(next.far-old.far)*k,quiet:next.quiet};
  }
  // CPU mirror of the new shader's peak shoulder; used by mathematical tests.
  function tone(rgb,exposure){const p=Math.max(0,...rgb);const e=1-Math.exp(-p*1.35*exposure);return [...rgb.map(v=>Math.pow(clamp(v/Math.max(p,.0001),0,1),.85)*e),e];}
  let near,far,overlay;
  function buffer(c,w,h){c=c||document.createElement('canvas');if(c.width!==w)c.width=w;if(c.height!==h)c.height=h;return c;}
  function scatter(canvas,mask,settings,dpr,budget){
    const w=canvas.width,h=canvas.height;if(!w||!h)return false;
    const main=canvas.getContext('2d');
    // SDR cannot recover clipped highlights: only attenuate existing opacity.
    const gain=Math.min(1,settings.exposure);
    if(gain<1){main.save();main.setTransform(1,0,0,1,0,0);main.globalCompositeOperation='destination-in';main.globalAlpha=gain;main.fillStyle='#fff';main.fillRect(0,0,w,h);main.restore();}
    if(budget<=.18||settings.near+settings.far<=0)return false;
    const nw=Math.max(1,Math.ceil(w/2)),nh=Math.max(1,Math.ceil(h/2)),fw=Math.max(1,Math.ceil(w/4)),fh=Math.max(1,Math.ceil(h/4));
    near=buffer(near,nw,nh);far=buffer(far,fw,fh);overlay=buffer(overlay,w,h);
    const n=near.getContext('2d'),f=far.getContext('2d'),o=overlay.getContext('2d');
    if(!('filter' in n))return false;
    // Blur only a downsampled copy of the already masked light layer. All
    // scratch contexts stay in device pixels, independent of reference DPR.
    function blur(c,source,x,y,r){c.save();c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,x,y);c.filter=`blur(${r}px)`;c.drawImage(source,0,0,x,y);c.restore();}
    blur(n,canvas,nw,nh,Math.max(1,2.4*dpr));
    blur(f,near,fw,fh,Math.max(1,3.8*dpr));
    o.save();o.setTransform(1,0,0,1,0,0);o.clearRect(0,0,w,h);o.globalAlpha=clamp(settings.near*budget*settings.exposure,0,.45);o.drawImage(near,0,0,w,h);
    o.globalCompositeOperation='lighter';o.globalAlpha=clamp(settings.far*budget*settings.exposure,0,.30);o.drawImage(far,0,0,w,h);
    o.globalAlpha=1;o.globalCompositeOperation='destination-out';o.drawImage(mask,0,0,w,h);o.restore();
    main.save();main.setTransform(1,0,0,1,0,0);main.globalAlpha=1;main.globalCompositeOperation='destination-over';main.drawImage(overlay,0,0);main.restore();return true;
  }
  return {target,approach,tone,scatter};
})();
if(typeof module!=='undefined')module.exports=LuxOptics;
