"""MATERIA visual proof: shared production JS, source HTML shell; not a Qt screenshot."""
from pathlib import Path
import json, shutil
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from verify_reference_field import HOST, REFERENCE, SETUP_SOURCE, HOST_STOP, image_metrics
from verify_aurea_composition import PROOF, STYLE, CORE
from verify_anima_anatomy import NEW_CORE, JS as ANATOMY, LOGO
from verify_tempo_sequence import HTML, DRAW, JS as TEMPO
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/jubilee/verification/materia';OUT.mkdir(parents=True,exist_ok=True)
MODEL=(HOST.parent/'materia.js').read_text().replace('.pragma library','',1)
INJECT='window.MateriaProof=(function(){'+MODEL+';return {surface,control,typeSize,pageRole,materials};})();'
APPLY=r'''()=>{
const M=MateriaProof,rgba=c=>`rgba(${c.slice(0,3).map(v=>Math.round(v*255)).join(',')},${c[3]})`;
let css='';for(const [sel,role,focus] of [['.hero','overview',0],['.chat','chat',1],['.composer','composer',0],['.orchestration','graph',0],['.context','context',0],['.sidebar','navigation',0]]){
const m=M.surface(role,focus);css+=`${sel}{background:linear-gradient(180deg,${rgba(m.top)},${rgba(m.middle)} 30%,${rgba(m.bottom)})!important;border-color:${rgba(m.edge)}!important;box-shadow:inset 0 1px 0 ${rgba(m.highlight)},inset 0 -2px 0 ${rgba(m.shade)}!important;backdrop-filter:none!important;}`;
}
css+=`.hero-copy h1{font-size:${M.typeSize('title',1,innerWidth<1280)}px!important;letter-spacing:-.35px!important;line-height:1.13!important}.hero-copy .eyebrow{font-size:${M.typeSize('eyebrow',1,false)}px!important;letter-spacing:1px!important}.chat-scroll .bubble p{font-size:13px!important;line-height:1.32!important}#prompt{font-size:14px!important;background:#081822!important;border:1px solid #557c87!important;border-radius:10px!important}#prompt:focus{outline:2px solid #b8ebfa;outline-offset:-2px}#tempo-proof{line-height:1.5!important}.graph-tabs button{font-size:11px!important;border-radius:8px!important;}`;
const style=document.createElement('style');style.textContent=css;document.head.append(style);
for(const el of document.querySelectorAll('.graph-tabs button')){const selected=el.classList.contains('active'),m=M.control('graph',selected,false,false,false,true);el.style.setProperty('background',`linear-gradient(${rgba(m.top)},${rgba(m.bottom)})`,'important');el.style.setProperty('border',`1px solid ${rgba(m.edge)}`,'important');el.style.boxShadow=`inset 0 1px 0 ${rgba(m.ridge)}`;}
}'''
ATLAS=r'''()=>{const M=MateriaProof,rgba=c=>`rgba(${c.slice(0,3).map(v=>Math.round(v*255)).join(',')},${c[3]})`;
const names={navigation:'Навигация',neutral:'Нейтральное',chat:'Чтение',composer:'Ввод',graph:'Граф',context:'Контекст',files:'Файлы',research:'Исследование',agents:'Агенты',monitoring:'Мониторинг',orchestration:'Оркестрация',overview:'Обзор',settings:'Настройки'};
for(const role of Object.keys(M.materials)){let m=M.surface(role,role==='chat'?1:0),el=document.createElement('article');el.style.background=`linear-gradient(${rgba(m.top)},${rgba(m.middle)} 30%,${rgba(m.bottom)})`;el.style.borderColor=rgba(m.edge);el.style.boxShadow=`inset 0 1px 0 ${rgba(m.highlight)},inset 0 -2px 0 ${rgba(m.shade)}`;el.innerHTML=`<div class="small">${role.toUpperCase()}</div><h2>${names[role]}</h2><p>Основной текст · спокойная поверхность</p><div class="small">Вторичная информация</div>`;document.querySelector('#materials').append(el);}
for(const [label,s,f,h,p,e] of [['Обычный',false,false,false,false,true],['Наведение',false,false,true,false,true],['Выбранный',true,false,false,false,true],['Фокус',false,true,false,false,true],['Нажатие',true,false,true,true,true],['Недоступен',false,false,false,false,false]]){let m=M.control('composer',s,f,h,p,e),el=document.createElement('div');el.className='control';el.textContent=label;el.style.background=`linear-gradient(${rgba(m.top)},${rgba(m.bottom)})`;el.style.border=`${m.border}px solid ${rgba(m.edge)}`;el.style.boxShadow=`inset 0 1px 0 ${rgba(m.ridge)}`;document.querySelector('#controls').append(el);}}
'''

