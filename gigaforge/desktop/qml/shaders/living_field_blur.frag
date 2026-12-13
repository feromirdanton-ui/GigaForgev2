#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 texelStep;
    float extractHighlights;
};

layout(binding = 1) uniform sampler2D source;

vec4 tap(vec2 uv)
{
    vec4 colour = texture(source, uv);
    if (extractHighlights > 0.5) {
        float peak = max(colour.r, max(colour.g, colour.b));
        colour *= smoothstep(0.10, 0.85, peak);
    }
    return colour;
}

void main()
{
    vec2 uv = qt_TexCoord0;
    vec4 result = tap(uv) * 0.227027;
    result += (tap(uv + texelStep * 1.384615)
        + tap(uv - texelStep * 1.384615)) * 0.316216;
    result += (tap(uv + texelStep * 3.230769)
        + tap(uv - texelStep * 3.230769)) * 0.070270;
    fragColor = result * qt_Opacity;
}
