#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float phase;
    float energy;
    float fieldIntensity;
    float aspect;
    vec2 viewportSize;
    float detailLevel;
    vec4 renderBudget;
    vec4 visualFlow;
    vec4 visualLight;
    vec4 visualStructure;
    vec4 visualResponse;
    vec4 visualAttention;
    vec4 visualAnatomy;
    vec4 visualAether;
    vec4 visualSystem;
    vec4 visualSculpt;
    vec4 visualAdvanced;
    vec4 visualFiber;
    vec4 featureFlags;
    vec2 profileSettings;
    float caustics;
    float lightScale;
    float spectralBalance;
    float choreographyEnabled;
    float magnetStrength;
    float visualThemeMode;
    float topologyMode;
    vec4 energyColor;
    vec4 secondaryColor;
    vec4 tertiaryColor;
    vec4 fourthColor;
    vec4 fifthColor;
    vec4 stateColor;
    vec2 pointer;
    float pointerStrength;
    vec4 focusWell;
    vec4 interaction0;
    vec4 interaction1;
    vec4 interaction2;
    vec4 routeHeaderX;
    vec4 routeComposerX;
    vec4 routeNetworkX;
    vec4 routeContextX;
    vec4 routeEnabled;
};

layout(binding = 1) uniform sampler2D forceTexture;
layout(binding = 2) uniform sampler2D routeBaseTexture;

float line(float distanceToCurve, float width)
{
    float normalized = distanceToCurve / max(width, 0.0001);
    return exp(-normalized * normalized);
}

float interactionGlow(vec2 uv, vec4 interaction)
{
    if (interaction.w <= 0.001)
        return 0.0;
    vec2 delta = (uv - interaction.xy) * vec2(max(0.65, aspect), 1.0);
    float distanceToInteraction = length(delta);
    float radius = max(interaction.z, 0.0001);
    float halo = exp(-pow(distanceToInteraction / radius * 1.7, 2.0)) * 0.16;
    float rings = 0.0;
    for (int ring = 0; ring < 3; ++ring) {
        float ringIndex = float(ring);
        float radiusOffset = 0.24 + ringIndex * 0.13
            + sin(phase * 1.2 + ringIndex + interaction.x * aspect * 0.01)
                * 0.035;
        float ringDistance = abs(distanceToInteraction / radius - radiusOffset);
        rings += line(ringDistance, 0.018) * (0.8 - ringIndex * 0.16);
    }
    return interaction.w * (halo + rings * 0.08);
}

