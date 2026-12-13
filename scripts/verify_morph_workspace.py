"""Full reference HTML shell with production MORPHOS light and MATERIA surfaces.
The page geometry is an explicit browser proxy of navigation, not native QML.
"""
from pathlib import Path
import base64,json,shutil
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw,ImageFont
from verify_reference_field import HOST,REFERENCE,SETUP_SOURCE,HOST_STOP
from verify_aurea_composition import PROOF,STYLE
from verify_anima_anatomy import NEW_CORE,JS as ANATOMY,LOGO
from verify_materia import INJECT,APPLY
OUT=Path(__file__).resolve().parents[1]/'docs/jubilee/verification/morphos';OUT.mkdir(parents=True,exist_ok=True)
def main():
 errors=[];report={'scope':'Reference HTML shell, production Canvas light, MATERIA and ANIMA; browser proxy geometry and demo data, not Qt.','frames':[]}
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
  src.evaluate('''()=>{$('heroTitle').textContent='Архитектура живой среды';$('heroEyebrow').textContent='JUBILEE / MORPHOS';$('ctxTask').textContent='Проверка композиции';$('ctxState').textContent='Браузерный стенд';$('chatScroll').innerHTML='<div class="message user"><div class="bubble"><div class="msg-meta">Вы · демонстрационный сценарий</div><p>Как сохранить непрерывность света при смене рабочей области?</p></div></div><div class="message"><div class="bubble"><div class="msg-meta">GigaForge · демонстрация</div><p>Устойчивые маршруты продолжают движение. Их геометрия плавно следует за новой архитектурой, а текст остаётся защищённым.</p></div></div>'; }''')
  def fixture(view):
   p=src.evaluate(SETUP_SOURCE,'canvas');p['rects']['workspace']=src.evaluate("()=>{const {x,y,w,h}=rect($('workspace'));return {x,y,w,h};}")
   p.update(view=view,spatialMorph=True,semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},state=2,activeAgents=[1] if view=='forge' else [])
   p['settings'].update(quality='balanced',adaptive='off',frameBudget=0,profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125)
   if view!='forge':
    p['rects'].pop('chat',None);p['masks'].append({**p['rects']['workspace'],'pad':-4})
   return p
  def capture(name,v):
   assert v['ok'],v;f=OUT/(name+'-field.png');host.screenshot(path=str(f),omit_background=True)
   src.evaluate('''data=>{document.getElementById('proof-field')?.remove();const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(f.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete");src.screenshot(path=str(OUT/(name+'.png')));report['frames'].append({'name':name,'phase':v['phase'],'morph':v['morph']})
  p=fixture('forge');host.evaluate('p=>GFPhotonicHost.update(p)',p);v=host.evaluate('()=>GFPhotonicHost.capture(1.85)');src.evaluate('()=>{ctx.clearRect(0,0,W,H);$("gpuField").style.display="none";}')
  src.add_script_tag(content="window.AnimaProof=(function(){"+ANATOMY+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE,LOGO);capture('workspace-forge',v)
  src.evaluate('''()=>{setView('files');const st=document.createElement('style');st.textContent=`#shell{grid-template-columns:244px minmax(0,1fr)!important}.mainarea{grid-template-columns:minmax(0,1fr)!important}.workspace{grid-template-rows:108px minmax(0,1fr) 120px!important}#context,#orchestration,#heroCore,#heroState,#statebar{display:none!important}.hero .hero-top{grid-template-columns:1fr!important}.hero{grid-template-rows:1fr!important}.hero-copy{padding:9px!important}`;document.head.append(st);document.querySelectorAll('canvas').forEach(c=>{if(c.id!=='field'&&c.id!=='gpuField')c.style.display='none'});$('heroTitle').textContent='Файлы и редактор';$('heroEyebrow').textContent='JUBILEE / MORPHOS';$('chatTitle').textContent='Файлы проекта';$('chatScroll').innerHTML='<div class="ctx-card" style="padding:24px;margin:12px"><h3>Рабочее пространство</h3><p class="micro">Браузерная демонстрация · файловая система не подключена.</p><div class="line" style="margin:20px 0"></div><p class="micro">Свет сохраняет движение вокруг новой архитектуры. Область чтения остаётся свободной.</p></div>';ctx.clearRect(0,0,W,H);visible=false;cancelAnimationFrame(raf);raf=0;}''')
  target=fixture('files');host.evaluate('p=>GFPhotonicHost.update(p)',target);v=host.evaluate('()=>GFPhotonicHost.step(0)');capture('workspace-transition',v);v=host.evaluate('()=>GFPhotonicHost.step(.24)');capture('workspace-morph',v);v=host.evaluate('()=>GFPhotonicHost.step(.66)');capture('workspace-files',v);assert v['morph']['active']==0
  browser.close()
 report['errors']=errors;assert not errors,errors;(OUT/'workspace-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 frames=[Image.open(OUT/(x['name']+'.png')).convert('RGB') for x in report['frames']];w,h=864,540;g=16;sheet=Image.new('RGB',(2*w+3*g,2*(h+35)+80),'#07111b');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',20);d.text((g,12),'MORPHOS / spatial choreography · HTML proxy, demo data, not Qt',font=font,fill='#dcecf2')
 for i,(im,txt) in enumerate(zip(frames,['Forge / initial','Files / first frame','Files / +240 ms','Files / settled'])):
  x=g+(i%2)*(w+g);y=54+(i//2)*(h+35);d.text((x,y),txt,font=font,fill='#91aab8');sheet.paste(im.resize((w,h),Image.Resampling.LANCZOS),(x,y+27))
 sheet.save(OUT/'workspace-comparison.png');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
