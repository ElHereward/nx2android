#version 450
// Android port: Zero FG (gfx_vk_zfg.inc), step 1: the frame's brightness at a quarter of its size, near what the eye sees (lin 1: the sampler gives linear light).
// Red counts more than for the eye: a pink hill in front of a light blue sky has an edge then
layout(set = 0, binding = 0) uniform sampler2D frame;
layout(push_constant) uniform P { vec2 px; float texel, lvl, mode, t, lin, pad; } p;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec4 o;
void main() {
    vec3 c = textureLod(frame, uv + vec2(-1, -1) * p.px, 0.0).rgb + textureLod(frame, uv + vec2(1, -1) * p.px, 0.0).rgb +
             textureLod(frame, uv + vec2(-1, 1) * p.px, 0.0).rgb + textureLod(frame, uv + vec2(1, 1) * p.px, 0.0).rgb;
    float y = dot(c * 0.25, vec3(0.5, 0.4, 0.1));
    o = vec4(p.lin > 0.5 ? sqrt(max(y, 0.0)) : y);
}