float flowCurve(float x, float base, float lane, float phaseOffset)
{
    float u = clamp(x, 0.0, 1.0);
    vec4 fieldForce = texture(forceTexture, vec2(u, base));
    float pointerForce = fieldForce.r * 1.65;
    float pointerSpin = (fieldForce.g - 0.5) * 8.0;
    float horizontalShift = (fieldForce.b - 0.5) * 44.0
        / max(1.0, viewportSize.x);
    float verticalShift = (fieldForce.a - 0.5) * 44.0
        / max(1.0, viewportSize.y);
    u = clamp(u - horizontalShift, 0.0, 1.0);
    float seed = lane;
    float across = clamp(lane * 0.24, -1.0, 1.0);
    float env = 0.20 + 0.91 * pow(max(0.0, sin(3.14159265 * u)), 0.82);
    float curvature = clamp(visualFlow.y * visualSculpt.x, 0.0, 1.5);
    float width = 0.045 * clamp(visualFlow.x, 0.30, 1.8)
        * (1.02 + 0.29 * sin(u * 8.0 + seed + phase * 0.13));
    float twist = 0.23 + 1.05 * curvature
        * cos(u * 3.14159265 * (2.65 + mod(abs(seed), 3.0) * 0.39)
            + seed * 0.37 + phase * (0.19 + energy * 0.04) + phaseOffset * 0.38);
    float ripple = sin(u * (10.6 + visualFlow.w * 0.7)
            + phase * 0.52 + seed * 0.91) * 0.30
        + sin(u * 20.0 - phase * 0.31 + seed) * 0.13
        + sin(u * 31.0 + phase * 0.20) * 0.06;
    float harmony = visualResponse.x * 0.6666667 * sin(3.14159265 * u)
        * (0.55 * sin(u * 12.0 - phase * 0.40 + across * 2.4)
            + 0.24 * sin(u * 23.0 + phase * 0.28 + across * 4.0));
    float fold = visualAether.x * 0.6666667 * pow(sin(3.14159265 * u), 2.0)
        * (0.34 * sin(u * 7.5 - phase * 0.32 + seed * 0.45)
            + 0.25 * across * cos(u * 11.5 + phase * 0.24 + seed * 0.19));
    float bend = curvature * (ripple
        + 0.15 * sin(across * 6.1 + u * 19.0 + phase * 0.72 + phaseOffset * 0.65)
        + 0.06 * cos(across * 9.6 - u * (23.0 + visualFlow.w)
            + phase * 0.37));
    float offset = width * env * (across * twist + fold
        + 0.24 * harmony + bend);
    offset += width * pointerForce * (0.10 * sin(u * 16.0 + phase * 1.1 + pointerSpin)
        + 0.07 * cos(u * 24.0 - phase * 0.7 + pointerSpin));
    float signature = featureFlags.y * sin(3.14159265 * u)
        * 0.12 * sin(u * 23.0 + phase * 0.9 + across * 1.8);
    offset = mix(offset, offset * sin(3.14159265 * u), featureFlags.y) + width * env * signature;
    float focusScale = mix(0.64, 1.0, step(0.5, profileSettings.x));
    float immersionScale = mix(1.0, 1.18, step(1.5, profileSettings.x));
    float topologyBend = topologyMode < 0.5
        ? 0.0 : sin(u * (topologyMode < 1.5 ? 6.28318 : 12.56636)
            + phaseOffset + phase * 0.12) * visualAnatomy.w * 0.008;
    float depth = visualLight.z * width * sin(3.14159265 * u)
        * (across * sin(u * 13.4 - phase * 0.61 + seed * 0.57)
            + 0.21 * cos(u * 21.0 + phase * 0.42 + seed));
    float perspective = 420.0 / max(250.0, 420.0 - depth * 700.0);
    float fluid = visualLight.w * sin(3.14159265 * u) * 0.008
        * (cos(u * 6.0 - phase * 0.32) * 0.73
            + cos(u * 4.0 + phase * 0.24) * 0.68);
    return base + (offset * perspective - depth * 0.10)
        * focusScale * immersionScale + fluid + topologyBend + verticalShift;
}

