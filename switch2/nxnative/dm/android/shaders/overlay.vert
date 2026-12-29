#version 450
// Android port: the on-screen gamepad, one textured quad per draw blended over the frame: the whole static layer, or a sprite (a stick's knob where the
// finger is, the hidden gamepad's toggle button) from the texture's sprite strip. pos: the quad in clip space (x0 y0 x1 y1), uv: its texture rectangle
layout(push_constant) uniform Q { vec4 pos; vec4 uv; float alpha; float turn; } q;   // (alpha is the fragment stage's)
layout(location = 0) out vec2 uv;
// turn: a pre-rotated swapchain image drawn into directly (gfx_vk_present.c g_turn): 1 the window a quarter turn for ROTATE_90, -1 for ROTATE_270, 0 as it is
vec4 turned(vec2 p, float t) { return vec4(t == 0.0 ? p : vec2(-t * p.y, t * p.x), 0.0, 1.0); }
void main() {
    const int corner[6] = int[6](0, 1, 2, 2, 1, 3);
    vec2 c = vec2(corner[gl_VertexIndex] & 1, corner[gl_VertexIndex] >> 1);
    uv = mix(q.uv.xy, q.uv.zw, c); gl_Position = turned(mix(q.pos.xy, q.pos.zw, c), q.turn);
}
