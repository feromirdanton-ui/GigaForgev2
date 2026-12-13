#!/usr/bin/env python3
"""Software Mesa render of the Apotheosis compact mesh and actual optical shaders.
Not Qt/QSB/RHI, not a hardware performance test. Requires Pillow and Mesa EGL.
"""
import argparse, ctypes as C, ctypes.util, json, os, subprocess, struct
from pathlib import Path
from PIL import Image, ImageChops
p=argparse.ArgumentParser();p.add_argument('--mesh-dump',required=True);p.add_argument('--compact-dump',required=True);p.add_argument('--out',default='screenshots');a=p.parse_args()
root=Path(__file__).resolve().parents[1]; out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
os.environ.setdefault('EGL_PLATFORM','surfaceless');os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE','1')
e=C.CDLL(ctypes.util.find_library('EGL'));gl=C.CDLL(ctypes.util.find_library('GL'));P=C.c_void_p;I=C.c_int;U=C.c_uint;S=C.c_char_p;F=C.c_float;B=C.c_ubyte;Z=C.c_ssize_t
W,H=1540,900
def fn(lib,n,rest,args):
 f=getattr(lib,n);f.restype=rest;f.argtypes=args;return f
get=fn(e,'eglGetDisplay',P,[P]);init=fn(e,'eglInitialize',U,[P,C.POINTER(I),C.POINTER(I)]);bind=fn(e,'eglBindAPI',U,[U]);choose=fn(e,'eglChooseConfig',U,[P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I)]);create=fn(e,'eglCreateContext',P,[P,P,P,C.POINTER(I)]);current=fn(e,'eglMakeCurrent',U,[P,P,P,P]);surf=fn(e,'eglCreatePbufferSurface',P,[P,P,C.POINTER(I)])
d=get(None);major=I();minor=I();assert init(d,C.byref(major),C.byref(minor));assert bind(0x30A2);attrs=(I*13)(0x3033,1,0x3040,8,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038);config=P();n=I();assert choose(d,attrs,C.byref(config),1,C.byref(n)) and n.value
ctx=create(d,config,None,(I*7)(0x3098,4,0x30FB,4,0x30FD,1,0x3038));surface=surf(d,config,(I*5)(0x3057,W,0x3056,H,0x3038));assert ctx and surface and current(d,surface,surface,ctx)
def g(n,r,args):return fn(gl,n,r,args)
getstr=g('glGetString',S,[U]);shader=g('glCreateShader',U,[U]);source=g('glShaderSource',None,[U,I,C.POINTER(S),C.POINTER(I)]);compile=g('glCompileShader',None,[U]);getiv=g('glGetShaderiv',None,[U,U,C.POINTER(I)]);log=g('glGetShaderInfoLog',None,[U,I,C.POINTER(I),P]);program=g('glCreateProgram',U,[]);attach=g('glAttachShader',None,[U,U]);link=g('glLinkProgram',None,[U]);piv=g('glGetProgramiv',None,[U,U,C.POINTER(I)]);plog=g('glGetProgramInfoLog',None,[U,I,C.POINTER(I),P]);use=g('glUseProgram',None,[U]);
def build(kind,path):
 sh=shader(kind);text=S(path.read_bytes());source(sh,1,C.byref(text),None);compile(sh);ok=I();getiv(sh,0x8B81,C.byref(ok));buf=C.create_string_buffer(8192);log(sh,8192,None,buf);assert ok.value,buf.value.decode();return sh
pr=program();attach(pr,build(0x8B31,root/'shaders/apotheosis.vert'));attach(pr,build(0x8B30,root/'shaders/apotheosis.frag'));link(pr);ok=I();piv(pr,0x8B82,C.byref(ok));buf=C.create_string_buffer(8192);plog(pr,8192,None,buf);assert ok.value,buf.value.decode();use(pr)
import tempfile
with tempfile.TemporaryDirectory() as td:
 m=Path(td)/'mesh.bin';subprocess.run([a.mesh_dump,str(m)],check=True);mesh=m.read_bytes()
 m=Path(td)/'index.bin';subprocess.run([a.compact_dump,str(m)],check=True);blob=m.read_bytes()
nv,ni,ib=struct.unpack_from('=III',blob);verts=blob[12:12+nv*44];indices=blob[12+nv*44:];assert len(indices)==ni*ib and len(mesh)==ni*48
# Independently encode R7 expanded attributes to compare rasterization using the same R9 shader.
mesh=b''.join(struct.pack('=11f',*v[:10],2*v[10]+(v[11]>0)) for v in struct.iter_unpack('=12f',mesh))
vao=U();g('glGenVertexArrays',None,[I,C.POINTER(U)])(1,C.byref(vao));g('glBindVertexArray',None,[U])(vao)
gen=g('glGenBuffers',None,[I,C.POINTER(U)]);bb=g('glBindBuffer',None,[U,U]);bd=g('glBufferData',None,[U,Z,P,U]);sub=g('glBufferSubData',None,[U,Z,Z,P]);bindbase=g('glBindBufferBase',None,[U,U,U]);
attr=g('glVertexAttribPointer',None,[U,I,U,B,I,P]);enable_attr=g('glEnableVertexAttribArray',None,[U]);
def buffer(target,data):
 b=U();gen(1,C.byref(b));bb(target,b);bd(target,len(data),C.create_string_buffer(data),0x88E4);return b
