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
    float detailLevel;
    vec4 renderBudget;
    vec4 energyColor;
    vec4 secondaryColor;
    vec4 tertiaryColor;
    vec4 stateColor;
    vec2 pointer;
    float pointerStrength;
};

float line(float distanceToCurve, float width)
{
    float normalized = distanceToCurve / max(width, 0.0001);
    return exp(-normalized * normalized);
}

float flowCurve(float x, float base, float lane, float phaseOffset)
{
    float braid = lane * sin(3.14159265 * x) * 0.012;
    float broad = sin(x * 7.2 + phase * 0.24 + phaseOffset) * 0.052;
    float medium = sin(x * 15.7 - phase * 0.18 + phaseOffset * 1.63) * 0.023;
    float fine = sin(x * 3.3 + phase * 0.12 + phaseOffset * 0.51) * 0.029;
    return base + braid + broad + medium + fine;
}

void main()
{
    vec2 uv = qt_TexCoord0;
    float x = uv.x;
    float fiberBudget = clamp(renderBudget.x, 0.25, 1.0);
    float particleBudget = clamp(renderBudget.y, 0.20, 1.0);
    float opticsBudget = clamp(renderBudget.z, 0.20, 1.0);
    float anatomyBudget = clamp(renderBudget.w, 0.20, 1.0);
    vec3 spectral = mix(energyColor.rgb, secondaryColor.rgb, smoothstep(0.12, 0.56, x));
    spectral = mix(spectral, tertiaryColor.rgb, smoothstep(0.52, 0.91, x) * 0.88);

    float fibers = 0.0;
    vec3 color = vec3(0.0);
    float upperGate = smoothstep(0.45, 0.55, x);
    float lowerGate = smoothstep(0.015, 0.16, x);
    int upperCount = int(max(3.0, (4.0 + detailLevel * 5.0) * fiberBudget));
    int lowerCount = int(max(3.0, (4.0 + detailLevel * 3.0) * fiberBudget));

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
            float upperStrength = upperGate * laneFade * fiberBudget;
            fibers += (upperCore + upperGlow) * upperStrength;
            color += spectral * (upperCore * 0.92 + upperGlow * 0.28) * upperStrength;

            float beadX = fract(phase * 0.054 + float(index) * 0.137);
            float beadY = flowCurve(beadX, 0.17, lane, lanePhase);
            float beadDistance = pow((x - beadX) * 68.0, 2.0)
                + pow((uv.y - beadY) * 88.0, 2.0);
            float bead = exp(-beadDistance) * upperGate;
            float photonCore = exp(-pow((x - beadX) * 150.0, 2.0)
                - pow((uv.y - beadY) * 180.0, 2.0)) * upperGate;
            fibers += (bead * 0.20 + photonCore * 0.34) * particleBudget;
            color += mix(secondaryColor.rgb, tertiaryColor.rgb, smoothstep(0.52, 0.92, beadX))
                * bead * 0.58 * particleBudget
                + vec3(0.72, 0.92, 1.0) * photonCore * 0.64 * particleBudget;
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
        * (1.0 - smoothstep(0.84, 0.96, x)) * step(0.50, detailLevel)
        * fiberBudget;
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
        float ringBudget = 1.0 - step(ceil(3.0 * opticsBudget), ring);
        float radius = 0.105 + ring * 0.031;
        float warp = sin(coreAngle * 2.0 + phase * 0.22 + ring * 1.7) * 0.008;
        float distanceToRing = abs(coreDistance - radius - warp);
        float ringCore = line(distanceToRing, 0.00165) * 0.34;
        float ringGlow = line(distanceToRing, 0.0065) * 0.12;
        float ringGate = 0.82 + 0.18 * sin(coreAngle * 1.7 - phase * 0.11 + ring);
        vec3 ringColor = mix(secondaryColor.rgb, tertiaryColor.rgb,
            0.5 + 0.5 * sin(coreAngle + ring * 1.9));
        orbital += (ringCore + ringGlow) * ringGate * ringBudget;
        orbitalColor += ringColor * (ringCore * 0.86 + ringGlow * 0.28)
            * ringGate * ringBudget;
    }
    float orbitPhase = phase * 0.21;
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
    int edgeCount = int(max(2.0, (3.0 + detailLevel * 2.0) * anatomyBudget));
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

    float halo = exp(-dot(coreOffset, coreOffset) * 31.0);
    float distantHalo = exp(-dot(coreOffset, coreOffset) * 8.5);
    vec2 sideOffset = (uv - vec2(0.95, 0.70)) * vec2(max(0.65, aspect), 1.0);
    float sideGlow = exp(-dot(sideOffset, sideOffset) * 34.0) * step(0.48, detailLevel);
    vec2 pointerOffset = (uv - pointer) * vec2(max(0.65, aspect), 1.0);
    float pointerGlow = exp(-dot(pointerOffset, pointerOffset) * 30.0) * pointerStrength;

    float pulseX = fract(phase * 0.055 + 0.48);
    float pulseY = flowCurve(pulseX, 0.17, 0.0, 0.0);
    float pulse = exp(-pow((x - pulseX) * 23.0, 2.0)
        - pow((uv.y - pulseY) * 31.0, 2.0)) * upperGate;

    float bloom = (halo * (0.10 + energy * 0.09) + distantHalo * 0.035
        + sideGlow * 0.052) * opticsBudget;
    fibers += bloom + pulse * 0.42 + pointerGlow * 0.23 * opticsBudget
        + orbital * 0.68 + (orbitSpark + orbitSpark2) * 0.30 * opticsBudget + edgeEnergy;
    color += energyColor.rgb * halo * 0.085 * opticsBudget;
    color += mix(secondaryColor.rgb, tertiaryColor.rgb, 0.5) * sideGlow * 0.12 * opticsBudget;
    color += spectral * distantHalo * 0.06 * opticsBudget;
    color += tertiaryColor.rgb * pulse * 0.82;
    color += secondaryColor.rgb * pointerGlow * 0.40 * opticsBudget;
    color += stateColor.rgb * halo * 0.018;
    color += orbitalColor * 0.72;
    color += secondaryColor.rgb * orbitSpark * 0.48
        + tertiaryColor.rgb * orbitSpark2 * 0.42;
    color += edgeColor;

    float alpha = clamp(fibers * fieldIntensity, 0.0, 0.68);
    fragColor = vec4(color * qt_Opacity, alpha * qt_Opacity);
}