void addSceneRoute(inout float fibers, inout vec3 color, vec2 uv,
    vec4 controlsX, float row, float width, float strength, float seed, vec3 tint)
{
    float firstX = controlsX.x;
    float span = max(0.0001, controlsX.w - firstX);
    float t = clamp((uv.x - firstX) / span, 0.0, 1.0);
    float gate = smoothstep(firstX, firstX + 0.012, uv.x)
        * (1.0 - smoothstep(controlsX.w - 0.012, controlsX.w, uv.x));
    if (gate <= 0.001 || strength <= 0.001)
        return;

    vec4 routeBase = texture(routeBaseTexture, vec2(t, row));
    vec2 normal = routeBase.zw * 2.0 - 1.0;
    float baseDistance = abs(dot((uv - routeBase.xy)
        * vec2(max(0.65, aspect), 1.0), normal));
    if (baseDistance > width * 1.35 + 40.0 / max(1.0, viewportSize.y))
        return;
    vec4 fieldForce = texture(forceTexture, routeBase.xy);
    float pointerForce = fieldForce.r * 1.65;
    float pointerSpin = (fieldForce.g - 0.5) * 8.0;
    vec2 magneticShift = (fieldForce.ba - 0.5) * 44.0
        / max(viewportSize, vec2(1.0));
    float env = 0.20 + 0.91 * pow(max(0.0, sin(3.14159265 * t)), 0.82);
    float curvature = clamp(visualFlow.y * visualSculpt.x, 0.0, 1.5);
    float routeWidth = width * clamp(visualFlow.x, 0.30, 1.8)
        * (1.02 + 0.29 * sin(t * 8.0 + seed + phase * 0.13));
    float twist = 0.23 + 1.05 * curvature
        * cos(t * 3.14159265 * (2.65 + mod(abs(seed), 3.0) * 0.39)
            + seed * 0.37 + phase * (0.19 + energy * 0.04));
    float ripple = sin(t * (10.6 + visualFlow.w * 0.7)
            + phase * 0.52 + seed * 0.91) * 0.30
        + sin(t * 20.0 - phase * 0.31 + seed) * 0.13
        + sin(t * 31.0 + phase * 0.20) * 0.06;
    float harmony = visualResponse.x * 0.6666667 * sin(3.14159265 * t)
        * (0.55 * sin(t * 12.0 - phase * 0.40)
            + 0.24 * sin(t * 23.0 + phase * 0.28));
    float fold = visualAether.x * 0.6666667 * pow(sin(3.14159265 * t), 2.0)
        * (0.34 * sin(t * 7.5 - phase * 0.32 + seed * 0.45)
            + 0.25 * cos(t * 11.5 + phase * 0.24 + seed * 0.19));
    float depth = visualLight.z * routeWidth * sin(3.14159265 * t)
        * (0.21 * cos(t * 21.0 + phase * 0.42 + seed));
    float perspective = 420.0 / max(250.0, 420.0 - depth * 700.0);
    float fluidAngle = routeBase.x * aspect + routeBase.y * 0.73 - phase * 0.32;
    float fluidAngle2 = routeBase.y - routeBase.x * aspect * 0.61 + phase * 0.24;
    vec2 fluid = visualLight.w * sin(3.14159265 * t) * 8.0
        / max(1.0, viewportSize.y)
        * vec2(cos(fluidAngle) * 0.73 + cos(fluidAngle2) * 0.68,
            -cos(fluidAngle) + cos(fluidAngle2) * 0.61 * 0.68);
    vec2 center = routeBase.xy + magneticShift + fluid;
    float centerDistance = abs(dot((uv - center) * vec2(max(0.65, aspect), 1.0),
        normal));
    float fade = smoothstep(0.0, 0.035, t) * (1.0 - smoothstep(0.96, 1.0, t));
    float strata = line(centerDistance, max(9.0 / viewportSize.y,
        routeWidth * 0.78)) * 0.035
        + line(centerDistance, max(3.0 / viewportSize.y,
            routeWidth * 0.24)) * 0.07;
    fibers += strata * gate * fade * strength;
    color += tint * strata * gate * fade * strength;

    float routeDetail = detailLevel * clamp(visualSculpt.z, 0.0, 1.5);
    float routeFiberBudget = clamp(renderBudget.x, 0.25, 1.0);
    int laneCount = int(max(3.0, min(9.0,
        (4.0 + routeDetail * 5.0) * routeFiberBudget
            * clamp(visualFlow.z, 0.3, 1.5))));
    for (int index = 0; index < 9; ++index) {
        if (index >= laneCount)
            continue;
        float lane = float(index) / max(1.0, float(laneCount - 1)) * 2.0 - 1.0;
        float across = lane * 0.24;
        float laneTwist = 0.23 + 1.05 * curvature
            * cos(t * 3.14159265
                * (2.65 + mod(abs(seed), 3.0) * 0.39)
                + seed * 0.37 + phase * (0.19 + energy * 0.04) + across * 0.38);
        float laneHarmonic = visualResponse.x * 0.6666667 * sin(3.14159265 * t)
            * (0.55 * sin(t * 12.0 - phase * 0.40 + across * 2.4)
                + 0.24 * sin(t * 23.0 + phase * 0.28 + across * 4.0));
        float laneFold = visualAether.x * 0.6666667
            * pow(sin(3.14159265 * t), 2.0)
            * (0.34 * sin(t * 7.5 - phase * 0.32 + seed * 0.45)
                + 0.25 * across * cos(t * 11.5 + phase * 0.24 + seed * 0.19));
        float offset = routeWidth * env
            * (lane * laneTwist + laneFold + 0.24 * laneHarmonic
                + curvature * (ripple + 0.15 * sin(across * 6.1
                    + t * 19.0 + phase * 0.72)
                    + 0.06 * cos(across * 9.6
                        - t * (23.0 + visualFlow.w) + phase * 0.37)));
        offset += routeWidth * pointerForce
            * (0.10 * sin(t * 16.0 + phase * 1.1 + pointerSpin)
                + 0.07 * cos(t * 24.0 - phase * 0.7 + pointerSpin));
        offset = offset * perspective - depth * 0.10;
        vec2 point = center + vec2(normal.x / max(0.65, aspect), normal.y) * offset;
        float distanceToLane = abs(dot((uv - point)
            * vec2(max(0.65, aspect), 1.0), normal));
        float hot = mod(float(index), 5.0) < 0.5 ? 1.0 : 0.0;
        float laneWidth = mix(0.58, 1.32, hot) / max(1.0, viewportSize.y);
        float core = line(distanceToLane, laneWidth) * mix(0.18, 0.62, hot);
        float halo = line(distanceToLane, laneWidth * 3.4) * 0.10;
        float strengthScale = strength * fade * gate
            * (0.60 + 0.40 * sin(3.14159265 * t));
        fibers += (core + halo) * strengthScale;
        color += tint * (core * 0.9 + halo * 0.28) * strengthScale;
    }
}

