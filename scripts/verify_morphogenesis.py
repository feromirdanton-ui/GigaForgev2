"""Offline production Canvas verification with synthetic workspace rectangles; not Qt."""
from pathlib import Path
import copy,json,shutil
from PIL import Image,ImageDraw,ImageFont
from playwright.sync_api import sync_playwright
from verify_reference_field import HOST,REFERENCE,SETUP_SOURCE,HOST_STOP
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'docs/jubilee/verification/morphos';OUT.mkdir(parents=True,exist_ok=True)
W,H=1100,720
STATE='''()=>({routes:routes.map(r=>({seed:r.seed,edge:!!r.edge,retired:!!r.retired,gain:r.morphGain??1,base:r.base,points:r.points})),mask:masks.map(({x,y,w,h,pad})=>({x,y,w,h,pad})),phase:simTime})'''
def main():
 errors=[];report={'scope':'Production Canvas renderer with geometry fixtures, not Qt.','cases':[],'errors':errors}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  src,host=[browser.new_page(viewport={'width':W,'height':H},device_scale_factor=1) for _ in range(2)]
  for pg,path in [(src,REFERENCE),(host,HOST)]:
   pg.on('pageerror',lambda e:errors.append(str(e)));html=path.read_text()
   if path==HOST:
    for name in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
     html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text()+'</script>',1)
   pg.set_content(html,wait_until='load');pg.evaluate(HOST_STOP)
  payload=src.evaluate(SETUP_SOURCE,'canvas')
  payload.update(spatialMorph=True,semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},state=2,activeAgents=[1])
  payload['settings'].update(quality='eco',adaptive='off',frameBudget=0,profile='living',intensity=94,flowWidth=134,curvature=108)
  payload['rects']['workspace']={'x':235,'y':70,'w':615,'h':610}
  target=copy.deepcopy(payload);target['view']='files';r=target['rects'];r['workspace']={'x':260,'y':70,'w':820,'h':610};r['sidebar']={'x':12,'y':70,'w':232,'h':610};r['hero']={'x':260,'y':70,'w':820,'h':100};r['composer']={'x':260,'y':600,'w':820,'h':80};r.pop('heroCore',None)
  for k in list(r):
   if k in ('context','chat','orchestration','graphArea','graphCore') or k.startswith('node'):r.pop(k)
  target['activeAgents']=[];target['masks']=[{'x':272,'y':84,'w':770,'h':70,'pad':0},{'x':273,'y':190,'w':795,'h':400,'pad':0},{'x':273,'y':617,'w':790,'h':50,'pad':0},{'x':25,'y':87,'w':207,'h':580,'pad':0}]
  def upd(p):host.evaluate('p=>GFPhotonicHost.update(p)',p)
  def step(dt):
   v=host.evaluate('dt=>GFPhotonicHost.step(dt)',dt);assert v['ok'],v;return v
  def geom():return host.evaluate(STATE)
  def by(s,seed):return next(r for r in s['routes'] if r['seed']==seed)
  def screen(name,p,v):
   f=OUT/(name+'-field.png');host.screenshot(path=str(f),omit_background=True)
   canvas=Image.new('RGBA',(W,H),'#07111d');d=ImageDraw.Draw(canvas);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',14)
   d.text((18,18),'MORPHOS  /  '+p['view'].upper()+'  ·  geometry fixture',font=font,fill='#c5dbe6')
   for name_,rect in p['rects'].items():
    if name_ in ('workspace','heroCore','graphArea','graphCore') or name_.startswith('node'):continue
    x,y,w,h=[rect[k] for k in ('x','y','w','h')];d.rounded_rectangle((x,y,x+w,y+h),radius=10,fill='#122332',outline='#344d5c',width=1);d.text((x+10,y+9),name_.upper(),font=font,fill='#89a8b8')
   if p['view']=='files':
    d.rounded_rectangle((273,190,1068,590),radius=10,fill='#101e2b',outline='#344d5c');d.text((288,207),'FILES / PROTECTED READING SURFACE',font=font,fill='#89a8b8')
    for i in range(10):d.line((288,248+i*28,650+(i%3)*80,248+i*28),fill='#2c4252',width=2)
   canvas.alpha_composite(Image.open(f).convert('RGBA'));canvas.convert('RGB').save(OUT/(name+'.png'))
   report['cases'].append({'name':name,'phase':v['phase'],'morph':v['morph'],'routes':v['routes'],'renderer':v['renderer']})
  upd(payload);initial=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert initial['ok'];old=geom();screen('00-forge',payload,initial)
  upd(target);start=step(0);first=geom();assert by(old,201)['base']==by(first,201)['base'];assert not any(r['edge'] for r in first['routes']);assert first['mask']==target['masks'];assert start['morph']['active']>0;assert first['phase']==old['phase'];screen('01-target-start',target,start)
  elapsed=0
  for i,dt in enumerate([.08,.12,.15,.22,.30],2):
   v=step(dt);elapsed+=dt;screen(f'{i:02d}-after-{elapsed:.2f}',target,v);assert v['geometryBuilds']==start['geometryBuilds'];assert v['phase']>start['phase']
  final=geom();assert v['morph']['active']==0 and v['morph']['retiring']==0
  direct=host.evaluate('t=>GFPhotonicHost.capture(t)',final['phase']);exact=geom();assert [(r['seed'],r['base'],r['points']) for r in final['routes']]==[(r['seed'],r['base'],r['points']) for r in exact['routes']]
  upd(payload);step(.12);mid=geom();moved=copy.deepcopy(payload);moved['rects']['workspace']['x']+=75;moved['rects']['workspace']['w']-=50;upd(moved);v=step(0);assert by(mid,201)['base']==by(geom(),201)['base'];assert v['morph']['active']>0
  # A scrolling reading mask must not restart a live spatial morph.
  masked=copy.deepcopy(moved);masked['masks'].append({'x':290,'y':210,'w':30,'h':30,'pad':0});before=geom();builds=v['geometryBuilds'];upd(masked);v=step(0);assert v['geometryBuilds']==builds;assert by(before,201)['base']==by(geom(),201)['base'];assert geom()['mask']==masked['masks'];moved=masked
  moved['motion']=False;upd(moved);v=step(.02);assert v['morph']['active']==0;assert not any(r['retired'] for r in geom()['routes'])
  report.update(exact_final_geometry=True,mask_immediate=True,mask_only_no_geometry_rebuild=True,no_stale_agent_edges=True,interrupted_transition_continuous=True,reduced_motion=True)
  browser.close()
 assert not errors,errors
 (OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 frames=[Image.open(OUT/(r['name']+'.png')).convert('RGB') for r in report['cases']];frames[0].save(OUT/'motion.gif',save_all=True,append_images=frames[1:],duration=[650,110,120,150,220,300,850],loop=0)
 tw,th=550,360;sheet=Image.new('RGB',(tw*2+36,th*2+120),'#07111b');d=ImageDraw.Draw(sheet);f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',17);d.text((12,10),'MORPHOS / spatial continuity · production Canvas · not Qt',font=f,fill='#e8f4fa')
 for n,i in enumerate([0,1,3,6]):
  x=12+(n%2)*(tw+12);y=42+(n//2)*(th+34);d.text((x,y),report['cases'][i]['name'],font=f,fill='#9fbac8');sheet.paste(frames[i].resize((tw,th),Image.Resampling.LANCZOS),(x,y+24))
 sheet.save(OUT/'comparison.png');print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':main()
