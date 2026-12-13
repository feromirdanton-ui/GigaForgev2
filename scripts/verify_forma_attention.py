"""Offline browser proof: real production light, reference shell (not Qt)."""
from pathlib import Path
import base64,json,shutil
from playwright.sync_api import sync_playwright
from PIL import Image,ImageDraw,ImageFont
from verify_reference_field import HOST,REFERENCE,SETUP_SOURCE,HOST_STOP,image_metrics
from verify_aurea_composition import PROOF,STYLE,CORE
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/jubilee/verification/forma';OUT.mkdir(parents=True,exist_ok=True)

def main():
 report={'scope':'Chromium Canvas, production field in source HTML shell; not Qt','cases':{},'errors':[]}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  src,host=[browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1) for _ in range(2)]
  for pg,path in [(src,REFERENCE),(host,HOST)]:
   pg.on('pageerror',lambda e:report['errors'].append(str(e)))
   html=path.read_text(encoding='utf-8')
   if path==HOST:
    for js in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
     html=html.replace(f'<script src="{js}"></script>','<script>'+ (HOST.parent/js).read_text()+'</script>',1)
   pg.set_content(html,wait_until='load');pg.evaluate(HOST_STOP)
  src.add_script_tag(content=(HOST.parent/'composition.js').read_text());src.evaluate(PROOF,{'aurea':True,'css':STYLE})
  payload=src.evaluate(SETUP_SOURCE,'canvas');payload.update(semanticEnabled=True,compositionEnabled=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},activeAgents=[1])
  payload['settings'].update(profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125,quality='balanced',adaptive='off',frameBudget=0)
  src.evaluate(CORE)
  def screen(name, report_value):
   light=OUT/f'{name}-field.png';host.screenshot(path=str(light),omit_background=True)
   src.evaluate('''data=>{document.getElementById('proof-field')?.remove();const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(light.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete")
   src.screenshot(path=str(OUT/f'{name}.png'));report['cases'][name]=report_value
   print(name,report_value.get('attention'),flush=True)
  for name,extra,expected in [('aurea',{'smartComposition':False},None),('observe',{'smartComposition':True},'observe'),('read',{'smartComposition':True,'reading':True},'read'),('compose',{'smartComposition':True,'typing':True},'compose')]:
   p={**payload,**extra};host.evaluate('p=>GFPhotonicHost.update(p)',p);r=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert r['ok'],r
   assert (r['attention']['mode'] if r['attention'] else None)==expected
   screen(name,r)
  p={**payload,'smartComposition':True};host.evaluate('p=>GFPhotonicHost.update(p)',p);a=host.evaluate('()=>GFPhotonicHost.capture(1.85)');
  host.evaluate('p=>GFPhotonicHost.update(p)',{**p,'reading':True});steps=[]
  for dt in [.025,.225,.5,.75]:
   v=host.evaluate('dt=>GFPhotonicHost.step(dt)',dt);steps.append(v);assert v['geometryBuilds']==a['geometryBuilds'];assert v['ok']
  assert all(x['composition']['hero']>y['composition']['hero'] for x,y in zip([a]+steps,steps))
  assert steps[-1]['composition']['chat']>a['composition']['chat']
  assert steps[-1]['semantic']['transport']!=a['semantic']['transport']
  report['transition']={'initial':a,'steps':steps}
  report['image_delta']={x:image_metrics(OUT/'observe-field.png',OUT/f'{x}-field.png') for x in ['aurea','read','compose']}
  assert all(v['mae_rgb_0_255']>.1 for v in report['image_delta'].values())
  browser.close()
 assert not report['errors'],report['errors'];(OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 names=[('aurea','AUREA / previous composition'),('observe','FORMA / observing agents'),('read','FORMA / reading'),('compose','FORMA / composing')]
 w,h=1008,630;g=18;head=64;label=38
 sheet=Image.new('RGB',(2*w+3*g,2*(h+label)+head+3*g),'#07101b');d=ImageDraw.Draw(sheet);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',23);small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',17)
 d.text((g,12),'FORMA / Adaptive Atelier',font=font,fill='#edf9fa');d.text((g,40),'Same task, geometry, optics and phase · Chromium Canvas production field · not a Qt screenshot',font=small,fill='#9ab9c5')
 for i,(name,title) in enumerate(names):
  x=g+(i%2)*(w+g);y=head+g+(i//2)*(h+label+g);d.text((x,y),title,font=small,fill='#d4e4eb');sheet.paste(Image.open(OUT/f'{name}.png').convert('RGB').resize((w,h),Image.Resampling.LANCZOS),(x,y+label))
 sheet.save(OUT/'comparison.png');print('PASS: optical separation, transition without geometry rebuild, continuous transport',flush=True)
if __name__=='__main__':main()
