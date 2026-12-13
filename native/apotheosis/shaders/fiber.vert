#version 440
layout(location=0) in vec2 base;
layout(location=1) in vec2 normal;
layout(location=2) in vec4 data;
layout(location=3) in vec4 style;
layout(location=0) out vec4 signalData;
layout(location=1) out vec2 optical;
layout(std140,binding=0) uniform buf {mat4 qt_Matrix; vec4 dynamics; vec4 gains;};
void main(){
 float u=data.x,f=data.y,w=data.z,seed=data.w,t=dynamics.y;
 float env=sin(3.14159265*u), twist=.32+cos(u*12.7+seed*.8+t*.32);
 float depth=env*f*sin(u*12.7+seed*.8+t*.32);
 float shape=(.22+.78*env)*(f*twist+.20*sin(u*18+f*2+t*.6)+.14*f*abs(f)*env);
 shape+=.24*env*env*sin(u*7.5-seed*.45-t*.32)+.16*f*env*env*cos(u*9+t*.21+seed);
 // Optional organic side branches, smooth reunion at both ends.
 float branch=sign(f)*f*f*env*env*(.19+.13*cos(u*9.5+seed+t*.22));
 shape+=gains.z*branch;
 float offset=w*shape*(1.+.12*depth)+style.x;
 vec2 p=base+normal*offset;
 gl_Position=qt_Matrix*vec4(p,0,1);
 signalData=vec4(u,style.y,style.z,style.w);
 optical=vec2(depth,seed);
}
