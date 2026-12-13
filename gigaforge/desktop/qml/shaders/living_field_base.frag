#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float aspect;
    vec4 routeHeaderX;
    vec4 routeHeaderY;
    vec4 routeComposerX;
    vec4 routeComposerY;
    vec4 routeNetworkX;
    vec4 routeNetworkY;
    vec4 routeContextX;
    vec4 routeContextY;
};

float cubic(vec4 controls, float t)
{
    float inverseT = 1.0 - t;
    return inverseT * inverseT * inverseT * controls.x
        + 3.0 * inverseT * inverseT * t * controls.y
        + 3.0 * inverseT * t * t * controls.z
        + t * t * t * controls.w;
}

float cubicDerivative(vec4 controls, float t)
{
    float inverseT = 1.0 - t;
    return 3.0 * inverseT * inverseT * (controls.y - controls.x)
        + 6.0 * inverseT * t * (controls.z - controls.y)
        + 3.0 * t * t * (controls.w - controls.z);
}

void main()
{
    float row = floor(qt_TexCoord0.y * 4.0);
    vec4 controlsX = row < 0.5 ? routeHeaderX
        : row < 1.5 ? routeComposerX
        : row < 2.5 ? routeNetworkX : routeContextX;
    vec4 controlsY = row < 0.5 ? routeHeaderY
        : row < 1.5 ? routeComposerY
        : row < 2.5 ? routeNetworkY : routeContextY;
    float t = qt_TexCoord0.x;
    float firstX = controlsX.x;
    float span = controlsX.w - firstX;
    float x = firstX + span * t;
    float y = cubic(controlsY, t);
    float tangentY = cubicDerivative(controlsY, t);
    vec2 tangent = vec2(span * aspect, tangentY);
    vec2 normal = vec2(-tangent.y, tangent.x)
        / max(length(tangent), 0.0001);

    fragColor = vec4(x, y, normal * 0.5 + 0.5) * qt_Opacity;
}
