"""Deterministic Chromium verification of original vs production reference layer.
Requires playwright, Pillow, numpy, and Chromium. No network.
"""
from pathlib import Path
import argparse, json, shutil, hashlib
from PIL import Image
import numpy as np
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
REFERENCE=ROOT/'docs/jubilee/TheReference.html'
HOST=ROOT/'gigaforge/desktop/qml/photonic/reference-field.html'
DEFAULT_OUT=ROOT/'docs/jubilee/verification/photonic'
PHASES=[0.35,1.85,3.35]
SETUP_SOURCE=r'''(renderer) => {
 cancelAnimationFrame(raf);raf=0;visible=false;
 cfg={...defaults,renderer,adaptive:'off',motion:true,palette:'aurora',profile:'immersive',flowWidth:140,quality:'balanced',frameBudget:0};
 selected=2;view='chat';bridgeSource='host';hostExplicit=true;bridgeSignals=[];energyMemory=[];simPulse=neuralStart=-99;document.querySelectorAll('.graph-node.running').forEach(n=>n.classList.remove('running'));
 hostEdges=Array.from({length:6},(_,i)=>({from:-1,to:i}));pointerField.active=false;interactions=[];
 geometry();
 const rects={};for(const id of ['sidebar','context','hero','heroCore','composer','chat','orchestration','graphArea','graphCore']){const r=rect($(id));if(r)rects[id]={x:r.x,y:r.y,w:r.w,h:r.h};}
 document.querySelectorAll('.graph-node').forEach((el,i)=>{const r=rect(el);if(r)rects['node'+i]={x:r.x,y:r.y,w:r.w,h:r.h};});
 return {version:1,rects,masks:masks.map(({x,y,w,h,pad})=>({x,y,w,h,pad})),colors:agents.map(a=>a.color),marks:[],settings:{...cfg},renderer,state:2,view:'forge',typing:false,motion:true,active:true,pointer:{x:0,y:0,active:false}};
}'''
SOURCE_CAPTURE=r'''t=>{
 cancelAnimationFrame(raf);raf=0;visible=false;geometry();
 effectiveScale=1;for(const k of budgetOrder)effectBudget[k]=1;
 adaptiveGain=adaptiveWidth=adaptiveSpeed=1;attentionWeights={};
 updateAdaptive(0,false);updateChoreo(0,false);updateAttention(0,false);
 simTime=t;draw();if(gpuActive)gpu.g.finish();
 return {renderer:rendererLabel(),routes:routes.length,phase:t,gpuFailure};
}'''
SOURCE_FIELD_ONLY=r'''()=>{
 const geom=geometry;geometry=()=>{geom();orbs=[];};
 const style=document.createElement('style');style.textContent='html,body,#shell{background:transparent!important}#shell>*:not(canvas),body>*:not(#shell){visibility:hidden!important;pointer-events:none!important}';document.head.append(style);
}'''
HOST_STOP=r'''()=>{visible=false;cancelAnimationFrame(raf);raf=0;}'''
def image_metrics(a,b):
    def composite(p):
        im=Image.open(p).convert('RGBA'); bg=Image.new('RGBA',im.size,(3,11,20,255));bg.alpha_composite(im);return np.asarray(bg.convert('RGB')).astype(np.int16)
    x,y=composite(a),composite(b);d=np.abs(x-y);return {'mae_rgb_0_255':float(d.mean()),'max_abs':int(d.max()),'pixels_different':int(np.any(d,axis=2).sum()),'pixels_total':int(x.shape[0]*x.shape[1])}
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,default=DEFAULT_OUT);parser.add_argument('--chromium',default=shutil.which('chromium'));parser.add_argument('--width',type=int,default=1280);parser.add_argument('--height',type=int,default=800);parser.add_argument('--modes',nargs='+',choices=['auto','canvas'],default=['auto','canvas']);parser.add_argument('--phases',nargs='+',type=float,default=[0.35,1.85]);args=parser.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=True)
    report={'source_sha256':hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),'viewport':[args.width,args.height],'comparisons':[],'errors':[]}
    from build_reference_field import build
    assert HOST.read_bytes()==build(REFERENCE.read_bytes().decode("utf-8")).encode("utf-8")
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=args.chromium,headless=True,args=['--no-sandbox','--enable-unsafe-swiftshader','--use-gl=angle','--use-angle=swiftshader','--allow-file-access-from-files'])
        def page(path):
            p=browser.new_page(viewport={'width':args.width,'height':args.height},device_scale_factor=1)
            p.on('pageerror',lambda e:report['errors'].append(str(e)))
            # about:blank permits a fully offline test even where file:// and
            # all network navigation are disabled by browser policy.
            html=path.read_text(encoding='utf-8')
            if path==HOST:
                for name in ('composition.js','semantic.js','morph.js','lux.js','harmonia.js','host-adapter.js'):
                    html=html.replace(f'<script src="{name}"></script>','<script>'+ (HOST.parent/name).read_text(encoding='utf-8')+'</script>',1)
            p.set_content(html,wait_until='load');p.wait_for_function('typeof QuantumGPU !== "undefined"');return p
        for renderer in args.modes:
            src=page(REFERENCE);host=page(HOST);host.wait_for_function('!!window.GFPhotonicHost');
            src.evaluate('(r)=>{cfg.renderer=r;cfg.palette="aurora";cfg.profile="immersive";cfg.flowWidth=140;cfg.adaptive="off";cfg.frameBudget=0;}',renderer)
            src.evaluate(SOURCE_CAPTURE,PHASES[0]);src.screenshot(path=str(out/f'{renderer}-reference-full.png'))
            fixture=src.evaluate(SETUP_SOURCE,renderer)
            (out/f'{renderer}-geometry.json').write_text(json.dumps(fixture,ensure_ascii=False,indent=2))
            src.evaluate(SOURCE_FIELD_ONLY)
            host.evaluate(HOST_STOP);host.evaluate('(p)=>GFPhotonicHost.update(p)',fixture)
            for i,t in enumerate(args.phases):
                sr=src.evaluate(SOURCE_CAPTURE,t);hr=host.evaluate('t=>GFPhotonicHost.capture(t)',t)
                a=out/f'{renderer}-ref-{i}.png';b=out/f'{renderer}-host-{i}.png'
                src.screenshot(path=str(a),omit_background=True);host.screenshot(path=str(b),omit_background=True)
                metrics=image_metrics(a,b);report['comparisons'].append({'mode':renderer,'phase':t,'source':sr,'host':hr,**metrics})
                print(renderer,t,sr['renderer'],hr['renderer'],metrics,flush=True)
                (out/'comparison.json').write_text(json.dumps(report,indent=2,ensure_ascii=False))
                assert hr['ok'] and hr['routes']==sr['routes'],(hr,sr)
                assert sr['renderer']==hr['renderer'],(hr,sr)
                if renderer=='auto': assert 'WebGL2' in hr['renderer'],hr
                assert metrics['mae_rgb_0_255']<0.25,metrics
            motion=image_metrics(out/f'{renderer}-host-0.png',out/f'{renderer}-host-1.png');report[renderer+'_motion']=motion;assert motion['mae_rgb_0_255']>0.1,motion
            resized=json.loads(json.dumps(fixture));resized['rects']['hero']['w']*=.82;resized['rects']['composer']['y']-=72;resized['rects']['composer']['w']*=.82
            resized['rects']['context']['x']+=32;resized['masks']=[]
            host.evaluate('(p)=>GFPhotonicHost.update(p)',resized);hr=host.evaluate('()=>GFPhotonicHost.capture(1.85)');assert hr['ok'];host.screenshot(path=str(out/f'{renderer}-host-relayout.png'),omit_background=True)
            assert image_metrics(out/f'{renderer}-host-1.png',out/f'{renderer}-host-relayout.png')['mae_rgb_0_255']>.1
            src.close();host.close()
        browser.close()
    (out/'comparison.json').write_text(json.dumps(report,indent=2,ensure_ascii=False));assert not report['errors'],report['errors']
    print('PASS: identical source bytes, matching visual field at requested phases/modes, nonzero motion, relayout')
if __name__=='__main__':main()
