"""Production Canvas optical comparison in the original HTML shell (not Qt)."""
from pathlib import Path
import base64, json, shutil, copy
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright
from verify_reference_field import HOST,REFERENCE,SETUP_SOURCE,HOST_STOP,image_metrics
from verify_aurea_composition import PROOF,STYLE
from verify_anima_anatomy import NEW_CORE,JS as ANATOMY,LOGO
from verify_materia import INJECT,APPLY
OUT=Path(__file__).resolve().parents[1]/'docs/jubilee/verification/lux';OUT.mkdir(parents=True,exist_ok=True)
def main():
 errors=[];report={'scope':'Production Canvas, original HTML shell with MATERIA and ANIMA, demo data; not Qt or HDR.','frames':[]}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  src,host=[browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1) for _ in range(2)]
  for pg,path in [(src,REFERENCE),(host,HOST)]:
   pg.on('pageerror',lambda e:errors.append(str(e)));html=path.read_text()
   if path==HOST:
    for name in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
     html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text()+'</script>',1)
   pg.set_content(html,wait_until='load');pg.evaluate(HOST_STOP)
  src.add_script_tag(content=(HOST.parent/'composition.js').read_text());src.evaluate(PROOF,{'aurea':True,'css':STYLE});src.add_script_tag(content=INJECT);src.evaluate(APPLY)
  src.evaluate('''()=>{$('heroTitle').textContent='Оптическая архитектура';$('heroEyebrow').textContent='JUBILEE / SPECTRAL ATELIER';$('ctxTask').textContent='Исследование светового поля';$('ctxState').textContent='Браузерный стенд';$('chatScroll').innerHTML='<div class="message user"><div class="bubble"><div class="msg-meta">Вы · демонстрационный сценарий</div><p>Как сохранить различимость тонких волокон в световом поле?</p></div></div><div class="message"><div class="bubble"><div class="msg-meta">GigaForge · демонстрация</div><p>Управление экспозицией сохраняет цвет и структуру. Рассеянный свет обрамляет пространство, не перекрывая текст.</p></div></div>'; }''')
  p=src.evaluate(SETUP_SOURCE,'canvas');p['rects']['workspace']=src.evaluate("()=>{const {x,y,w,h}=rect($('workspace'));return {x,y,w,h};}")
  p.update(view='forge',spatialMorph=True,semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},state=2,activeAgents=[1])
  p['settings'].update(quality='balanced',adaptive='off',frameBudget=0,profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125)
  src.evaluate('()=>{ctx.clearRect(0,0,W,H);$("gpuField").style.display="none";}')
  src.add_script_tag(content="window.AnimaProof=(function(){"+ANATOMY+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE,LOGO)
  def capture(name,settings):
   host.evaluate('p=>GFPhotonicHost.update(p)',settings);v=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert v['ok'],v
   f=OUT/(name+'-field.png');host.screenshot(path=str(f),omit_background=True)
   src.evaluate('''data=>{document.getElementById('proof-field')?.remove();const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete");src.screenshot(path=str(OUT/(name+'.png')))
   report['frames'].append({'name':name,'phase':v['phase'],'renderer':v['renderer'],'lux':v['lux'],'routes':v['routes']});return v
  capture('morphos',p);p['luxOptics']=True;v=capture('lux',p);assert v['lux']['canvasScattering'];q=copy.deepcopy(p);q['reading']=True;v=capture('read',q);assert v['lux']['quiet']
  # Test production smoothing independently of deterministic static capture.
  host.evaluate('p=>GFPhotonicHost.update(p)',p);a=host.evaluate('()=>GFPhotonicHost.capture(1.85)')['lux']['exposure']
  host.evaluate('p=>GFPhotonicHost.update(p)',q);trace=[a]
  for dt in [.025,.10,.25,.50,.75]:
   t=host.evaluate('dt=>GFPhotonicHost.step(dt)',dt);assert t['ok'],t;trace.append(t['lux']['exposure'])
  assert all(x>=y for x,y in zip(trace,trace[1:])) and trace[-1]<trace[0],trace
  report['liveExposureTransition']=trace
  # Reduced motion applies the optical target without a time animation.
  still=copy.deepcopy(q);still['motion']=False;host.evaluate('p=>GFPhotonicHost.update(p)',still);t=host.evaluate('()=>GFPhotonicHost.step(.025)');assert t['ok'] and abs(t['lux']['exposure']-trace[-1])<.001,t
  report['reducedMotion']=True
  # The real production scatter method must not add anything in a protected interior.
  proof=host.evaluate('''()=>{const c=document.createElement('canvas'),m=document.createElement('canvas');c.width=m.width=160;c.height=m.height=100;const x=c.getContext('2d'),y=m.getContext('2d');x.fillStyle='#ff5bdc';x.fillRect(20,25,120,5);y.fillStyle='#000';y.fillRect(55,0,50,100);x.globalCompositeOperation='destination-out';x.drawImage(m,0,0);x.globalCompositeOperation='source-over';LuxOptics.scatter(c,m,{exposure:1,near:.35,far:.23},1,1);const data=x.getImageData(0,0,160,100).data;let maxProtected=0,halo=0;for(let j=0;j<100;j++)for(let i=0;i<160;i++){const a=data[(j*160+i)*4+3];if(i>=55&&i<105)maxProtected=Math.max(maxProtected,a);else if(j>32)halo+=a;}return {maxProtected,halo};}''');assert proof['maxProtected']==0 and proof['halo']>0,proof;report['maskTest']=proof
  q['settings']['bloom']=0;host.evaluate('p=>GFPhotonicHost.update(p)',q);v=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert v['ok'] and not v['lux']['canvasScattering'];report['zeroBloom']=True
  browser.close()
 report['errors']=errors;assert not errors,errors;report['samePhaseDelta']=image_metrics(OUT/'morphos-field.png',OUT/'lux-field.png');assert report['samePhaseDelta']['pixels_different']>100
 (OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 images=[Image.open(OUT/(n+'.png')).convert('RGB') for n in ('morphos','lux','read')];w,h=1008,630;g=18;sheet=Image.new('RGB',(2*w+3*g,2*(h+42)+80),'#07111b');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',23);d.text((g,15),'LUX / Spectral Atelier · production Canvas · HTML proxy, not Qt',font=font,fill='#dcecf2')
 for i,(im,txt) in enumerate(zip(images,['MORPHOS / original optics','LUX / observation','LUX / reading'])):
  x=g+(i%2)*(w+g);y=62+(i//2)*(h+42);d.text((x,y),txt,font=font,fill='#a8c4d2');sheet.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y+30))
 # fourth panel: close-ups of same physical region
 x=2*g+w;y=62+h+42;d.text((x,y),'Optical detail / same phase',font=font,fill='#a8c4d2');
 for j,im in enumerate(images[:2]):
  crop=im.crop((245,35,1110,222));sheet.paste(crop.resize((w,220),Image.Resampling.LANCZOS),(x,y+45+j*270));d.text((x,y+268+j*270),['MORPHOS','LUX'][j],font=font,fill='#a8c4d2')
 sheet.save(OUT/'comparison.png');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
