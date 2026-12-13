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
OUT=Path(__file__).resolve().parents[1]/'docs/jubilee/verification/harmonia';OUT.mkdir(parents=True,exist_ok=True)
def main():
 errors=[];report={'scope':'Production Canvas with HARMONIA, original HTML shell; demo data, not Qt or HDR.','frames':[]}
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
  src.evaluate('''()=>{$('heroTitle').textContent='Единая гармония';$('heroEyebrow').textContent='JUBILEE / UNIFIED ATELIER';$('ctxTask').textContent='Координация шести агентов';$('ctxState').textContent='Браузерный стенд';$('chatScroll').innerHTML='<div class="message user"><div class="bubble"><div class="msg-meta">Вы · демонстрационный сценарий</div><p>Согласуй работу агентов и проверь результаты.</p></div></div><div class="message"><div class="bubble"><div class="msg-meta">GigaForge · демонстрация</div><p>Шесть демонстрационных агентов. Композиция согласует их световые связи и сохраняет читаемость.</p></div></div>'; }''')
  p=src.evaluate(SETUP_SOURCE,'canvas');p['rects']['workspace']=src.evaluate("()=>{const {x,y,w,h}=rect($('workspace'));return {x,y,w,h};}")
  p.update(view='forge',spatialMorph=True,semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},state=2,activeAgents=[0,1,2,3,4,5],luxOptics=True)
  p['settings'].update(quality='balanced',adaptive='off',frameBudget=0,profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125)
  src.evaluate('()=>{ctx.clearRect(0,0,W,H);$("gpuField").style.display="none";}')
  src.add_script_tag(content="window.AnimaProof=(function(){"+ANATOMY+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE,LOGO)
  # Match the shell's demo statuses to the exact six-agent snapshot sent to the engine.
  src.evaluate("""()=>{document.querySelectorAll('.graph-node').forEach(n=>n.classList.add('running'));document.querySelectorAll('#ctxAgents .agent-row').forEach(n=>{n.querySelector('.status').textContent='Активен · демо';n.querySelector('.dot').style.background='#60d9c9';});} """)
  def capture(name,settings):
   host.evaluate('p=>GFPhotonicHost.update(p)',settings);v=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert v['ok'],v
   f=OUT/(name+'-field.png');host.screenshot(path=str(f),omit_background=True)
   src.evaluate('''data=>{document.getElementById('proof-field')?.remove();const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete");src.screenshot(path=str(OUT/(name+'.png')))
   report['frames'].append({'name':name,'phase':v['phase'],'renderer':v['renderer'],'lux':v['lux'],'harmonia':v['harmonia'],'routes':v['routes']});return v
  capture('lux',p);p['harmonia']=True;v=capture('harmonia',p);assert v['harmonia'] and v['harmonia']['allocated']<=v['harmonia']['cap']+1e-10 and v['harmonia']['raw']>v['harmonia']['allocated'],v
  q=copy.deepcopy(p);q['reading']=True;v=capture('read',q);assert v['attention']['mode']=='read' and v['lux']['quiet'] and v['harmonia']['cap']==1.5,v
  e=host.evaluate('()=>LuxOptics.target({intensity:cfg.intensity,energy:liveChoreo.energy,agents:6,mode:"read",profile:cfg.profile,bloom:cfg.bloom}).exposure');assert abs(e-v['lux']['exposure'])<1e-10,(e,v)
  host.evaluate('p=>GFPhotonicHost.update(p)',p);a=host.evaluate('()=>GFPhotonicHost.capture(1.85)');trace=[a['harmonia']['cap']];phase=a['phase'];builds=a['geometryBuilds']
  host.evaluate('p=>GFPhotonicHost.update(p)',q)
  for dt in [.025,.10,.25,.50,.75]:
   t=host.evaluate('dt=>GFPhotonicHost.step(dt)',dt);assert t['ok'] and t['geometryBuilds']==builds and t['harmonia']['allocated']<=t['harmonia']['cap']+1e-10,t;trace.append(t['harmonia']['cap'])
  assert all(x>=y for x,y in zip(trace,trace[1:])) and trace[-1]<trace[0] and t['phase']>phase,trace
  report['liveBudgetTransition']=trace
  paint=copy.deepcopy(q);paint['settings'].update(intensity=70,bloom=55,speed=75,flowWidth=125);host.evaluate('p=>GFPhotonicHost.update(p)',paint);t=host.evaluate('()=>GFPhotonicHost.step(.025)');assert t['ok'] and t['geometryBuilds']==builds,t;report['paintChangesRebuilds']=t['geometryBuilds']-builds
  paint['settings']['routing']=20;host.evaluate('p=>GFPhotonicHost.update(p)',paint);t=host.evaluate('()=>GFPhotonicHost.step(.025)');assert t['ok'] and t['geometryBuilds']==builds+1,t;report['routingChangeRebuilds']=t['geometryBuilds']-builds
  masked=copy.deepcopy(p);masked['masks']=[{'x':0,'y':0,'w':1440,'h':900,'pad':0}];host.evaluate('p=>GFPhotonicHost.update(p)',masked);t=host.evaluate('()=>GFPhotonicHost.step(.025)');assert t['ok'],t
  proof=host.evaluate("()=>{const a=ctx.getImageData(20,20,canvas.width-40,canvas.height-40).data;let max=0;for(let i=3;i<a.length;i+=4)max=Math.max(max,a[i]);return max;}");assert proof==0,proof;report['protectedInteriorMaxAlpha']=proof
  still=copy.deepcopy(q);still['motion']=False;host.evaluate('p=>GFPhotonicHost.update(p)',still);t=host.evaluate('()=>GFPhotonicHost.step(.025)');assert t['ok'] and t['harmonia']['cap']==1.5,t;report['reducedMotion']=True
  browser.close()
 report['errors']=errors;assert not errors,errors;report['samePhaseDelta']=image_metrics(OUT/'lux-field.png',OUT/'harmonia-field.png');assert report['samePhaseDelta']['pixels_different']>100
 (OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 images=[Image.open(OUT/(n+'.png')).convert('RGB') for n in ('lux','harmonia','read')];w,h=1008,630;g=18;sheet=Image.new('RGB',(2*w+3*g,2*(h+42)+80),'#07111b');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',23);d.text((g,15),'HARMONIA / Unified Atelier · production Canvas · HTML proxy, not Qt',font=font,fill='#dcecf2')
 for i,(im,txt) in enumerate(zip(images,['LUX / six active agents','HARMONIA / six active agents','HARMONIA / reading'])):
  x=g+(i%2)*(w+g);y=62+(i//2)*(h+42);d.text((x,y),txt,font=font,fill='#a8c4d2');sheet.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y+30))
 # fourth panel: close-ups of same physical region
 x=2*g+w;y=62+h+42;d.text((x,y),'Optical detail / same phase',font=font,fill='#a8c4d2');
 for j,im in enumerate(images[:2]):
  crop=im.crop((245,35,1110,222));sheet.paste(crop.resize((w,220),Image.Resampling.LANCZOS),(x,y+45+j*270));d.text((x,y+268+j*270),['LUX','HARMONIA'][j],font=font,fill='#a8c4d2')
 sheet.save(OUT/'comparison.png');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