vbo=buffer(0x8892,verts);ebo=buffer(0x8893,indices);expanded=buffer(0x8892,mesh)
def bindVertices(v):
 bb(0x8892,v)
 for i,(count,offset) in enumerate([(2,0),(2,8),(4,16),(3,32)]):attr(i,count,0x1406,0,44,P(offset));enable_attr(i)
ubo=U();gen(1,C.byref(ubo));bb(0x8A11,ubo);bd(0x8A11,256,None,0x88E8);bindbase(0x8A11,0,ubo)
def uniform(values):
 arr=(F*len(values))(*values);bb(0x8A11,ubo);sub(0x8A11,0,len(values)*4,arr)
viewport=g('glViewport',None,[I,I,I,I]);enable=g('glEnable',None,[U]);disable=g('glDisable',None,[U]);blend=g('glBlendFunc',None,[U,U]);blend(1,0x0303)
clearcol=g('glClearColor',None,[F,F,F,F]);clear=g('glClear',None,[U]);draw=g('glDrawArrays',None,[U,I,I]);elements=g('glDrawElements',None,[U,I,U,P]);read=g('glReadPixels',None,[I,I,I,I,U,U,P]);finish=g('glFinish',None,[]);error=g('glGetError',U,[])
genT=g('glGenTextures',None,[I,C.POINTER(U)]);bindT=g('glBindTexture',None,[U,U]);activeT=g('glActiveTexture',None,[U]);teximage=g('glTexImage2D',None,[U,I,I,I,I,I,U,U,P]);texparam=g('glTexParameteri',None,[U,U,I]);genF=g('glGenFramebuffers',None,[I,C.POINTER(U)]);bindF=g('glBindFramebuffer',None,[U,U]);attachT=g('glFramebufferTexture2D',None,[U,U,U,U,I]);checkF=g('glCheckFramebufferStatus',U,[U]);
def target(w,h):
 activeT(0x84C0);t=U();genT(1,C.byref(t));bindT(0x0DE1,t);teximage(0x0DE1,0,0x881A,w,h,0,0x1908,0x1406,None)
 for k,v in [(0x2801,0x2601),(0x2800,0x2601),(0x2802,0x812F),(0x2803,0x812F)]:texparam(0x0DE1,k,v)
 f=U();genF(1,C.byref(f));bindF(0x8D40,f);attachT(0x8D40,0x8CE0,0x0DE1,t,0);assert checkF(0x8D40)==0x8CD5
 return t,f,w,h
scene=target(W,H); nx=target(W//2,H//2);ny=target(W//2,H//2);fx=target(W//4,H//4);fy=target(W//4,H//4)
mat=[2/W,0,0,0,0,-2/H,0,0,0,0,1,0,-1,1,0,1]
identity=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1]
def begin(dst,rgba=(0,0,0,0)):
 bindF(0x8D40,dst[1]);viewport(0,0,dst[2],dst[3]);clearcol(*rgba);clear(0x4000)
