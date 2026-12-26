#version 450
layout(location = 0) in vec2 uv;
layout(location = 1) in vec2 at;
layout(location = 2) flat in vec3 shape;
layout(location = 3) flat in vec4 col;
layout(location = 0) out vec4 color;
layout(set = 0, binding = 0) uniform sampler2D tex;   // the letters' coverage (hud.h hud_atlas)
void main() {
    float a = textureLod(tex, uv, 0.0).r;
    if (shape.z >= 0.0) { vec2 d = abs(at) - shape.xy + shape.z; a = clamp(0.5 - (length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - shape.z), 0.0, 1.0); }
    color = vec4(col.rgb, col.a * a);
}