void main()
{
    vec2 uv = qt_TexCoord0;
    float x = uv.x;
    float fiberBudget = clamp(renderBudget.x, 0.25, 1.0);
    float particleBudget = clamp(renderBudget.y, 0.20, 1.0);
    float opticsBudget = clamp(renderBudget.z * max(0.20, visualSculpt.w), 0.20, 1.0);
    float qualityDetail = detailLevel * clamp(visualSculpt.z, 0.0, 1.5);
    float anatomyBudget = clamp(renderBudget.w, 0.20, 1.0);
    vec3 spectral = mix(energyColor.rgb, secondaryColor.rgb, smoothstep(0.12, 0.32, x));
    spectral = mix(spectral, tertiaryColor.rgb, smoothstep(0.32, 0.54, x));
    spectral = mix(spectral, fourthColor.rgb, smoothstep(0.54, 0.76, x));
    spectral = mix(spectral, fifthColor.rgb, smoothstep(0.76, 0.94, x));

    float fibers = 0.0;
    vec3 color = vec3(0.0);
    float focusCalm = profileSettings.x < 0.5
        ? mix(1.0, 0.48, clamp(visualAttention.z, 0.0, 1.5) / 1.5) : 1.0;
    float upperGate = smoothstep(0.45, 0.55, x);
    float lowerGate = smoothstep(0.015, 0.16, x);
    int upperCount = int(max(3.0, (4.0 + qualityDetail * 5.0)
        * fiberBudget * clamp(visualFlow.z, 0.3, 1.5)
        * clamp(visualFiber.y, 0.3, 1.5)
        * (1.0 + clamp(visualSculpt.y, 0.0, 1.0) * 0.35)));
    int lowerCount = int(max(3.0, (4.0 + qualityDetail * 3.0)
        * fiberBudget * clamp(visualFlow.z, 0.3, 1.5)
        * clamp(visualFiber.y, 0.3, 1.5)
        * (1.0 + clamp(visualSculpt.y, 0.0, 1.0) * 0.35)));

    // Braided upper and lower currents carry the reference palette around the
    // workspace edges; LOD reduces strand count before shrinking the field.
    for (int index = 0; index < 9; ++index) {
        float lane = float(index) - (float(upperCount) - 1.0) * 0.5;
        float lanePhase = lane * 0.12;
        float laneFade = 0.72 + 0.28 * sin(float(index) * 2.13 + phase * 0.17);

        if (index < upperCount) {
            float upperY = flowCurve(x, 0.17, lane, lanePhase);
            float upperDistance = abs(uv.y - upperY);
            float upperCore = line(upperDistance, 0.00135) * 0.84
                + line(upperDistance, 0.0032) * 0.33;
            float upperGlow = line(upperDistance, 0.0135) * 0.23;
            float upperStrength = upperGate * laneFade * fiberBudget * focusCalm
                * (0.8 + 0.2 * featureFlags.y)
                * mix(0.45, 1.0, clamp(visualFiber.x / 1.5, 0.0, 1.0));
            fibers += (upperCore + upperGlow) * upperStrength;
            color += spectral * (upperCore * 0.92 + upperGlow * 0.28) * upperStrength;

            float beadX = fract(phase * 0.054 * mix(0.35, 1.0, visualSystem.y)
                + float(index) * 0.137);
            float beadY = flowCurve(beadX, 0.17, lane, lanePhase);
            float beadDistance = pow((x - beadX) * 68.0, 2.0)
                + pow((uv.y - beadY) * 88.0, 2.0);
            float bead = exp(-beadDistance) * upperGate;
            float photonCore = exp(-pow((x - beadX) * 150.0, 2.0)
                - pow((uv.y - beadY) * 180.0, 2.0)) * upperGate;
            fibers += (bead * 0.20 + photonCore * 0.34)
                * particleBudget * featureFlags.w;
            color += mix(secondaryColor.rgb, tertiaryColor.rgb, smoothstep(0.52, 0.92, beadX))
                * bead * 0.58 * particleBudget * visualAttention.y
                + vec3(0.72, 0.92, 1.0) * photonCore * 0.64
                    * particleBudget * featureFlags.w;
        }

        if (index < lowerCount) {
            float lowerLane = lane * 0.78;
            float lowerY = 0.99
                + flowCurve(x, 0.0, lowerLane, lanePhase + 2.37) * 0.56;
            float lowerDistance = abs(uv.y - lowerY);
            float lowerCore = line(lowerDistance, 0.00145) * 0.68
                + line(lowerDistance, 0.0035) * 0.25;
            float lowerGlow = line(lowerDistance, 0.015) * 0.19;
            float lowerStrength = lowerGate * laneFade * 0.88 * fiberBudget;
            fibers += (lowerCore + lowerGlow) * lowerStrength;
            color += spectral * (lowerCore * 0.92 + lowerGlow * 0.27) * lowerStrength;

            float beadX = fract(phase * 0.041 + float(index) * 0.193 + 0.31);
            float beadY = 0.99
                + flowCurve(beadX, 0.0, lowerLane, lanePhase + 2.37) * 0.56;
            float bead = exp(-pow((x - beadX) * 31.0, 2.0)
                - pow((uv.y - beadY) * 42.0, 2.0)) * lowerGate;
            fibers += bead * 0.28;
            color += mix(energyColor.rgb, secondaryColor.rgb, smoothstep(0.15, 0.68, beadX))
                * bead * 0.88;
        }
    }

    float midGate = smoothstep(0.06, 0.18, x)
        * (1.0 - smoothstep(0.84, 0.96, x)) * step(0.50, qualityDetail)
        * fiberBudget * focusCalm * featureFlags.x;
    for (int index = 0; index < 4; ++index) {
        float lane = float(index) - 1.5;
        float midY = flowCurve(x, 0.50, lane * 0.56, lane * 0.12 + 1.13);
        float midDistance = abs(uv.y - midY);
        float midCore = line(midDistance, 0.0017) * 0.42;
        float midGlow = line(midDistance, 0.011) * 0.12;
        float strength = midGate * (0.72 + 0.28 * float(index) / 3.0);
        fibers += (midCore + midGlow) * strength;
        color += mix(secondaryColor.rgb, tertiaryColor.rgb, smoothstep(0.61, 0.92, x))
            * (midCore * 0.8 + midGlow * 0.24) * strength;
    }

    vec2 coreOffset = (uv - vec2(0.77, 0.19)) * vec2(max(0.65, aspect), 1.0);
    float coreDistance = length(coreOffset);
    float coreAngle = atan(coreOffset.y, coreOffset.x);
    float orbital = 0.0;
    vec3 orbitalColor = vec3(0.0);
    for (int index = 0; index < 3; ++index) {
        float ring = float(index);
        float ringBudget = (1.0 - step(ceil(3.0 * opticsBudget), ring))
            * featureFlags.z;
        float radius = 0.105 + ring * 0.031;
            float warp = sin(coreAngle * 2.0 + phase * 0.22 + ring * 1.7)
                * 0.008 * visualLight.z * visualAnatomy.y * visualAether.y;
        float distanceToRing = abs(coreDistance - radius - warp);
        float ringCore = line(distanceToRing, 0.00165) * 0.34;
        float ringGlow = line(distanceToRing, 0.0065) * 0.12
            * visualAdvanced.z * visualAether.w;
        float ringGate = 0.82 + 0.18 * sin(coreAngle * 1.7 - phase * 0.11 + ring);
        vec3 ringColor = mix(secondaryColor.rgb, tertiaryColor.rgb,
            0.5 + 0.5 * sin(coreAngle + ring * 1.9));
        orbital += (ringCore + ringGlow) * ringGate * ringBudget;
        orbitalColor += ringColor * (ringCore * 0.86 + ringGlow * 0.28)
            * ringGate * ringBudget;
    }
    float orbitPhase = phase * 0.21 * (0.65 + visualAdvanced.w * 0.35);
    vec2 orbitSparkA = vec2(0.77 + cos(orbitPhase) * 0.105 / max(0.65, aspect),
        0.19 + sin(orbitPhase) * 0.105);
    vec2 orbitSparkB = vec2(0.77 + cos(orbitPhase + 3.14159265) * 0.105 / max(0.65, aspect),
        0.19 + sin(orbitPhase + 3.14159265) * 0.105);
    float orbitSpark = exp(-dot((uv - orbitSparkA) * vec2(max(0.65, aspect), 1.0),
        (uv - orbitSparkA) * vec2(max(0.65, aspect), 1.0)) * 1500.0);
    float orbitSpark2 = exp(-dot((uv - orbitSparkB) * vec2(max(0.65, aspect), 1.0),
        (uv - orbitSparkB) * vec2(max(0.65, aspect), 1.0)) * 1800.0);

    // A few curved edge tendrils echo the reference's branching flow. Their
    // gates keep bright filaments at the margins of the readable workspace.
    float edgeGate = smoothstep(0.57, 0.70, uv.y)
        * (1.0 - smoothstep(0.93, 1.03, uv.y));
    float leftGate = (1.0 - smoothstep(0.22, 0.34, x)) * edgeGate;
    float rightGate = smoothstep(0.70, 0.84, x) * edgeGate;
    int edgeCount = int(max(2.0, (3.0 + qualityDetail * 2.0)
        * anatomyBudget * clamp(visualStructure.x * visualAdvanced.y
            * visualFiber.y, 0.0, 1.5)));
    float edgeEnergy = 0.0;
    vec3 edgeColor = vec3(0.0);
    for (int index = 0; index < 5; ++index) {
        if (index < edgeCount) {
            float lane = float(index) - (float(edgeCount) - 1.0) * 0.5;
            float bend = sin(uv.y * 8.0 + phase * 0.20 + lane * 0.47) * 0.026
                + sin(uv.y * 16.0 - phase * 0.15 + lane * 0.73) * 0.009;
            float leftX = 0.035 + lane * 0.016 + bend;
            float rightX = 0.965 - lane * 0.016 - bend;
            float leftDistance = abs(x - leftX);
            float rightDistance = abs(x - rightX);
            float leftCore = line(leftDistance, 0.0015) * 0.34
                + line(leftDistance, 0.0035) * 0.13;
            float rightCore = line(rightDistance, 0.0015) * 0.30
                + line(rightDistance, 0.0035) * 0.11;
            float leftGlow = line(leftDistance, 0.010) * 0.105;
            float rightGlow = line(rightDistance, 0.010) * 0.09;
            float strandGate = 0.72 + 0.28 * sin(float(index) * 2.0 + phase * 0.16);
            edgeEnergy += ((leftCore + leftGlow) * leftGate
                + (rightCore + rightGlow) * rightGate) * strandGate * anatomyBudget;
            edgeColor += (energyColor.rgb * (leftCore * 0.78 + leftGlow * 0.24) * leftGate
                + mix(secondaryColor.rgb, tertiaryColor.rgb, 0.45)
                    * (rightCore * 0.78 + rightGlow * 0.24) * rightGate)
                    * strandGate * anatomyBudget;
        }
    }

    float coreEvolution = 0.85 + 0.15 * sin(phase * 0.31 + coreAngle * 1.4)
        * visualAdvanced.w;
    float halo = exp(-dot(coreOffset, coreOffset) * 31.0) * coreEvolution;
    float distantHalo = exp(-dot(coreOffset, coreOffset) * 8.5) * coreEvolution;
    vec2 sideOffset = (uv - vec2(0.95, 0.70)) * vec2(max(0.65, aspect), 1.0);
    float sideGlow = exp(-dot(sideOffset, sideOffset) * 34.0)
        * step(0.48, qualityDetail) * visualAether.z;
    vec2 pointerOffset = (uv - pointer) * vec2(max(0.65, aspect), 1.0);
    float pointerGlow = exp(-dot(pointerOffset, pointerOffset) * 30.0) * pointerStrength;
    vec2 focusOffset = (uv - focusWell.xy) * vec2(max(0.65, aspect), 1.0);
    float focusAngle = atan(focusOffset.y, focusOffset.x);
    float focusStrength = focusWell.w * magnetStrength
        * visualSystem.w * visualAttention.w;
    float focusRings = 0.0;
    for (int ring = 0; ring < 3; ++ring) {
        float ringIndex = float(ring);
        vec2 ringRadius = focusWell.z * vec2(0.55 + ringIndex * 0.15,
            0.38 + ringIndex * 0.13);
        float normalizedRadius = length(focusOffset / max(ringRadius, vec2(0.0001)));
        float arc = 0.5 + 0.5 * sin(focusAngle * 1.6
            + phase * 0.12 + ringIndex * 0.55);
        focusRings += line(abs(normalizedRadius - 1.0), 0.018)
            * arc * (0.8 - ringIndex * 0.12);
    }
    float interactionEnergy = interactionGlow(uv, interaction0)
        + interactionGlow(uv, interaction1) + interactionGlow(uv, interaction2);

    float pulseX = fract(phase * 0.055 + 0.48);
    float pulseY = flowCurve(pulseX, 0.17, 0.0, 0.0);
    float pulse = exp(-pow((x - pulseX) * 23.0, 2.0)
        - pow((uv.y - pulseY) * 31.0, 2.0)) * upperGate;

    float bloom = (halo * (0.10 + energy * 0.09) + distantHalo * 0.035
        + sideGlow * 0.052 + focusRings * focusStrength * 0.08
        + interactionEnergy * 0.12)
        * opticsBudget * visualLight.y * visualLight.x;
    float causticGlint = caustics * exp(-pow(sin(coreAngle * 5.0
        - phase * 0.43) * coreDistance * 11.0, 2.0)) * halo;
    addSceneRoute(fibers, color, uv, routeHeaderX, 0.125,
        30.0 / max(1.0, viewportSize.y), routeEnabled.x, 1.0,
        mix(energyColor.rgb, secondaryColor.rgb, smoothstep(0.2, 0.8, x)));
    addSceneRoute(fibers, color, uv, routeComposerX, 0.375,
        8.0 / max(1.0, viewportSize.y), routeEnabled.y, 3.0,
        mix(tertiaryColor.rgb, energyColor.rgb, smoothstep(0.1, 0.9, x)));
    addSceneRoute(fibers, color, uv, routeNetworkX, 0.625,
        4.2 / max(1.0, viewportSize.y), routeEnabled.z, 7.0,
        mix(secondaryColor.rgb, tertiaryColor.rgb, smoothstep(0.35, 0.86, x)));
    addSceneRoute(fibers, color, uv, routeContextX, 0.875,
        3.5 / max(1.0, viewportSize.y), routeEnabled.w, 9.0,
        mix(energyColor.rgb, secondaryColor.rgb, smoothstep(0.28, 0.76, x)));
    fibers += bloom + pulse * 0.42 + pointerGlow * 0.23 * opticsBudget
        + orbital * 0.68 + (orbitSpark + orbitSpark2) * 0.30 * opticsBudget
        + edgeEnergy + causticGlint * 0.2;
    color += energyColor.rgb * halo * 0.085 * opticsBudget * visualLight.x;
    color += mix(secondaryColor.rgb, tertiaryColor.rgb, 0.5)
        * sideGlow * 0.12 * opticsBudget * visualResponse.z;
    color += spectral * distantHalo * 0.06 * opticsBudget * visualStructure.w;
    color += tertiaryColor.rgb * pulse * 0.82 * visualStructure.w;
    color += secondaryColor.rgb * pointerGlow * 0.40 * opticsBudget;
    color += stateColor.rgb * halo * 0.018 * visualSystem.x;
    color += stateColor.rgb * focusRings * focusStrength * 0.12;
    color += mix(stateColor.rgb, secondaryColor.rgb, 0.35)
        * interactionEnergy * 0.40;
    color += orbitalColor * 0.72 * visualResponse.w;
    color += secondaryColor.rgb * orbitSpark * 0.48
        + tertiaryColor.rgb * orbitSpark2 * 0.42;
    color += edgeColor;

    float alpha = clamp(fibers * fieldIntensity * visualAttention.x
        * visualAnatomy.z, 0.0, 0.68);
    float chromaticMix = clamp(visualStructure.z * 0.30, 0.0, 0.30);
    color = mix(color, color.brg, chromaticMix * profileSettings.y);
    color += spectral * causticGlint * 0.18;
    color *= lightScale * mix(0.72, 1.0, spectralBalance);
    if (visualThemeMode > 0.5)
        color = mix(color, vec3(0.72, 0.86, 1.0) * max(color.r, max(color.g, color.b)),
            0.22);
    else if (visualThemeMode < -0.5)
        color *= 0.84;
    fragColor = vec4(color * qt_Opacity, alpha * qt_Opacity);
}