def main():
 errors=[];report={'scope':'Chromium proxy; production light, ANIMA, TEMPO and MATERIA JS; HTML layout, demo data, not Qt.'}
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
  import base64
  light=OUT/'field.png';host.screenshot(path=str(light),omit_background=True)
  src.evaluate('''data=>{const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(light.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete")
  src.evaluate(CORE);src.add_script_tag(content="window.AnimaProof=(function(){"+ANATOMY+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE.replace("'research','exploring'","'verification','verifying'").replace('[.643,.549,1]','[.537,.910,1]'),LOGO)
  src.add_script_tag(content=TEMPO);css=HTML.split('<style>',1)[1].split('</style>',1)[0]
  src.evaluate('''css=>{const style=document.createElement('style');style.textContent='@scope (#tempo-proof) { '+css+' } #tempo-proof{font:13px system-ui;color:#e8f4fa;line-height:1.45} #tempo-proof .card{padding:9px} #tempo-proof .ribbon{padding:9px} #tempo-proof .value{font-size:14px} #tempo-proof .card-title{font-size:15px} #tempo-proof .file{font-size:11px} #tempo-proof .legend{font-size:11px} #tempo-proof .required{font-size:11px}';document.head.append(style);const proof=document.createElement('div');proof.id='tempo-proof';proof.innerHTML='<div style="font-size:10px;letter-spacing:1px;color:#91aab8;margin-bottom:8px">ТЕСТОВЫЙ ОТЧЁТ · НЕ LIVE RUNTIME</div><div id=old></div><div id=new></div><div id=trace></div><div id=states></div>';const body=document.getElementById('chatScroll');body.innerHTML='<div class="message user"><div class="bubble" style="width:100%"><div class="msg-meta">Вы · тестовый сценарий</div><p>Покажи результат изменений и состояние проверки.</p></div></div>';body.append(proof);document.getElementById('heroTitle').textContent='Результат и доказательства';document.getElementById('ctxTask').textContent='Тестовый сценарий';document.getElementById('ctxState').textContent='Локальный стенд';document.getElementById('chatTitle').textContent='Результат задачи';}''',css)
  src.evaluate(DRAW);src.evaluate('''()=>{for(const id of ['old','trace','states'])document.getElementById(id).style.display='none';TempoFixture.redraw()}''')
  src.screenshot(path=str(OUT/'before.png'));src.add_script_tag(content=INJECT);src.evaluate(APPLY);src.screenshot(path=str(OUT/'workspace.png'))
  report['renderer']=r['renderer'];report['image_delta']=image_metrics(OUT/'before.png',OUT/'workspace.png');assert report['image_delta']['pixels_different']>1000
  page=browser.new_page(viewport={'width':1200,'height':1000},device_scale_factor=1);page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content('''<!doctype html><meta charset=utf-8><style>*{box-sizing:border-box}body{background:#07111b;color:#e8f4fa;font:14px system-ui;margin:0;padding:36px}h1{font-size:30px;font-weight:650;margin:9px 0}h2{font-size:17px;margin:9px 0}p{color:#b6cbd5;line-height:1.4;margin:0 0 10px}.small{color:#91aab8;font-size:11px;letter-spacing:.6px}#materials{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:12px;margin:25px 0}article{border:1px solid;border-radius:16px;padding:17px}#controls{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:8px}.control{padding:12px;text-align:center;border-radius:9px;font-weight:600}@media(max-width:720px){body{padding:16px}#materials{grid-template-columns:repeat(2,minmax(0,1fr))}#controls{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:420px){#materials{grid-template-columns:1fr}}</style><div class=small>GIGAFORGE JUBILEE / OPTICAL ATELIER</div><h1>MATERIA · Атлас материалов</h1><p>Цвет и глубина по назначению поверхности, независимо от состояния задачи.</p><div id=materials></div><h2>Тактильность управления</h2><div id=controls></div><p style="margin-top:24px" class=small>Параметры из production JS · браузерный стенд, не Qt</p>''');page.add_script_tag(content=INJECT);page.evaluate(ATLAS);page.screenshot(path=str(OUT/'atlas.png'),full_page=True)
  report['responsive']=[]
  for w in [320,480,720,1200]:
   page.set_viewport_size({'width':w,'height':900});dims=page.evaluate('()=>({width:innerWidth,scrollWidth:document.documentElement.scrollWidth})');assert dims['width']==dims['scrollWidth'],dims;report['responsive'].append(dims)
  browser.close()
 report['errors']=errors;assert not errors,errors
 (OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 a,b=[Image.open(OUT/n).convert('RGB') for n in ('before.png','workspace.png')];sheet=Image.new('RGB',(a.width*2+66,a.height+100),'#07111b');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',23)
 d.text((22,15),'TEMPO / previous material',font=font,fill='#e8f4fa');d.text((a.width+44,15),'MATERIA / optical hierarchy',font=font,fill='#e8f4fa');d.text((22,49),'Same light field and phase · HTML proof, not Qt',font=font,fill='#91aab8');sheet.paste(a,(22,78));sheet.paste(b,(a.width+44,78));sheet.save(OUT/'comparison.png');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
