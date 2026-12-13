#version 440
layout(location=0) in vec4 signalData;
layout(location=1) in vec2 optical;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {mat4 qt_Matrix; vec4 dynamics; vec4 gains; vec4 pulseProgress[3];};
const vec3 aurora[5]=vec3[5](vec3(.145,.973,.784),vec3(.42,1,.60),vec3(.14,.74,1),vec3(.51,.46,1),vec3(.85,.54,1));
const vec3 prism[7]=vec3[7](vec3(1,.31,.43),vec3(1,.67,.28),vec3(1,.91,.45),vec3(.33,.96,.63),vec3(.21,.81,1),vec3(.57,.45,1),vec3(.98,.45,.85));
vec3 palette(float u){if(dynamics.w>.5){float x=clamp(u,0.,1.)*6.;int i=min(5,int(x));return mix(prism[i],prism[i+1],x-float(i));}float x=clamp(u,0.,1.)*4.;int i=min(3,int(x));return mix(aurora[i],aurora[i+1],x-float(i));}
void main(){float u=signalData.x, kind=signalData.z, edge=abs(signalData.w),depth=optical.x,seed=optical.y;
 float light=.67+.33*(.5+.5*depth);float moving=pow(.5+.5*cos(u*22.-dynamics.y*1.1+seed*1.3),12.);
 vec3 c=palette(u);float a=signalData.y*max(0.,dynamics.z)*light;
 if(kind>1.5){if(gains.y<=0.)discard;a*=gains.y*exp(-edge*edge*5.)*(1.-smoothstep(.65,1.,edge))*(.50+.50*moving);}
 else if(kind>.5){if(gains.x<=0.)discard;a*=gains.x*(.46+.54*abs(depth))*(.8+.2*cos(u*20.+seed));}
 else {a*=1.-smoothstep(.28,1.,edge);c=mix(c,vec3(1.),moving*.26);a*=.82+.18*moving;}
 a*=smoothstep(0.,.035,u)*smoothstep(0.,.035,1.-u);
 // Explicit route pulse; disabled with negative code. Route integer + normalized progress.
 int route=clamp(int(round(seed)),0,11);float progress=pulseProgress[route/4][route%4];
 float pulse=progress>=0. && kind<.5 ? exp(-pow((u-progress)*23.,2.)) : 0.;
 a=clamp(a,0.,.95)*clamp(dynamics.x,0.,1.);
 // Linear-light emission can exceed unity in the floating-point scene target.
 vec3 linearColor=pow(max(c,vec3(0.)),vec3(2.2));
 float emission=1.35+.55*moving+1.6*pulse;
 fragColor=vec4(linearColor*a*emission,a);
}
