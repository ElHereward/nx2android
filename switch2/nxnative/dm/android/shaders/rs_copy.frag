#version 450
// Android port: the plain enlargement of a picture, in place of a game's own filter that does it (DM_VK_UP_FS, gfx_vk_exec_res_scale.inc). Never used as it is: its one read
// becomes the call of rs_up.frag's filter (spv_upscale), its set, binding and input location those of the game's shader (gfx_vk_shader.c)
layout(set = 0, binding = 0) uniform sampler2D t0;
layout(location = 0) in vec2 uv0;
layout(location = 0) out vec4 o0;
void main() { o0 = vec4(texture(t0, uv0).rgb, 1.0); }
