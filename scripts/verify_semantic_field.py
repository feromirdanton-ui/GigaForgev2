"""Offline visual/runtime replay of the production semantic host, not a mock renderer."""
from pathlib import Path
import argparse, json, shutil
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from verify_reference_field import HOST, REFERENCE, SETUP_SOURCE, SOURCE_CAPTURE, HOST_STOP, image_metrics

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/jubilee/verification/semantic'
# Each fixture follows the shapes emitted by ChatSession / goal trace projection.
def cmd(mode, kind):return {'kind':'command','data':{'role':'user','task_mode':mode,'task_kind':kind}}
def step(event, **kwargs):return {'kind':'step','data':{'event':event,**kwargs}}
CASES=[
 ('dialogue','Dialogue', [cmd('chat','answer'),{'kind':'thought','data':{}}], 'thinking'),
 ('research','Research', [cmd('agent','analysis'),step('agent.action',action='web_search',action_type='tool')], 'exploring'),
 ('code','Code', [cmd('agent','code'),step('agent.action',action='edit_file',action_type='file_edit')], 'executing'),
 ('creation','Creation', [cmd('goal','artifact'),step('agent.action',action='write_file',action_type='file_edit')], 'executing'),
 ('document','Document', [cmd('agent','document'),step('agent.action',action='write_file',action_type='file_edit')], 'executing'),
 ('orchestration','Orchestration', [cmd('goal','mixed'),step('subagents.spawn',count=2),step('subagent.start',name='researcher',spawn_index=1),step('subagent.start',name='reviewer',spawn_index=2)], 'executing'),
 ('verification','Verification', [cmd('goal','code'),step('goal.verify_start')], 'verifying'),
 ('complete','Complete', [cmd('agent','code'),{'kind':'say','text':'Done','data':{}}], 'completed'),
]
STATE={'dormant':0,'awake':0,'thinking':1,'exploring':2,'executing':3,'verifying':4,'completed':5,'attention':6}

