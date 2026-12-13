"""Compile/link actual generated WebGL2 GLSL ES programs through Mesa EGL.
Checks GLSL syntax and uniform interface, not Chromium or Qt rendering.
Linux, EGL + libGL and a working software renderer are required.
"""
import ctypes as C
import ctypes.util
import json
import os
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
HOST=ROOT/'gigaforge/desktop/qml/photonic/reference-field.html'
os.environ.setdefault('EGL_PLATFORM','surfaceless')
os.environ.setdefault('LIBGL_ALWAYS_SOFTWARE','1')
e=C.CDLL(ctypes.util.find_library('EGL'));gl=C.CDLL(ctypes.util.find_library('GL'))
P=C.c_void_p;I=C.c_int;U=C.c_uint;S=C.c_char_p

def fn(lib,name,rest,args):
    f=getattr(lib,name);f.restype=rest;f.argtypes=args;return f

def eg(name,rest,args):return fn(e,name,rest,args)
def g(name,rest,args):return fn(gl,name,rest,args)

def main():
    d=eg('eglGetDisplay',P,[P])(None);major=I();minor=I()
    assert eg('eglInitialize',U,[P,C.POINTER(I),C.POINTER(I)])(d,C.byref(major),C.byref(minor)), 'EGL unavailable'
    assert eg('eglBindAPI',U,[U])(0x30A0), 'OpenGL ES unavailable'
    config=P();n=I();attrs=(I*13)(0x3033,1,0x3040,0x40,0x3024,8,0x3023,8,0x3022,8,0x3021,8,0x3038)
    assert eg('eglChooseConfig',U,[P,C.POINTER(I),C.POINTER(P),I,C.POINTER(I)])(d,attrs,C.byref(config),1,C.byref(n)) and n.value
    ctx=eg('eglCreateContext',P,[P,P,P,C.POINTER(I)])(d,config,None,(I*3)(0x3098,3,0x3038))
    surface=eg('eglCreatePbufferSurface',P,[P,P,C.POINTER(I)])(d,config,(I*5)(0x3057,16,0x3056,16,0x3038))
    assert ctx and surface and eg('eglMakeCurrent',U,[P,P,P,P])(d,surface,surface,ctx)
    getstr=g('glGetString',S,[U]);create=g('glCreateShader',U,[U]);source=g('glShaderSource',None,[U,I,C.POINTER(S),C.POINTER(I)])
    compile=g('glCompileShader',None,[U]);getiv=g('glGetShaderiv',None,[U,U,C.POINTER(I)]);log=g('glGetShaderInfoLog',None,[U,I,C.POINTER(I),P]);program=g('glCreateProgram',U,[])
    attach=g('glAttachShader',None,[U,U]);link=g('glLinkProgram',None,[U]);piv=g('glGetProgramiv',None,[U,U,C.POINTER(I)]);plog=g('glGetProgramInfoLog',None,[U,I,C.POINTER(I),P]);uniform=g('glGetUniformLocation',I,[U,S])
    html=HOST.read_text();common=re.search(r'const common=`([^`]+)`;',html,re.S)[1];full=re.search(r'const full=`([^`]+)`;',html,re.S)[1]
    pairs={}
    for name in ('ribbon','photons'):
        m=re.search(r'this\.'+name+r'=this\.program\(common\+`([^`]+)`,`([^`]+)`\);',html,re.S);assert m,name
        pairs[name]=(common+m[1],m[2])
    for name in ('blur','composite'):
        m=re.search(r'this\.'+name+r'=this\.program\(full,`([^`]+)`\);',html,re.S);assert m,name
        pairs[name]=(full,m[1])
    def build(kind,s):
        sh=create(kind);text=S(s.encode());source(sh,1,C.byref(text),None);compile(sh);ok=I();getiv(sh,0x8B81,C.byref(ok));buf=C.create_string_buffer(8192);log(sh,8192,None,buf);assert ok.value,buf.value.decode();return sh
    result={}
    for name,(v,f) in pairs.items():
        pr=program();attach(pr,build(0x8B31,v));attach(pr,build(0x8B30,f));link(pr);ok=I();piv(pr,0x8B82,C.byref(ok));buf=C.create_string_buffer(8192);plog(pr,8192,None,buf);assert ok.value,(name,buf.value.decode())
        result[name]={'compiled':True,'linked':True}
        if name in ('ribbon','photons'):
            assert uniform(pr,b'uPulseTime')>=0,name
            result[name]['pulseTimeUniform']=True
        if name=='photons':
            assert uniform(pr,b'uTransport')>=0
            result[name]['transportUniform']=True
    print(json.dumps({'status':'PASS','renderer':getstr(0x1F01).decode(),'version':getstr(0x1F02).decode(),'programs':result,'scope':'GLSL ES compile/link only, not WebGL2 or Qt rendering'},indent=2))
if __name__=='__main__':main()
