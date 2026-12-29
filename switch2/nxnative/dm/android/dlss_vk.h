// The stand-in for an NVN2 DLSS evaluation on Vulkan (dlss_vk.c). Include after gfx_vk.h and gfx/nvn/nvn_obj.h.
#pragma once
int vk_dlss_scene(uint32_t w, uint32_t h);   // whether the 3D resolution may draw a scene-sized target of this size small: 0 for the sizes after a DLSS evaluation
int vk_dlss_eval(const p_dlss *e);   // 1: the output texture is written; 0: not possible here (the caller scales bilinearly)