def main():
 p=argparse.ArgumentParser();p.add_argument('--renderer',choices=['canvas','auto'],default='canvas');p.add_argument('--width',type=int,default=960);p.add_argument('--height',type=int,default=740);p.add_argument('--out',type=Path,default=OUT);args=p.parse_args();out=args.out/args.renderer;out.mkdir(parents=True,exist_ok=True)
 report={'renderer':args.renderer,'viewport':[args.width,args.height],'cases':{},'errors':[]}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--allow-file-access-from-files'])
  def page(path):
   pg=browser.new_page(viewport={'width':args.width,'height':args.height},device_scale_factor=1)
   pg.on('pageerror',lambda e:report['errors'].append(str(e)))
   html=path.read_text(encoding='utf-8')
   if path==HOST:
    for name in ('composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js'):
     html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text(encoding='utf-8')+'</script>',1)
   pg.set_content(html,wait_until='load');pg.wait_for_function('typeof QuantumGPU !== "undefined"');return pg
  src=page(REFERENCE);host=page(HOST);host.wait_for_function('!!window.GFPhotonicHost');host.evaluate(HOST_STOP)
  fixture=src.evaluate(SETUP_SOURCE,args.renderer);src.evaluate(SOURCE_CAPTURE,1.85);src.screenshot(path=str(out/'reference-full.png'))
  # A separate UI-only image, useful for comparing the light overlay on the
  # exact same layout. This is the HTML reference shell, not a Qt screenshot.
  src.evaluate("()=>{for(const e of document.querySelectorAll('#field,#gpuField'))e.style.visibility='hidden'}");src.screenshot(path=str(out/'reference-ui-only.png'))
  fixture['settings'].update(profile='immersive',palette='aurora',flowWidth=140,quality='balanced',adaptive='off',frameBudget=0,choreography=True,stateReactive=True)
  fixture['semanticEnabled']=True
  payloads={}
  for name,label,rows,expected in CASES:
   data=host.evaluate('([rows,running])=>classify(rows,{running,connected:true,mode:"agent",status:running?"running":"completed"})',[rows,name!='complete']);assert data['phase']==expected,(name,data)
   assert data['activity']==(name if name!='complete' else 'neutral'),(name,data)
   payload={**fixture,'state':STATE[data['phase']],'semantic':data,'activeAgents':[1,3] if name=='orchestration' else []};payloads[name]=payload
   host.evaluate('p=>GFPhotonicHost.update(p)',payload)
   r=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert r['ok'] and r['semantic'],r
   if args.renderer=='auto':assert 'WebGL2' in r['renderer'],r
   host.screenshot(path=str(out/f'{name}.png'),omit_background=True)
   report['cases'][name]={'classification':data,'render':r};print(name,r['renderer'],r['semantic']['tint'],r['semantic']['width'],flush=True)
  # Same phase, different types: prove these are genuinely distinct pixels.
  for a,b in [('code','creation'),('code','document'),('code','orchestration'),('research','verification')]:
   metric=image_metrics(out/f'{a}.png',out/f'{b}.png');assert metric['mae_rgb_0_255']>.1,(a,b,metric);report.setdefault('differences',{})[a+'-'+b]=metric
  host.evaluate('p=>GFPhotonicHost.update(p)',payloads['code']);initial=host.evaluate('()=>GFPhotonicHost.capture(120)')
  host.evaluate('p=>GFPhotonicHost.update(p)',payloads['verification']);early=host.evaluate('()=>GFPhotonicHost.step(.025)');mid=host.evaluate('()=>GFPhotonicHost.step(.30)');end=host.evaluate('()=>GFPhotonicHost.step(1.5)')
  for r in [early,mid,end]:assert r['ok'] and r['geometryBuilds']==initial['geometryBuilds'] and r['routes']==initial['routes'],r
  assert abs(early['semantic']['transport']-initial['semantic']['transport'])<.5,(initial,early)
  assert initial['semantic']['choreo']['dir']>0 and early['semantic']['choreo']['dir']>0 and end['semantic']['choreo']['dir']<-.99
  assert 0<early['semantic']['phaseWeights'][4]<.2 and end['semantic']['phaseWeights'][4]>.99
  assert early['semantic']['tint']!=initial['semantic']['tint'] and early['semantic']['tint']!=end['semantic']['tint']
  assert end['semantic']['transport']<mid['semantic']['transport']
  paused={**payloads['verification'],'motion':False};host.evaluate('p=>GFPhotonicHost.update(p)',paused);stop=host.evaluate('()=>GFPhotonicHost.step(.5)');assert stop['phase']==end['phase'] and stop['semantic']['transport']==end['semantic']['transport']
  report['transition']={'initial':initial,'early':early,'mid':mid,'end':end,'paused':stop}
  browser.close()
 assert not report['errors'],report['errors'];(out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 print('PASS: semantic classification, distinct rendered fields, phase reversal, route crossfade, pause',flush=True)
 # Compose a static contact sheet using actual browser capture pixels.
 font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';bold='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
 tilew=640;tileh=round(tilew*args.height/args.width);gap=22;header=126;labelh=76
 sheet=Image.new('RGB',(2*tilew+3*gap,header+4*(tileh+labelh+gap)+gap),(8,15,26));draw=ImageDraw.Draw(sheet)
 draw.text((gap,24),'NOESIS / SEMANTIC PHOTONICS',font=ImageFont.truetype(bold,32),fill=(234,247,255));draw.text((gap,75),f'{report["cases"]["code"]["render"]["renderer"]}  /  same geometry  /  t = 1.85  /  captured light layers',font=ImageFont.truetype(font,18),fill=(153,181,203))
 for i,(name,label,rows,expected) in enumerate(CASES):
  x=gap+(i%2)*(tilew+gap);y=header+(i//2)*(tileh+labelh+gap)
  im=Image.open(out/f'{name}.png').convert('RGBA');bg=Image.new('RGBA',im.size,(3,11,20,255));bg.alpha_composite(im);bg=bg.convert('RGB').resize((tilew,tileh),Image.Resampling.LANCZOS);sheet.paste(bg,(x,y+labelh));draw.rectangle((x,y+labelh,x+tilew-1,y+labelh+tileh-1),outline=(39,63,82),width=1)
  r=report['cases'][name]['render']['semantic'];draw.text((x,y+5),f'{i+1:02}  {label.upper()}',font=ImageFont.truetype(bold,22),fill=r['tint']);draw.text((x,y+38),f'{expected}  |  flow {r["choreo"]["flow"]:.2f}  |  warp {r["choreo"]["warp"]:.2f}  |  width {r["width"]:.2f}',font=ImageFont.truetype(font,15),fill=(154,181,200))
 sheet.save(out/'semantic-atlas.png')
if __name__=='__main__':main()