def image(dst):
 bindF(0x8D40,dst[1]);pixels=(B*(dst[2]*dst[3]*4))();finish();read(0,0,dst[2],dst[3],0x1908,0x1401,pixels);assert error()==0;return Image.frombytes('RGBA',(dst[2],dst[3]),bytes(pixels)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
def fibers(phase,prism,branch=1,idx=True,bloom=1,silk=1,pulse=None):
 begin(scene);enable(0x0BE2);use(pr);uniform(mat+[1,phase,1.1,prism,silk,bloom,branch,0]+(pulse if pulse is not None else [-1]*12));bindVertices(vbo if idx else expanded)
 if idx:elements(4,ni,0x1403 if ib==2 else 0x1405,None)
 else:draw(4,0,ni)
 assert error()==0
# Same vertex input and ordering must rasterize identically.
fibers(1.8,1,0,False);rawOld=image(scene);fibers(1.8,1,0);rawIndexed=image(scene);assert rawOld.tobytes()==rawIndexed.tobytes()
fibers(1.8,1,1);assert rawIndexed.tobytes()!=image(scene).tobytes()
# Actual postprocess fragment shaders shared with the Qt candidate; full screen triangle is the test adapter.
vs=shader(0x8B31);text=S(b'#version 440\nlayout(location=0) out vec2 qt_TexCoord0;void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);qt_TexCoord0=p;gl_Position=vec4(p*2.-1.,0,1);}')
source(vs,1,C.byref(text),None);compile(vs);ok=I();getiv(vs,0x8B81,C.byref(ok));assert ok.value

def post(name):
 p=program();attach(p,vs);attach(p,build(0x8B30,root/'shaders'/name));link(p);ok=I();piv(p,0x8B82,C.byref(ok));buf=C.create_string_buffer(8192);plog(p,8192,None,buf);assert ok.value,buf.value.decode();return p
blur=post('genesis_blur.frag');comp=post('apotheosis_composite.frag')
def bindTex(unit,t):activeT(0x84C0+unit);bindT(0x0DE1,t)
def blurPass(src,dst,dx,dy):
 begin(dst);disable(0x0BE2);use(blur);bindTex(1,src[0]);uniform(identity+[1,0,dx,dy]);draw(4,0,3);assert error()==0
screen=(0,0,W,H)
def render(phase,prism,near=True,far=True,mask=True,branch=1,glass=0.9,exposure=1.15,pulse=None):
 fibers(phase,prism,branch,bloom=1 if near else 0,pulse=pulse)
 if near:
  blurPass(scene,nx,2/W,0);blurPass(nx,ny,0,1/nx[3])
 if near and far:
  blurPass(ny,fx,2/ny[2],0);blurPass(fx,fy,0,1/fx[3])
 begin(screen,(3/255,11/255,20/255,1));enable(0x0BE2);use(comp);bindTex(1,scene[0]);bindTex(2,ny[0] if near else scene[0]);bindTex(3,fy[0] if near and far else scene[0])
 # GL test UV is bottom-origin, QML texture UV is top-origin. Two test masks.
 uniform(identity+[1,.85 if near else 0,.65 if near and far else 0,1 if mask else 0,.18,1-.24-.48,.31,.48,.81,1-.22-.50,.16,.50,exposure,glass,0,0]+([.02,.91,.35,.035, .55,.28,.16,.32]+[0]*16 if mask else [0]*24));draw(4,0,3);return image(screen).convert('RGB')
aur=render(1.8,0);pri=render(1.8,1);late=render(4.5,1);plain=render(1.8,1,False,False);nearOnly=render(1.8,1,True,False);unmasked=render(1.8,1,mask=False);noGlass=render(1.8,1,glass=0);lowExposure=render(1.8,1,exposure=.55);pulse=render(1.8,1,pulse=[.49,.62,-1,-1]+[-1]*8); pulseA=render(1.8,1,pulse=[.49]+[-1]*11); pulseB=render(1.8,1,pulse=[-1,.62]+[-1]*10); assert all(ImageChops.difference(pulse,x).getbbox() for x in [pulseA,pulseB])
for im in [aur,late,plain,nearOnly,unmasked,noGlass,lowExposure,pulse]:assert ImageChops.difference(pri,im).getbbox()
for im in [pri,pulse,lowExposure]:
 assert im.crop((int(W*.03),int(H*.018),int(W*.34),int(H*.044))).getextrema()==((3,3),(11,11),(20,20))
 assert im.crop((int(W*.56),int(H*.42),int(W*.70),int(H*.70))).getextrema()==((3,3),(11,11),(20,20))
 assert im.crop((int(W*.20),int(H*.27),int(W*.47),int(H*.69))).getextrema()==((3,3),(11,11),(20,20))
 assert im.crop((int(W*.83),int(H*.25),int(W*.95),int(H*.69))).getextrema()==((3,3),(11,11),(20,20))
# Verify that the linear-light FP16 render really contains values above 1.
fibers(1.8,1,pulse=[.49,.62,-1,-1]+[-1]*8);bindF(0x8D40,scene[1]);pixels=(F*(W*H*4))();finish();read(0,0,W,H,0x1908,0x1406,pixels);peak=max(pixels[0::4]+pixels[1::4]+pixels[2::4]);assert peak>1 and error()==0
for im,name in [(aur,'aurora'),(pri,'prism'),(late,'prism-phase2'),(plain,'prism-no-bloom'),(nearOnly,'prism-near-only'),(unmasked,'prism-unmasked'),(noGlass,'prism-no-glass'),(lowExposure,'prism-low-exposure'),(pulse,'prism-pulse')]:im.save(out/f'gigaforge-native-r10-shader-{name}.png')
print(json.dumps(dict(status='PASS',renderer=getstr(0x1F01).decode(),version=getstr(0x1F02).decode(),uniqueVertices=nv,indices=ni,indexBits=ib*8,compactBytes=len(verts)+len(indices),sameRasterAsExpanded=True,phaseChangesPixels=True,paletteChangesPixels=True,nearFarChangesPixels=True,maskInteriorExact=True,glassChangesPixels=True,exposureChangesPixels=True,parallelPulseChangesPixels=True,linearScenePeak=peak,passes={'full':6,'nearOnly':4,'noBloom':2},independentPulses=True,protectedRegions=4,scope='Mesa software OpenGL, RGBA16F linear light, SDR output; no Qt or hardware GPU'),indent=2))
