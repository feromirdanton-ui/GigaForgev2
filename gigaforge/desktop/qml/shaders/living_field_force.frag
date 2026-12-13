#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float phase;
    float aspect;
    vec2 viewportSize;
    vec2 pointer;
    float pointerStrength;
    float pointerRadius;
    float magnetStrength;
    vec4 visualFlow;
    vec4 visualAttention;
    vec4 visualSystem;
    vec4 focusWell;
    vec4 interaction0;
    vec4 interaction1;
    vec4 interaction2;
    vec4 interaction3;
    vec4 interaction4;
    vec4 interaction5;
    vec4 interaction6;
    vec4 interaction7;
};

vec2 forceAt(vec2 position, vec4 interaction)
{
    vec2 delta = (position - interaction.xy) * vec2(max(0.65, aspect), 1.0);
    float distanceToInteraction = length(delta);
    float radius = max(interaction.z, 0.0001);
    float falloff = max(0.0, 1.0 - distanceToInteraction / radius);
    return vec2(
        falloff * falloff * interaction.w,
        sin(distanceToInteraction / radius * 104.0 * 0.075 + phase * 0.7)
            * falloff * interaction.w
    );
}

void main()
{
    vec2 position = qt_TexCoord0;
    vec2 pointerDelta = (position - pointer) * vec2(max(0.65, aspect), 1.0);
    float pointerDistance = length(pointerDelta);
    float normalizedRadius = max(pointerRadius, 0.0001);
    float pointerFalloff = max(0.0, 1.0 - pointerDistance / normalizedRadius);
    float pointerActive = step(0.001, pointerStrength);
    float pointerWeight = 0.5 + pointerStrength * 0.65;
    float amplitude = pointerFalloff * pointerFalloff
        * pointerActive * pointerWeight * visualAttention.w;
    float spin = sin(pointerDistance / normalizedRadius * 104.0 * 0.075 + phase * 0.7)
        * pointerFalloff * pointerWeight * pointerActive;

    vec2 interaction = forceAt(position, interaction0)
        + forceAt(position, interaction1)
        + forceAt(position, interaction2)
        + forceAt(position, interaction3)
        + forceAt(position, interaction4)
        + forceAt(position, interaction5)
        + forceAt(position, interaction6)
        + forceAt(position, interaction7);
    amplitude = min(1.65, (amplitude + interaction.x) * visualFlow.w);
    spin += interaction.y;

    vec2 focusDelta = focusWell.xy - position;
    float focusDistance = length(focusDelta * vec2(max(0.65, aspect), 1.0));
    float focusRadius = max(focusWell.z, 0.0001);
    float focusFalloff = max(0.0,
        1.0 - focusDistance * focusDistance / (focusRadius * focusRadius));
    float focusForce = focusFalloff * focusFalloff * focusWell.w
        * magnetStrength * visualSystem.w * visualAttention.w * 0.28;
    vec2 magneticShift = clamp(focusDelta * focusForce,
        vec2(-22.0) / max(viewportSize, vec2(1.0)),
        vec2(22.0) / max(viewportSize, vec2(1.0)));

    fragColor = vec4(
        clamp(amplitude / 1.65, 0.0, 1.0),
        clamp(0.5 + spin / 8.0, 0.0, 1.0),
        clamp(0.5 + magneticShift.x * viewportSize.x / 44.0, 0.0, 1.0),
        clamp(0.5 + magneticShift.y * viewportSize.y / 44.0, 0.0, 1.0)
    ) * qt_Opacity;
}
