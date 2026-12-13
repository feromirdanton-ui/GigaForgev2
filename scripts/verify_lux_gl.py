"""Render actual generated GLSL blur/composite on Mesa ES3 with synthetic HDR input.
This exercises pixel math and masking, not the WebEngine transport or route draw."""
from verify_semantic_shaders import eg,g,P,I,U,S,HOST
import ctypes as C,re,json
import numpy as np
from pathlib import Path
from PIL import Image
# Resolve project independent of directory layout.
OUT=Path(__file__).resolve().parents[1]/'docs/jubilee/verification/lux';OUT.mkdir(parents=True,exist_ok=True)
F=C.c_float
D=eg('eglGetDisplay',P,[P])(None);major=I();minor=I();assert eg('eglInitialize',U,[P,C.POINTER(I),C.POINTER(I)])(D,C.byref(major),C.byref(minor));assert eg('eglBindAPI',U,[U])(0x30A0)
config=P();n=I();attrs=(I*13)(0x3033,1,0x3040,0x40,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038)
assert eg('eglChooseConfig',U,[P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I)])(D,attrs,C.byref(config),1,C.byref(n)) and n.value
N=128
ctx=eg('eglCreateContext',P,[P,P,P,C.POINTER(I)])(D,config,None,(I*3)(0x3098,3,0x3038));surface=eg('eglCreatePbufferSurface',P,[P,P,C.POINTER(I)])(D,config,(I*5)(0x3057,N,0x3056,N,0x3038));assert eg('eglMakeCurrent',U,[P,P,P,P])(D,surface,surface,ctx)
html=HOST.read_text();full=re.search(r'const full=`([^`]+)`;',html,re.S)[1]
def shader(kind,src):
 sh=g('glCreateShader',U,[U])(kind);txt=S(src.encode());g('glShaderSource',None,[U,I,C.POINTER(S),C.POINTER(I)])(sh,1,C.byref(txt),None);g('glCompileShader',None,[U])(sh);ok=I();g('glGetShaderiv',None,[U,U,C.POINTER(I)])(sh,0x8B81,C.byref(ok));assert ok.value;return sh
def program(name):
 frag=re.search(r'this\.'+name+r'=this\.program\(full,`([^`]+)`\);',html,re.S)[1];p=g('glCreateProgram',U,[])();attach=g('glAttachShader',None,[U,U]);attach(p,shader(0x8B31,full));attach(p,shader(0x8B30,frag));g('glLinkProgram',None,[U])(p);ok=I();g('glGetProgramiv',None,[U,U,C.POINTER(I)])(p,0x8B82,C.byref(ok));assert ok.value;return p
blur,comp=program('blur'),program('composite')
loc=g('glGetUniformLocation',I,[U,S]);use=g('glUseProgram',None,[U]);i1=g('glUniform1i',None,[I,I]);f1=g('glUniform1f',None,[I,F]);f2=g('glUniform2f',None,[I,F,F]);bindtex=g('glBindTexture',None,[U,U]);active=g('glActiveTexture',None,[U]);draw=g('glDrawArrays',None,[U,I,I]);viewport=g('glViewport',None,[I,I,I,I]);bindfb=g('glBindFramebuffer',None,[U,U]);T=0x0DE1
vao=U();g('glGenVertexArrays',None,[I,C.POINTER(U)])(1,C.byref(vao));g('glBindVertexArray',None,[U])(vao)
def texture(w,h,data=None):
 t=U();g('glGenTextures',None,[I,C.POINTER(U)])(1,C.byref(t));bindtex(T,t.value);param=g('glTexParameteri',None,[U,U,I]);
 for key,val in [(0x2801,0x2601),(0x2800,0x2601),(0x2802,0x812F),(0x2803,0x812F)]:param(T,key,val)
 g('glTexImage2D',None,[U,I,I,I,I,I,U,U,P])(T,0,0x881A,w,h,0,0x1908,0x1406,None if data is None else data.ctypes.data);return t.value
