#version 450
// Android port: the game's picture as it is, drawn into the swapchain image by sr.vert's quad (gfx_vk_present.c, DM_VK_PRESENT_DRAW): what the blit does, with the
// letterbox's clear, the overlay and the panel's turn in the same rendering scope
layout(set = 0, binding = 0) uniform sampler2D ps0;
layout(location = 0) in vec4 vTex;
layout(location = 0) out vec4 outColor;
void main() { outColor = texture(ps0, vTex.xy); }
