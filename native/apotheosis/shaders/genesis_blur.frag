#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {mat4 qt_Matrix; float qt_Opacity; vec2 stepSize;};
layout(binding=1) uniform sampler2D source;
// 9-tap Gaussian approximated with five bilinear fetches. Operates on premultiplied RGBA.
void main(){vec2 uv=qt_TexCoord0;vec4 c=texture(source,uv)*.227027;
 c+=(texture(source,uv+stepSize*1.384615)+texture(source,uv-stepSize*1.384615))*.316216;
 c+=(texture(source,uv+stepSize*3.230769)+texture(source,uv-stepSize*3.230769))*.070270;
 fragColor=c*qt_Opacity;}
