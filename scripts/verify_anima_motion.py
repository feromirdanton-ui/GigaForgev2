"""Render a deterministic illustrative core sequence using the production painter.
Not a recording of Qt or live Harness; phase, energy and profiles are fixtures.
"""
from pathlib import Path
import base64, io, shutil
from PIL import Image
from playwright.sync_api import sync_playwright
from verify_anima_anatomy import JS, LOGO, OUT

DRAW=r'''async logo=>{
 const im=new Image();im.src=logo;await im.decode();
 const c=document.createElement('canvas');c.width=480;c.height=320;document.body.append(c);
 const ctx=c.getContext('2d');const cases=[['research','exploring','#a48cff','#75a5ff',.68,'RESEARCH'],['code','executing','#36cfff','#33efd0',.72,'CODE'],['verification','verifying','#89e8ff','#75a5ff',.60,'VERIFICATION']];
 const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255);const lerp=(a,b,k)=>a+(b-a)*k;
 window.frame=t=>{const idx=Math.min(2,Math.floor(t/2)),prev=Math.max(0,idx-1),a=cases[prev],b=cases[idx],u=Math.min(1,(t-idx*2)/.52),k=.5-.5*Math.cos(Math.PI*u),ap=anatomyProfile(a[0],a[1]),bp=anatomyProfile(b[0],b[1]);
 ctx.clearRect(0,0,480,320);const bg=ctx.createRadialGradient(240,145,5,240,145,250);bg.addColorStop(0,'#14283a');bg.addColorStop(1,'#07101b');ctx.fillStyle=bg;ctx.fillRect(0,0,480,320);
 ctx.font='600 12px system-ui';ctx.fillStyle='#98b8ca';ctx.fillText('ANIMA / GIGACORE',20,25);ctx.textAlign='right';ctx.fillText('CANVAS MOTION STUDY',460,25);ctx.textAlign='left';
 ctx.save();ctx.translate(124,29);drawCore(ctx,232,232,{phase:1.85+t,energy:lerp(a[4],b[4],k),shape:ap.map((v,i)=>lerp(v,bp[i],k)),accent:rgb(a[2]).map((v,i)=>lerp(v,rgb(b[2])[i],k)),secondary:rgb(a[3]).map((v,i)=>lerp(v,rgb(b[3])[i],k))});ctx.drawImage(im,232*.37,232*.37,232*.26,232*.26);ctx.restore();
 ctx.textAlign='center';ctx.font='600 18px system-ui';ctx.fillStyle='#e3f0f7';ctx.fillText(b[5],240,278);ctx.font='12px system-ui';ctx.fillStyle='#9bb5c7';ctx.fillText('Fixed illustrative sequence · continuous phase',240,299);ctx.textAlign='left';return c.toDataURL('image/png').split(',')[1];};
}'''
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
    p=browser.new_page();p.set_content('<!doctype html><body>');p.add_script_tag(content=JS);p.evaluate(DRAW,LOGO)
    frames=[Image.open(io.BytesIO(base64.b64decode(p.evaluate('t=>frame(t)',i/16)))).convert('RGB') for i in range(96)]
    browser.close()
frames[0].save(OUT/'motion.gif',save_all=True,append_images=frames[1:],duration=62,loop=0,disposal=2,optimize=True)
print('Rendered 96 frames of illustrative 6-second Canvas sequence')
