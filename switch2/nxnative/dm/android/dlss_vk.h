// The stand-in for an NVN2 DLSS evaluation on Vulkan (dlss_vk.c). Include after gfx_vk.h and gfx/nvn/nvn_obj.h.
#pragma once
int vk_dlss_eval(const p_dlss *e);   // 1: the output texture is written; 0: not possible here (the caller scales bilinearly)
