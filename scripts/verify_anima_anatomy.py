"""Offline screenshots of production ANIMA Canvas painter, not Qt screenshots."""
from pathlib import Path
import base64, json, shutil
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont
from verify_reference_field import HOST, REFERENCE, SETUP_SOURCE, HOST_STOP, image_metrics
from verify_aurea_composition import PROOF, STYLE, CORE
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'docs/jubilee/verification/anima';OUT.mkdir(parents=True,exist_ok=True)
JS=(HOST.parent/'anatomy.js').read_text(encoding='utf-8')
LOGO='data:image/png;base64,'+base64.b64encode((ROOT/'gigaforge/assets/gigaforge-mark.png').read_bytes()).decode()
ATLAS='''<!doctype html><meta charset=utf-8><style>
*{box-sizing:border-box}body{margin:0;background:#07101b;color:#e5edf5;font:15px system-ui,sans-serif;padding:32px 38px}h1{font-size:30px;font-weight:550;letter-spacing:1px;margin:0 0 6px}p{color:#99b0c1;margin:0 0 22px;font-size:13px}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}.card{border:1px solid #263d4d;background:linear-gradient(150deg,#112331,#091522 72%);border-radius:16px;display:flex;align-items:center;flex-direction:column;padding:10px 12px 14px;min-height:196px}.card canvas{width:142px;height:142px}.card b{font-size:14px;font-weight:600;letter-spacing:.3px}.card span{font-size:11px;color:#99b0c1;margin-top:3px}.roles{display:grid;grid-template-columns:repeat(7,1fr);gap:9px;margin:9px 0 16px}.role{display:flex;gap:8px;align-items:center;border:1px solid #314858;border-radius:12px;padding:8px;font-size:12px;background:#0c1a28}.role canvas{width:25px;height:25px}.states{display:flex;gap:20px;align-items:center;color:#b1c7d3;font-size:12px}.states div{display:flex;align-items:center;gap:6px}.states canvas{width:16px;height:16px}h2{font-size:16px;font-weight:550;letter-spacing:.6px;margin:22px 0 5px}footer{margin-top:16px;color:#839dac;font-size:11px}
</style><h1>ANIMA / Sculpted Intelligence</h1><p>Production Canvas geometry · equal phase, different semantic profiles · separate role and status</p><div class=grid></div><h2>Agent anatomy · stable role signatures</h2><div class=roles></div><div class=states></div><footer>Browser painter proof · no Qt screenshot · illustrative catalog states, not live activity</footer>'''
ATLAS_DRAW=r'''async logo=>{
 const im=new Image();im.src=logo;await im.decode();
 const cases=[['neutral','awake','#33efd0','#75a5ff',.14,'Equilibrium','resting'],['dialogue','thinking','#48efcf','#a68bff',.52,'Dialogue','soft convergence'],['research','exploring','#a48cff','#75a5ff',.68,'Research','expanded folds'],['code','executing','#36cfff','#33efd0',.72,'Code','compact alignment'],['creation','executing','#ed83eb','#a68bff',.72,'Creation','plastic interference'],['document','executing','#e6b9ff','#75a5ff',.65,'Document','ordered structure'],['orchestration','executing','#f7bf76','#33efd0',.78,'Orchestration','distributed structure'],['verification','verifying','#89e8ff','#75a5ff',.60,'Verification','counter-twist']];
 const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)/255);
 for(const c of cases){const card=document.createElement('div');card.className='card';const can=document.createElement('canvas');can.width=can.height=284;const ctx=can.getContext('2d');ctx.scale(2,2);drawCore(ctx,142,142,{phase:1.85,energy:c[4],shape:anatomyProfile(c[0],c[1]),accent:rgb(c[2]),secondary:rgb(c[3])});ctx.drawImage(im,142*.37,142*.37,142*.26,142*.26);card.append(can);let b=document.createElement('b');b.textContent=c[5];card.append(b);let s=document.createElement('span');s.textContent=c[6];card.append(s);document.querySelector('.grid').append(card);}
 for(const [name,label,group] of [['planner','Plan','core'],['coder','Build','core'],['reviewer','Review','core'],['retrieval','Discover','context'],['memory','Memory','context'],['subagents','Delegate','delegation'],['unknown','Runtime','subagent']]){const a=agentIdentity({name,group}),d=document.createElement('div');d.className='role';const c=document.createElement('canvas');c.width=c.height=50;const ctx=c.getContext('2d');ctx.scale(2,2);drawGlyph(ctx,25,25,a.kind,a.color);d.append(c,document.createTextNode(label));document.querySelector('.roles').append(d);}
 for(const [status,label,col] of [['idle','Idle','#a9bac8'],['active','Working','#3cb98f'],['done','Finished','#72e8a5'],['error','Error','#ff7189'],['no-result','No result','#a9bac8'],['unknown','Unknown','#a9bac8']]){const d=document.createElement('div'),c=document.createElement('canvas');c.width=c.height=32;const ctx=c.getContext('2d');ctx.scale(2,2);drawStatus(ctx,16,16,status,col);d.append(c,document.createTextNode(label));document.querySelector('.states').append(d);}
}'''
NEW_CORE=r'''async logo=>{
 const {drawCore,anatomyProfile,agentIdentity,drawGlyph}=window.AnimaProof;const im=new Image();im.src=logo;await im.decode();ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,W,H);
 for(const o of orbs){let sz=o.r/.43,cy=o.y,cx=o.x;if(o.main){const anchor=$('heroCore').getBoundingClientRect(),el=$('coreLabel'),base=shell.getBoundingClientRect();el.style.padding='3px 4px';let label=el.getBoundingClientRect();if(anchor.width>=label.width+65){el.style.position='absolute';el.style.right='0';el.style.top='50%';el.style.transform='translateY(-50%)';const available=Math.max(0,anchor.width-label.width-4);sz=Math.min(sz,available,anchor.height);cy=anchor.top-base.top+anchor.height/2;cx=anchor.left-base.left+available/2;}else{const available=Math.max(0,label.top-anchor.top-3);sz=Math.min(sz,available);cy=anchor.top-base.top+available/2;}}ctx.save();ctx.translate(cx-sz/2,cy-sz/2);ctx.globalAlpha=1;drawCore(ctx,sz,sz,{phase:1.85,energy:.68,shape:anatomyProfile('research','exploring'),accent:[.643,.549,1],secondary:[.459,.647,1]});ctx.drawImage(im,sz*.37,sz*.37,sz*.26,sz*.26);ctx.restore();}
 const fixture=[['planner','core'],['retrieval','context'],['planner','core'],['coder','core'],['reviewer','core'],['reviewer','core']];
 const nodes=[...document.querySelectorAll('.graph-node')];for(let i=0;i<nodes.length;i++){const node=nodes[i],target=node.querySelector('.node-icon');if(!target||!fixture[i])continue;const a=agentIdentity({name:fixture[i][0],group:fixture[i][1]});target.innerHTML='';const c=document.createElement('canvas');c.width=c.height=48;c.style.cssText='width:21px;height:21px;display:block';const p=c.getContext('2d');p.scale(2,2);drawGlyph(p,24,24,a.kind,a.color);target.append(c);target.style.color=a.color;target.style.borderColor=a.color;}
}'''

