#version 450
// Android port: Zero FG (gfx_vk_zfg.inc), step 3: each motion vector becomes the one of its 3x3 neighbours that is nearest to all of them, which takes out single wrong ones
// and keeps the edge between two motions
layout(set = 0, binding = 2) uniform sampler2D motion;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec2 o;
void main() {
    vec2 step = 1.0 / vec2(textureSize(motion, 0)), v[9]; float least = 1.0e9;
    for (int i = 0; i < 9; i++) v[i] = textureLod(motion, uv + (vec2(i % 3, i / 3) - 1.0) * step, 0.0).xy;
    o = v[4];
    for (int i = 0; i < 9; i++) { float s = i == 4 ? -0.5 : 0.0; for (int j = 0; j < 9; j++) s += distance(v[i], v[j]); if (s < least) { least = s; o = v[i]; } }
}
