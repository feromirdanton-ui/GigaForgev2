#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float phase;
    float energy;
    float aspect;
    vec4 accentColor;
    vec4 secondaryColor;
};

float softLine(float distanceToLine, float width)
{
    float normalized = distanceToLine / max(width, 0.0001);
    return exp(-normalized * normalized);
}

void main()
{
    vec2 uv = qt_TexCoord0;
    vec2 position = (uv - vec2(0.5)) * vec2(max(0.65, aspect), 1.0);
    float radius = length(position);
    float sphereRadius = 0.39;
    float sphere = 1.0 - smoothstep(sphereRadius - 0.006, sphereRadius + 0.008, radius);
    vec2 spherePosition = position / sphereRadius;
    float depth = sqrt(max(0.0, 1.0 - dot(spherePosition, spherePosition)));
    vec3 normal = normalize(vec3(spherePosition, depth));
    vec3 lightDirection = normalize(vec3(-0.43, -0.50, 0.78));
    float diffuse = max(dot(normal, lightDirection), 0.0);
    float fresnel = pow(1.0 - max(normal.z, 0.0), 2.7);

    float longitude = atan(normal.y, normal.x);
    float latitude = asin(clamp(normal.y, -1.0, 1.0));
    float meridian = softLine(sin(longitude * 7.0 + phase * 0.16 + depth * 2.4), 0.075);
    float parallel = softLine(sin(latitude * 13.0 - phase * 0.12), 0.09);
    float flow = 0.5 + 0.5 * sin(longitude * 2.0 - phase * 0.22 + latitude * 4.0);
    vec3 spectrum = mix(accentColor.rgb, secondaryColor.rgb, 0.26 + flow * 0.62);
    vec3 body = mix(vec3(0.008, 0.035, 0.075), spectrum,
        0.20 + diffuse * 0.48 + energy * 0.13);
    vec3 shell = body * (0.56 + 0.36 * depth)
        + spectrum * (fresnel * 0.68 + (meridian * 0.55 + parallel * 0.38) * 0.16);

    float edge = softLine(radius - sphereRadius, 0.016);
    float outerHalo = exp(-pow(max(0.0, radius - sphereRadius) * 18.0, 2.0))
        * (1.0 - sphere);
    float ringRadius = length(position * vec2(1.0, 2.05));
    float orbitOne = softLine(ringRadius - 0.425, 0.0048);
    float orbitTwo = softLine(ringRadius - 0.505, 0.0034)
        * (0.5 + 0.5 * sin(longitude * 2.0 + phase * 0.10));
    vec2 tilted = mat2(cos(0.24), -sin(0.24), sin(0.24), cos(0.24)) * position;
    float orbitThree = softLine(length(tilted * vec2(1.0, 1.72)) - 0.555, 0.0026);
    float orbit = orbitOne * 0.40 + orbitTwo * 0.29 + orbitThree * 0.20;

    float photons = 0.0;
    vec3 photonColor = vec3(0.0);
    for (int index = 0; index < 4; ++index) {
        float angle = phase * 0.42 + float(index) * 1.5707963;
        vec2 center = vec2(cos(angle) * 0.47, sin(angle) * 0.19);
        vec2 offset = position - center;
        float halo = exp(-dot(offset * vec2(1.0, 2.7), offset * vec2(1.0, 2.7)) * 760.0);
        float spark = exp(-dot(offset * vec2(1.0, 2.7), offset * vec2(1.0, 2.7)) * 6200.0);
        photons += halo * 0.48 + spark * 0.56;
        photonColor += mix(accentColor.rgb, vec3(0.78, 0.91, 1.0), 0.72)
            * (halo * 0.38 + spark * 0.82);
    }

    float alpha = clamp(sphere * 0.88 + edge * 0.34 + outerHalo * 0.16
        + orbit * 0.31 + photons * 0.52, 0.0, 0.98) * qt_Opacity;
    vec3 color = shell * sphere + spectrum * (edge * 0.34 + orbit * 0.34)
        + spectrum * outerHalo * 0.17 + photonColor;
    fragColor = vec4(color * alpha, alpha);
}
