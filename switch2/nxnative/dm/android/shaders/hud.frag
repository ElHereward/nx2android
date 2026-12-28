#version 450
layout(location = 0) in vec2 uv;
layout(location = 1) in vec2 at;
layout(location = 2) flat in vec3 shape;
layout(location = 3) flat in vec4 col;
layout(location = 0) out vec4 color;
layout(set = 0, binding = 0) uniform sampler2D tex;   // the letters as a distance field (hud.h, hud_font.bin): 128/255 is the edge
void main() {
    float a;
    if (shape.z < 0.0) a = clamp((textureLod(tex, uv, 0.0).r * 255.0 - 128.0) * shape.x + shape.y + 0.5, 0.0, 1.0);   // the distance in screen pixels, moved out for an outline
    else { vec2 d = abs(at) - shape.xy + shape.z; a = clamp(0.5 - (length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - shape.z), 0.0, 1.0); }
    color = vec4(col.rgb, col.a * a);
}
