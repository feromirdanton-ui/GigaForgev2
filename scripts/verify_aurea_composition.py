"""Chromium composition proof: source HTML shell + production field + source core. Not Qt."""
from pathlib import Path
import base64, json, shutil
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont
from verify_reference_field import HOST, REFERENCE, SETUP_SOURCE, HOST_STOP
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/jubilee/verification/aurea'; OUT.mkdir(parents=True,exist_ok=True)
STYLE='''
.shell{gap:var(--au-gap)!important;padding:0 var(--au-gap) var(--au-gap)!important;}
.workspace,.mainarea{gap:var(--au-gap)!important;}
.hero{padding:10px var(--au-inset)!important;background:linear-gradient(115deg,#0b192add,#0a152555 58%,#081423cc)!important;border-color:#41637599!important;}
.hero .hero-top{gap:var(--au-hero-gap)!important;grid-template-columns:var(--au-copy) var(--au-core) minmax(0,1fr)!important;}
.hero-copy{max-width:none!important;padding:0!important;align-self:center!important;}
.hero-copy h1{font-size:var(--au-title)!important;line-height:1.04!important;letter-spacing:-.04em!important;}
.hero-copy .micro{max-width:100%;margin-top:7px;}
.hero-state{width:var(--au-state)!important;min-width:0!important;}.core-anchor{height:min(100%,99px)!important;align-self:center!important;}.core-label{margin-bottom:3px!important;}
.sidebar,.context,.chat,.orchestration,.composer{border-color:#4c718070!important;box-shadow:inset 0 1px 0 #b5fff910,0 12px 30px #0005!important;backdrop-filter:none!important;}
.sidebar,.context{background:linear-gradient(150deg,#0a1828ed,#07111eea)!important;}
.chat{background:linear-gradient(150deg,#122634c4,#0c1928d7 30%,#07111eed)!important;}
.orchestration{background:linear-gradient(150deg,#112333bf,#0a1728d9)!important;}
.composer{background:linear-gradient(115deg,#102c38e8,#0b172aee)!important;border-color:#518b8d99!important;}
.chat-scroll{padding-left:var(--au-inset)!important;padding-right:var(--au-inset)!important;}
.context{padding:var(--au-gap)!important;}.graph-node{box-shadow:inset 0 1px 0 #c5efff12!important;}
'''
PROOF=r'''({aurea,css})=>{
 if(!aurea)return null;
 const r=rhythm(innerWidth,1);const st=document.createElement('style');st.textContent=css;document.head.append(st);
 shell.style.setProperty('--au-gap',r.gap+'px');shell.style.setProperty('--au-inset',r.inset+'px');
 const hero=$('hero').getBoundingClientRect(),p=heroPlan(hero.width-2*r.inset,1,1);
 for(const [key,val] of Object.entries({copy:p.copy,core:p.core,state:p.state,title:p.titleSize,'hero-gap':p.gap}))shell.style.setProperty('--au-'+key,val+'px');
 if(!p.showState){$('heroState').style.display='none';}
 const a=$('graphArea').getBoundingClientRect(),nodes=[...document.querySelectorAll('.graph-node')],g=graphPlan(a.width,a.height,nodes.length,1);
 nodes.forEach((el,i)=>{const pt=g.positions[i];if(!pt)return;el.style.left=pt[0]+'px';el.style.top=pt[1]+'px';el.style.width=g.nodeWidth+'px';el.style.height=g.nodeHeight+'px';el.style.minHeight='0px';el.style.padding='3px 6px';});
 const gc=$('graphCore');gc.style.width=g.coreSize+'px';gc.style.height=g.coreSize+'px';gc.style.top='50%';
 return {rhythm:r,hero:p,graph:g};
}'''
CORE=r'''()=>{
 ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);const q=qualities[cfg.quality];
 for(const o of orbs)livingCore(o,1.85,q,.85);
 $('gpuField').style.display='none';
}'''
def main():
 report={'scope':'Chromium proxy; production light layer, source HTML shell and source core, not Qt','cases':{},'errors':[]}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  for w,h in [(1440,900),(1120,760)]:
   for enabled in ([False,True] if w==1440 else [True]):
    name=f'{w}-'+('aurea' if enabled else 'noesis'); print(name,flush=True)
    pages=[]
    for path in [REFERENCE,HOST]:
     pg=browser.new_page(viewport={'width':w,'height':h},device_scale_factor=1);pages.append(pg);pg.on('pageerror',lambda e:report['errors'].append(str(e)))
     html=path.read_text(encoding='utf-8')
     if path==HOST:
      for js in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
       html=html.replace(f'<script src="{js}"></script>','<script>'+ (HOST.parent/js).read_text()+'</script>',1)
     pg.set_content(html,wait_until='load')
    src,host=pages; src.evaluate(HOST_STOP);host.evaluate(HOST_STOP)
    src.add_script_tag(content=(HOST.parent/'composition.js').read_text()); plan=src.evaluate(PROOF,{'aurea':enabled,'css':STYLE})
    payload=src.evaluate(SETUP_SOURCE,'canvas');payload.update(semanticEnabled=True,compositionEnabled=enabled,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},activeAgents=[1])
    payload['settings'].update(profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125,quality='balanced',adaptive='off',frameBudget=0)
    host.evaluate('p=>GFPhotonicHost.update(p)',payload); result=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert result['ok'],result
    light=OUT/f'{name}-field.png';host.screenshot(path=str(light),omit_background=True)
    src.evaluate(CORE);src.evaluate('''data=>{const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(light.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete")
    src.screenshot(path=str(OUT/f'{name}.png'));report['cases'][name]={'plan':plan,'render':result,'geometry':payload['rects']}
    if enabled:
     assert result['composition']['chat']<result['composition']['hero'] and result['composition']['edge1']>result['composition']['edge0']
     payload['typing']=True;host.evaluate('p=>GFPhotonicHost.update(p)',payload);focus=host.evaluate('()=>GFPhotonicHost.step(.4)');assert focus['geometryBuilds']==result['geometryBuilds'];assert focus['composition']['chat']<result['composition']['chat'];report['cases'][name]['typing']=focus
    for pg in pages:pg.close()
  browser.close()
 assert not report['errors'],report['errors'];(OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 im1=Image.open(OUT/'1440-noesis.png').convert('RGB');im2=Image.open(OUT/'1440-aurea.png').convert('RGB');g=22;header=88
 sheet=Image.new('RGB',(im1.width*2+g*3,im1.height+header+g),(7,13,22));d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',25)
 d.text((g,12),'NOESIS / source shell + production light',font=font,fill='#deedf2');d.text((im1.width+g*2,12),'AUREA / spatial hierarchy + production light',font=font,fill='#deedf2');d.text((g,48),'Chromium composition proof / identical phase and optics / not a Qt screenshot',font=font,fill='#96b0bd');sheet.paste(im1,(g,header));sheet.paste(im2,(im1.width+2*g,header));sheet.save(OUT/'comparison.png')
 print('PASS composition geometry, live gain hierarchy, typing focus, browser captures',flush=True)
if __name__=='__main__':main()
