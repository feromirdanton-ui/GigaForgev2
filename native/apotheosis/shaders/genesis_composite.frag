#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {mat4 qt_Matrix; float qt_Opacity;float nearGain;float farGain;float protection;vec4 maskA;vec4 maskB;};
layout(binding=1) uniform sampler2D source;
layout(binding=2) uniform sampler2D nearField;
layout(binding=3) uniform sampler2D farField;
float guard(vec2 p,vec4 r){if(r.z<=0.||r.w<=0.)return 1.;vec2 q=abs(p-r.xy-r.zw*.5)-r.zw*.5;return smoothstep(0.,.012,max(q.x,q.y));}
void main(){vec2 uv=qt_TexCoord0;vec4 c=texture(source,uv);
 vec4 b=vec4(0.);if(nearGain>0.)b+=nearGain*texture(nearField,uv);if(farGain>0.)b+=farGain*texture(farField,uv);
 // Bound added light by the remaining headroom; do not desaturate bright fibers.
 vec3 rgb=c.rgb+b.rgb*(1.-max(c.r,max(c.g,c.b)));
 float alpha=clamp(c.a+b.a*(1.-c.a),0.,1.);
 rgb=min(rgb,vec3(alpha));
 float mask=mix(1.,min(guard(uv,maskA),guard(uv,maskB)),clamp(protection,0.,1.));
 fragColor=vec4(rgb,alpha)*(mask*qt_Opacity);}
