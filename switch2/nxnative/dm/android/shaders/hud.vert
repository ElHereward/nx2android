#version 450
// Android port: the performance overlay (dm/android/hud.h), all of it in one instanced draw: a quad each for a letter, a rectangle or a piece of the frame-time line
layout(push_constant) uniform P { vec2 win; vec2 tex; float srgb; float turn; } p;   // the window's and the glyph atlas's size; 1 = the target encodes sRGB itself
layout(location = 0) in vec4 rect;   // window pixels: x0 y0 x1 y1
layout(location = 1) in vec4 uv;     // the atlas's texels
layout(location = 2) in vec4 color;
layout(location = 3) in float r;     // a rectangle's corner radius; below 0 a letter, grown by -1 - r pixels (its outline)
layout(location = 0) out vec2 ouv;
layout(location = 1) out vec2 at;    // from the quad's centre, pixels
layout(location = 2) flat out vec3 shape;   // a rectangle: half the size, the radius; a letter: screen pixels a step of the distance field, the growth, -1
layout(location = 3) flat out vec4 col;
// turn: a pre-rotated swapchain image drawn into directly (gfx_vk_present.c g_turn): 1 the window a quarter turn for ROTATE_90, -1 for ROTATE_270, 0 as it is
vec4 turned(vec2 p, float t) { return vec4(t == 0.0 ? p : vec2(-t * p.y, t * p.x), 0.0, 1.0); }
void main() {
    const int corner[6] = int[6](0, 1, 2, 2, 1, 3);
    vec2 c = vec2(corner[gl_VertexIndex] & 1, corner[gl_VertexIndex] >> 1), h = (rect.zw - rect.xy) * 0.5;
    ouv = mix(uv.xy, uv.zw, c) / p.tex; at = (c * 2.0 - 1.0) * h; shape = r < 0.0 ? vec3((rect.z - rect.x) / (uv.z - uv.x) * 6.0 / 127.0, -1.0 - r, -1.0) : vec3(h, r);   // (6 texels in 127 steps: HUD_SPREAD)
    col = vec4(p.srgb > 0.5 ? pow(color.rgb, vec3(2.2)) : color.rgb, color.a);
    gl_Position = turned(mix(rect.xy, rect.zw, c) / p.win * 2.0 - 1.0, p.turn);
}
