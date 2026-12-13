"""Visual composition proof, production light + core + evidence painter, HTML fixture only."""
from pathlib import Path
import base64, json, shutil
from playwright.sync_api import sync_playwright
from verify_reference_field import HOST,REFERENCE,SETUP_SOURCE,HOST_STOP,image_metrics
from verify_aurea_composition import PROOF,STYLE,CORE
from verify_anima_anatomy import NEW_CORE,JS as ANATOMY,LOGO
from verify_tempo_sequence import HTML,DRAW,JS as TEMPO,OUT


def main():
 errors=[]; report={'scope':'Production Canvas field, ANIMA core, TEMPO rail and model inside reference HTML fixture; not Qt or live task.'}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  src,host=[browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1) for _ in range(2)]
  for page,path in [(src,REFERENCE),(host,HOST)]:
   page.on('pageerror',lambda e:errors.append(str(e)));html=path.read_text(encoding='utf-8')
   if path==HOST:
    for name in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
     html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text()+'</script>',1)
   page.set_content(html,wait_until='load');page.evaluate(HOST_STOP)
  src.add_script_tag(content=(HOST.parent/'composition.js').read_text());src.evaluate(PROOF,{'aurea':True,'css':STYLE});src.evaluate('()=>{setState(4,false);visible=false;cancelAnimationFrame(raf);raf=0;}')
  payload=src.evaluate(SETUP_SOURCE,'canvas');payload.update(semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'verification','family':'code','mode':'agent','parallel':False},state=4,activeAgents=[4],reading=True)
  payload['settings'].update(profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125,quality='balanced',adaptive='off',frameBudget=0)
  host.evaluate('p=>GFPhotonicHost.update(p)',payload);r=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert r['ok'],r
  light=OUT/'workspace-field.png';host.screenshot(path=str(light),omit_background=True)
  src.evaluate('''data=>{const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(light.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete")
  src.evaluate(CORE);src.add_script_tag(content="window.AnimaProof=(function(){"+ANATOMY+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE.replace("'research','exploring'","'verification','verifying'").replace('[.643,.549,1]','[.537,.910,1]'),LOGO)
  src.add_script_tag(content=TEMPO)
  css=HTML.split('<style>',1)[1].split('</style>',1)[0]
  src.evaluate('''css=>{const style=document.createElement('style');style.textContent='@scope (#tempo-proof) { '+css+' } #tempo-proof{font:13px system-ui;color:#e8f4fa;line-height:1.45} #tempo-proof .card{padding:9px} #tempo-proof .ribbon{padding:9px} #tempo-proof .value{font-size:14px} #tempo-proof .card-title{font-size:15px} #tempo-proof .file{font-size:11px} #tempo-proof .legend{font-size:11px} #tempo-proof .required{font-size:11px}';document.head.append(style);const proof=document.createElement('div');proof.id='tempo-proof';proof.innerHTML='<div style="font-size:10px;letter-spacing:1px;color:#91aab8;margin-bottom:8px">ТЕСТОВЫЙ ОТЧЁТ · НЕ LIVE RUNTIME</div><div id=old></div><div id=new></div><div id=trace></div><div id=states></div>';const body=document.getElementById('chatScroll');body.innerHTML='<div class="message user"><div class="bubble" style="width:100%"><div class="msg-meta">Вы · тестовый сценарий</div><p>Покажи результат изменений и состояние проверки.</p></div></div>';body.append(proof);document.getElementById('heroTitle').textContent='Результат и доказательства';document.getElementById('ctxTask').textContent='Тестовый сценарий TEMPO';document.getElementById('ctxState').textContent='Локальный стенд';document.getElementById('chatTitle').textContent='Результат задачи';}''',css)
  # The fixture painter supplies the same report to old and new cards. Only
  # these cards change; field, geometry, core and other UI stay fixed.
  src.evaluate(DRAW);src.evaluate('''()=>{document.querySelector('#old .note')?.remove();document.getElementById('trace').style.display='none';document.getElementById('states').style.display='none';document.getElementById('new').style.display='none';document.getElementById('old').style.display='block';}''')
  src.screenshot(path=str(OUT/'workspace-before.png'));src.evaluate('''()=>{document.getElementById('old').style.display='none';document.getElementById('new').style.display='block';TempoFixture.redraw()}''');src.screenshot(path=str(OUT/'workspace.png'))
  report['renderer']=r['renderer'];report['image_delta']=image_metrics(OUT/'workspace-before.png',OUT/'workspace.png');report['errors']=errors;assert not errors,errors;assert report['image_delta']['pixels_different']>1000;browser.close()
 (OUT/'workspace-report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False));print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