def main():
 report={'scope':'Production ANIMA Canvas painter in Chromium; source HTML shell and fixture for comparison; native QML not rendered','errors':[]}
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path=shutil.which('chromium'),headless=True,args=['--no-sandbox','--disable-gpu'])
  pg=browser.new_page(viewport={'width':1120,'height':750},device_scale_factor=1);pg.on('pageerror',lambda e:report['errors'].append(str(e)))
  pg.set_content(ATLAS);pg.add_script_tag(content=JS);pg.evaluate(ATLAS_DRAW,LOGO);pg.screenshot(path=str(OUT/'atlas.png'),full_page=True)
  report['atlas_cards']=pg.locator('.card').count();report['atlas_roles']=pg.locator('.role').count();assert report['atlas_cards']==8 and report['atlas_roles']==7
  # Same phase and field as FORMA test; changes are isolated to the core and node icon painter.
  src,host=[browser.new_page(viewport={'width':1440,'height':900},device_scale_factor=1) for _ in range(2)]
  for page,path in [(src,REFERENCE),(host,HOST)]:
   page.on('pageerror',lambda e:report['errors'].append(str(e)))
   html=path.read_text(encoding='utf-8')
   if path==HOST:
    for name in ['composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js']:
     html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text()+'</script>',1)
   page.set_content(html,wait_until='load');page.evaluate(HOST_STOP)
  src.add_script_tag(content=(HOST.parent/'composition.js').read_text());src.evaluate(PROOF,{'aurea':True,'css':STYLE})
  payload=src.evaluate(SETUP_SOURCE,'canvas');payload.update(semanticEnabled=True,compositionEnabled=True,smartComposition=True,semantic={'activity':'research','family':'research','mode':'agent','parallel':False},activeAgents=[1])
  payload['settings'].update(profile='living',palette='aurora',intensity=94,flowWidth=134,curvature=108,fiberSilk=118,silkFolds=112,bloom=94,resonance=105,branching=112,readingCalm=125,quality='balanced',adaptive='off',frameBudget=0)
  host.evaluate('p=>GFPhotonicHost.update(p)',payload);r=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert r['ok'],r
  light=OUT/'field.png';host.screenshot(path=str(light),omit_background=True)
  src.evaluate('''data=>{const im=new Image();im.id='proof-field';im.src=data;im.style.cssText='position:absolute;inset:0;width:100%;height:100%;pointer-events:none;z-index:3';shell.insertBefore(im,$('field'));}''','data:image/png;base64,'+base64.b64encode(light.read_bytes()).decode());src.wait_for_function("document.getElementById('proof-field').complete")
  src.evaluate(CORE);src.screenshot(path=str(OUT/'forma.png'));src.add_script_tag(content="window.AnimaProof=(function(){"+JS+";return {drawCore,anatomyProfile,agentIdentity,drawGlyph};})();");src.evaluate(NEW_CORE,LOGO);src.screenshot(path=str(OUT/'anima.png'))
  report['comparison']=image_metrics(OUT/'forma.png',OUT/'anima.png');assert report['comparison']['pixels_different']>100
  browser.close()
 assert not report['errors'],report['errors'];(OUT/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
 # Side-by-side comparison, full-resolution originals also retained.
 w,h=1008,630;g=20;head=74;label=36;im=Image.new('RGB',(2*w+3*g,h+head+label+2*g),'#07101b');d=ImageDraw.Draw(im);font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',24);small=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',17)
 d.text((g,12),'FORMA → ANIMA / Sculpted Intelligence',font=font,fill='#edf9fa');d.text((g,43),'Same reference shell, production field and phase · browser proof, not Qt · native materials not shown',font=small,fill='#9ab9c5')
 for i,(name,title) in enumerate([('forma','FORMA / source HTML core'),('anima','ANIMA / production Canvas core + role glyphs')]):
  x=g+i*(w+g);d.text((x,head),title,font=small,fill='#d4e4eb');im.paste(Image.open(OUT/f'{name}.png').convert('RGB').resize((w,h),Image.Resampling.LANCZOS),(x,head+label))
 im.save(OUT/'comparison.png');print(json.dumps(report,ensure_ascii=False),flush=True)
if __name__=='__main__':main()
