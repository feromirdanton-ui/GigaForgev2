#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 texelStep;
    float glow;
    float glass;
    float lightTheme;
    float time;
};

layout(binding = 1) uniform sampler2D sceneTexture;
layout(binding = 2) uniform sampler2D bloomTexture;
layout(binding = 3) uniform sampler2D maskTexture;

void main()
{
    vec2 uv = qt_TexCoord0;
    vec2 maskUv = vec2(uv.x, 1.0 - uv.y);
    vec2 mask = texture(maskTexture, maskUv).rg;
    vec2 gradient = vec2(
        texture(maskTexture, maskUv + vec2(texelStep.x * 3.0, 0.0)).g
            - texture(maskTexture, maskUv - vec2(texelStep.x * 3.0, 0.0)).g,
        texture(maskTexture, maskUv - vec2(0.0, texelStep.y * 3.0)).g
            - texture(maskTexture, maskUv + vec2(0.0, texelStep.y * 3.0)).g
    );
    vec2 offset = (gradient * 5.0
        + vec2(sin(uv.y * 48.0 + time * 0.3),
            cos(uv.x * 42.0 - time * 0.22)) * 0.9 * mask.g)
        * texelStep * glass;
    vec3 colour = vec3(
        texture(sceneTexture, uv + offset * 1.25).r,
        texture(sceneTexture, uv + offset).g,
        texture(sceneTexture, uv + offset * 0.6).b
    );
    if (glow > 0.001)
        colour += texture(bloomTexture, uv).rgb * glow;

    float peak = max(colour.r, max(colour.g, colour.b));
    float alpha = 1.0 - exp(-peak * 1.35);
    vec3 hue = colour / max(peak, 0.0001);
    vec3 outputColour = pow(clamp(hue, 0.0, 1.0), vec3(0.72)) * alpha;
    if (lightTheme > 0.5)
        outputColour = mix(vec3(0.08, 0.13, 0.23) * alpha,
            outputColour * 0.70, 0.55);
    float protect = 1.0 - mask.r;
    fragColor = vec4(min(outputColour, vec3(alpha)) * protect,
        alpha * protect) * qt_Opacity;
}
