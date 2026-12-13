#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {mat4 qt_Matrix; float qt_Opacity;float nearGain;float farGain;float protection;vec4 maskA;vec4 maskB;vec4 optics;vec4 maskC;vec4 maskD;vec4 maskE;vec4 maskF;vec4 maskG;vec4 maskH;};
layout(binding=1) uniform sampler2D source;
layout(binding=2) uniform sampler2D nearField;
layout(binding=3) uniform sampler2D farField;
float guard(vec2 p,vec4 r){if(r.z<=0.||r.w<=0.)return 1.;vec2 q=abs(p-r.xy-r.zw*.5)-r.zw*.5;return smoothstep(0.,.012,max(q.x,q.y));}
// Signed distance outside protected rectangles. Optical edge samples only from exterior.
vec3 glass(vec2 p,vec4 r){if(r.z<=0.||r.w<=0.)return vec3(0.);vec2 q=p-r.xy-r.zw*.5;vec2 d=abs(q)-r.zw*.5;float s=max(d.x,d.y);if(s<0.||s>.035)return vec3(0.);vec2 n=d.x>d.y?vec2(sign(q.x),0):vec2(0,sign(q.y));float e=exp(-pow((s-.012)*110.,2.));vec2 uv=clamp(p+n*(.012+optics.y*.009),0.,1.);vec3 light=texture(source,uv).rgb;vec3 dispersion=vec3(texture(source,clamp(uv+n*.002,0.,1.)).r,light.g,texture(source,clamp(uv-n*.002,0.,1.)).b);return mix(light,dispersion,.4)*e;}
void main(){vec2 uv=qt_TexCoord0;vec4 c=texture(source,uv);vec4 b=vec4(0.);if(nearGain>0.)b+=nearGain*texture(nearField,uv);if(farGain>0.)b+=farGain*texture(farField,uv);
 vec3 energy=max(vec3(0.),c.rgb+b.rgb);vec4 masks[8]=vec4[8](maskA,maskB,maskC,maskD,maskE,maskF,maskG,maskH);
 float guardValue=1.;vec3 reflected=vec3(0.);
 for(int i=0;i<8;i++){guardValue=min(guardValue,guard(uv,masks[i]));if(optics.y>0.)reflected=max(reflected,glass(uv,masks[i]));}
 energy+=max(0.,optics.y)*reflected;
 // Hue-preserving shoulder in linear light, followed by display transfer.
 float peak=max(energy.r,max(energy.g,energy.b));float exposure=max(.01,optics.x);float mapped=1.-exp(-peak*exposure);vec3 rgb=pow(clamp(energy*(mapped/max(peak,1e-6)),0.,1.),vec3(1./2.2));
 // Construct valid premultiplied output while retaining emission against dark UI.
 float alpha=clamp(max(max(rgb.r,max(rgb.g,rgb.b)),c.a+b.a*(1.-c.a)),0.,1.);
 float mask=mix(1.,guardValue,clamp(protection,0.,1.));fragColor=vec4(rgb,alpha)*(mask*qt_Opacity);}