def target(w,h):
 t=texture(w,h);f=U();g('glGenFramebuffers',None,[I,C.POINTER(U)])(1,C.byref(f));bindfb(0x8D40,f.value);g('glFramebufferTexture2D',None,[U,U,U,U,I])(0x8D40,0x8CE0,T,t,0);assert g('glCheckFramebufferStatus',U,[U])(0x8D40)==0x8CD5;return t,f.value,w,h
def bind(p,name,t,unit):active(0x84C0+unit);bindtex(T,t);i1(loc(p,name.encode()),unit)
def passblur(src,tgt,dx,dy,extract,protect):
 t,fb,w,h=tgt;bindfb(0x8D40,fb);viewport(0,0,w,h);use(blur);bind(blur,'src',src,0);bind(blur,'luxMask',mask,1);f2(loc(blur,b'delta'),dx,dy);i1(loc(blur,b'extract'),extract);i1(loc(blur,b'luxProtect'),protect);draw(4,0,3)
# HDR colored stripe with 4.0 peak, interrupted by protected region.
scene_data=np.zeros((N,N,4),np.float32);scene_data[62:66,12:116,:]=[.45,1.3,4,4];mask_data=np.zeros_like(scene_data);mask_data[:,56:72,0]=1
scene=texture(N,N,scene_data);mask=texture(N,N,mask_data);a,b=target(N//2,N//2),target(N//2,N//2);c,d=target(N//4,N//4),target(N//4,N//4)
def render(enabled,exposure,wide):
 passblur(scene,a,2.4/N,0,1,enabled);passblur(a[0],b,0,1.7/a[3],0,enabled);passblur(b[0],c,2.2/c[2],0,0,enabled);passblur(c[0],d,0,2.2/c[3],0,enabled)
 bindfb(0x8D40,0);viewport(0,0,N,N);use(comp);bind(comp,'scene',scene,0);bind(comp,'bloom',b[0],1);bind(comp,'maskTex',mask,2);bind(comp,'wideBloom',d[0],3);f2(loc(comp,b'pixel'),1/N,1/N)
 for name,value in [('glow',.50 if enabled else .75),('glass',0),('time',0),('luxExposure',exposure),('luxWide',wide)]:f1(loc(comp,name.encode()),value)
 i1(loc(comp,b'lightTheme'),0);i1(loc(comp,b'luxEnabled'),enabled);draw(4,0,3);arr=np.zeros((N,N,4),np.uint8);g('glReadPixels',None,[I,I,I,I,U,U,P])(0,0,N,N,0x1908,0x1401,arr.ctypes.data);assert g('glGetError',U,[])()==0;return arr
old=render(0,1,0);near=render(1,.95,0);wide=render(1,.95,.30);quiet=render(1,.65,.30)
assert np.max(wide[:,57:71])==0;assert np.max(quiet[:,57:71])==0
outer=np.s_[85:105,20:48,2];assert wide[outer].sum()>near[outer].sum();assert quiet[:,:,3].sum()<wide[:,:,3].sum();assert wide[64,32,2]>wide[64,32,1]>wide[64,32,0];assert np.all(wide[:,:,:3]<=wide[:,:,3:]+0)
report={'scope':'Actual generated GLSL ES blur + composite, Mesa offscreen RGBA16F source, synthetic stripe (not full WebGL2 scene)','renderer':g('glGetString',S,[U])(0x1F01).decode(),'protected_max':int(wide[:,57:71].max()),'outer_blue_sum_near':int(near[outer].sum()),'outer_blue_sum_wide':int(wide[outer].sum()),'alpha_sum_normal':int(wide[:,:,3].sum()),'alpha_sum_quiet':int(quiet[:,:,3].sum()),'status':'PASS'}
for name,arr in [('gl-old',old),('gl-near',near),('gl-wide',wide),('gl-quiet',quiet)]:
 # GL framebuffer uses premultiplied RGBA. For display, composite on dark background explicitly.
 bg=np.array([5,12,22]);rgb=np.clip(arr[:,:,:3].astype(float)+bg*(1-arr[:,:,3:]/255),0,255).astype(np.uint8);Image.fromarray(rgb[::-1]).resize((384,384),Image.Resampling.NEAREST).save(OUT/(name+'.png'))
(OUT/'gl-report.json').write_text(json.dumps(report,indent=2));print(json.dumps(report))
