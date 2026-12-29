// NVN2's DLSS without a neural network: a temporal upscaler (shaders/dlss_temporal.comp has the method). The game shifts its camera by a part of a pixel each frame for DLSS to gather;
// scaled bilinearly, as before, the picture is the small one's, soft and with stairs at every edge, and it trembles by that shift.
// One history per network (its serial), two images of the output's size taken in turn; a new network, other sizes, the game's reset or a frame left out starts it anew.
// DM_VK_DLSS=0 (live): bilinear. DM_VK_DLSS_SIGN (live, a test): bits 0-1 turn the shift's x and y round, bits 2-3 the motion's, bit 4 leaves the history out: the picture then stands still only with the right shift.
#include "gfx_vk.h"
#include "../gfx/nvn/nvn_obj.h"
#include "dlss_vk.h"
#include "dlss_temporal_comp.spv.h"
#include <stdlib.h>

enum { DLSS_F_DEPTH_INVERTED = 1 << 3 };   // NGX's feature flags, which the game passes
typedef struct { float in[2], out[2], jitter[2], mv[2]; int32_t bc[2], bd[2], bm[2]; float keep, dsign; } tsr_pc;
typedef struct { VkImage img; VkDeviceMemory mem; VkImageView view; } tsr_image;
typedef struct { uint64_t net, used; uint32_t iw, ih, ow, oh; int cur; tsr_image im[2]; } tsr_hist;
static struct { VkSampler lin, near; VkDescriptorSetLayout dsl; VkPipelineLayout pl; VkPipeline pipe; int state; tsr_hist h[2]; } g_t;   // state: 1 ready, -1 failed
extern uint64_t g_tex_frame;
// The colour inputs' sizes of the last evaluations: while a game asks for DLSS, the 3D resolution draws targets of these sizes small and leaves the larger ones alone
static struct { uint32_t w, h; uint64_t frame; } g_scene[2]; static uint64_t g_eval;
enum { DLSS_AWAY = 120 };   // presents without an evaluation after which the game draws without DLSS again
static void scene_note(uint32_t w, uint32_t h) {
    int k = g_scene[0].w == w && g_scene[0].h == h ? 0 : g_scene[1].w == w && g_scene[1].h == h ? 1 : g_scene[0].frame <= g_scene[1].frame ? 0 : 1;
    g_scene[k].w = w; g_scene[k].h = h; g_scene[k].frame = g_eval = g_tex_frame;
}
int vk_dlss_scene(uint32_t w, uint32_t h) {
    if (!g_eval || g_tex_frame > g_eval + DLSS_AWAY) return 1;
    for (int k = 0; k < 2; k++) if (g_scene[k].w == w && g_scene[k].h == h && g_tex_frame <= g_scene[k].frame + DLSS_AWAY) return 1;
    return 0;
}

static int tsr_pipeline(void) {
    if (g_t.state) return g_t.state > 0;
    g_t.state = -1; VkResult r; VkShaderModule mod = VK_NULL_HANDLE;
    VkSamplerCreateInfo si = {.sType = VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, .magFilter = VK_FILTER_LINEAR, .minFilter = VK_FILTER_LINEAR, .mipmapMode = VK_SAMPLER_MIPMAP_MODE_NEAREST,
        .addressModeU = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeV = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, .addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE};
    r = vkCreateSampler(V.dev, &si, NULL, &g_t.lin); si.magFilter = si.minFilter = VK_FILTER_NEAREST;
    if (!r) r = vkCreateSampler(V.dev, &si, NULL, &g_t.near);
    VkDescriptorSetLayoutBinding b[5]; for (uint32_t i = 0; i < 5; i++) b[i] = (VkDescriptorSetLayoutBinding){i, i < 4 ? VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER : VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo li = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 5, b};
    if (!r) r = vkCreateDescriptorSetLayout(V.dev, &li, NULL, &g_t.dsl);
    void vk_dsl_register(VkDescriptorSetLayout l, const VkDescriptorSetLayoutBinding *bindings, uint32_t n); if (!r) vk_dsl_register(g_t.dsl, b, 5);
    VkPushConstantRange pr = {VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof(tsr_pc)};
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &g_t.dsl, 1, &pr};
    if (!r) r = vkCreatePipelineLayout(V.dev, &pl, NULL, &g_t.pl);
    VkShaderModuleCreateInfo mi = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sizeof dlss_temporal_comp_spv, dlss_temporal_comp_spv};
    if (!r) r = vkCreateShaderModule(V.dev, &mi, NULL, &mod);
    VkComputePipelineCreateInfo pi = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO, NULL, 0, {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_COMPUTE_BIT, mod, "main", NULL}, g_t.pl, VK_NULL_HANDLE, -1};
    if (!r) { r = vkCreateComputePipelines(V.dev, V.pcache, 1, &pi, NULL, &g_t.pipe); vk_pipeline_cache_changed(); }
    if (mod) vkDestroyShaderModule(V.dev, mod, NULL);
    if (r) { VKRED_ONCE(344, "DLSS: the temporal upscaler could not be set up (%d); the picture is scaled bilinearly", r); return 0; }
    g_t.state = 1; return 1;
}
static void tsr_drop(tsr_image *m) { if (m->view) vk_defer_free_view(m->view); if (m->img) vk_defer_free_image(m->img, m->mem); *m = (tsr_image){0}; }
static int tsr_make(VkCommandBuffer cb, tsr_image *m, uint32_t w, uint32_t h) {
    VkResult r; VkImageCreateInfo ci = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 0, VK_IMAGE_TYPE_2D, VK_FORMAT_R16G16B16A16_SFLOAT, {w, h, 1}, 1, 1, VK_SAMPLE_COUNT_1_BIT, VK_IMAGE_TILING_OPTIMAL,
        VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED};
    if ((r = vkCreateImage(V.dev, &ci, NULL, &m->img))) goto fail;
    VkMemoryRequirements q; vkGetImageMemoryRequirements(V.dev, m->img, &q);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, q.size, vk_mem_type(q.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)};
    if ((r = vkAllocateMemory(V.dev, &ai, NULL, &m->mem)) || (r = vkBindImageMemory(V.dev, m->img, m->mem, 0))) goto fail;
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, NULL, 0, m->img, VK_IMAGE_VIEW_TYPE_2D, ci.format, {0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    if ((r = vkCreateImageView(V.dev, &vi, NULL, &m->view))) goto fail;
    VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, 0, VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL, VK_QUEUE_FAMILY_IGNORED,
        VK_QUEUE_FAMILY_IGNORED, m->img, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 0, NULL, 0, NULL, 1, &b);
    return 1;
fail:
    VKRED_ONCE(345, "DLSS: no image for the temporal upscaler's history (%d); the picture is scaled bilinearly", r);
    if (m->view) vkDestroyImageView(V.dev, m->view, NULL);
    if (m->img) vkDestroyImage(V.dev, m->img, NULL);
    if (m->mem) vkFreeMemory(V.dev, m->mem, NULL);
    *m = (tsr_image){0}; return 0;
}
static int tsr_input(const vkimg_t *im, int bx, int by, uint32_t w, uint32_t h, VkImageAspectFlags aspect) {
    return im && im->img && (im->aspect & aspect) && im->samples == 1 && im->d == 1 && (im->vtype == VK_IMAGE_VIEW_TYPE_2D || im->vtype == VK_IMAGE_VIEW_TYPE_2D_ARRAY) &&
           (im->usage & VK_IMAGE_USAGE_SAMPLED_BIT) && bx >= 0 && by >= 0 && bx + w <= im->w && by + h <= im->h;
}
int vk_dlss_eval(const p_dlss *e) {
    { const char *v = getenv("DM_VK_DLSS"); if (v && !atoi(v)) return 0; }
    if (!e->tex[DLSS_COLOR] || !e->tex[DLSS_DEPTH] || !e->tex[DLSS_MOTION] || !e->tex[DLSS_OUTPUT] || e->iw <= 0 || e->ih <= 0 || e->ow <= 0 || e->oh <= 0) return 0;
    vkimg_t *c = NULL, *d = NULL, *m = NULL, *o = vk_tex(e->tex[DLSS_OUTPUT]);
    VkImageView cv = vk_tex_view(e->tex[DLSS_COLOR], NULL, 1, 0, 0, &c), dv = vk_tex_view(e->tex[DLSS_DEPTH], NULL, 1, 0, 0, &d), mv = vk_tex_view(e->tex[DLSS_MOTION], NULL, 1, 0, 0, &m);
    uint32_t iw = (uint32_t)e->iw, ih = (uint32_t)e->ih; const uint32_t ow = (uint32_t)e->ow, oh = (uint32_t)e->oh; int32_t b[4][2]; memcpy(b, e->base, sizeof b);
    { vkimg_t *full = vk_tex(e->tex[DLSS_COLOR]); if (full && (iw < ow || ih < oh)) scene_note(full->w, full->h); }
    // The 3D resolution: a view is of the small image where that one is the newest. All three inputs small: the evaluation gathers from them. Not all: from the full ones
    float sx = 1.0f, sy = 1.0f; const int small = (c && c->rs_of) + (d && d->rs_of) + (m && m->rs_of);
    if (small == 3 && c->w == d->w && c->h == d->h && c->w == m->w && c->h == m->h) {
        sx = (float)c->w / (float)c->rs_of->w; sy = (float)c->h / (float)c->rs_of->h; iw = (uint32_t)((float)iw * sx); ih = (uint32_t)((float)ih * sy);
        for (int i = 0; i < 4; i++) if (i != DLSS_OUTPUT) { b[i][0] = (int32_t)((float)b[i][0] * sx); b[i][1] = (int32_t)((float)b[i][1] * sy); }
    } else if (small) {
        if (c && c->rs_of) { vk_rs_use(c->rs_of, 0); cv = vk_tex_view(e->tex[DLSS_COLOR], NULL, 1, 0, 0, &c); }
        if (d && d->rs_of) { vk_rs_use(d->rs_of, 0); dv = vk_tex_view(e->tex[DLSS_DEPTH], NULL, 1, 0, 0, &d); }
        if (m && m->rs_of) { vk_rs_use(m->rs_of, 0); mv = vk_tex_view(e->tex[DLSS_MOTION], NULL, 1, 0, 0, &m); }
    }
    vk_rs_use(o, 1);   // (written whole at full size)
    static int said; if (said < 3) { said++; VKLOG("DLSS evaluation: %ux%u -> %ux%u, shift %.3f %.3f, motion scale %.3f %.3f, flags %#x, reset %u; formats: colour %d (%ux%u), depth %d (%ux%u), motion %d (%ux%u), output %d (%ux%u)%s",
        iw, ih, ow, oh, e->jitter[0], e->jitter[1], e->mv[0], e->mv[1], e->flags, e->reset, c ? c->fmt : -1, c ? c->w : 0, c ? c->h : 0, d ? d->fmt : -1, d ? d->w : 0, d ? d->h : 0,
        m ? m->fmt : -1, m ? m->w : 0, m ? m->h : 0, o ? o->fmt : -1, o ? o->w : 0, o ? o->h : 0, e->tex[DLSS_BIAS] ? ", with a bias mask (not used)" : ""); }
    if (!cv || !dv || !mv || !o || !tsr_input(c, b[DLSS_COLOR][0], b[DLSS_COLOR][1], iw, ih, VK_IMAGE_ASPECT_COLOR_BIT) || !tsr_input(d, b[DLSS_DEPTH][0], b[DLSS_DEPTH][1], iw, ih, VK_IMAGE_ASPECT_DEPTH_BIT | VK_IMAGE_ASPECT_COLOR_BIT) ||
        !tsr_input(m, b[DLSS_MOTION][0], b[DLSS_MOTION][1], iw, ih, VK_IMAGE_ASPECT_COLOR_BIT) || o->samples != 1 || o->aspect != VK_IMAGE_ASPECT_COLOR_BIT || !(o->usage & VK_IMAGE_USAGE_TRANSFER_DST_BIT) ||
        b[DLSS_OUTPUT][0] < 0 || b[DLSS_OUTPUT][1] < 0 || b[DLSS_OUTPUT][0] + ow > o->w || b[DLSS_OUTPUT][1] + oh > o->h) { VKRED_ONCE(346, "DLSS: textures or rectangles the temporal upscaler does not take; the picture is scaled bilinearly"); return 0; }
    VkFormatProperties fp; vkGetPhysicalDeviceFormatProperties(V.pd, o->fmt, &fp); if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_BLIT_DST_BIT) || !tsr_pipeline()) return 0;
    tsr_hist *h = NULL; for (int i = 0; i < 2; i++) if (g_t.h[i].net == e->net && g_t.h[i].im[0].img) h = &g_t.h[i];
    int fresh = !h; if (!h) h = g_t.h[0].used <= g_t.h[1].used ? &g_t.h[0] : &g_t.h[1];   // the one used least recently
    vk_end_pass_land(); VkCommandBuffer cb = vk_cmd(); vk_tex_prepare(cb, c); vk_tex_prepare(cb, d); vk_tex_prepare(cb, m); vk_tex_prepare(cb, o); vk_img_barrier_all(cb);
    if (!h->im[0].img || h->ow != ow || h->oh != oh) { tsr_drop(&h->im[0]); tsr_drop(&h->im[1]); if (!tsr_make(cb, &h->im[0], ow, oh) || !tsr_make(cb, &h->im[1], ow, oh)) { tsr_drop(&h->im[0]); return 0; } fresh = 1; }
    if (h->iw != iw || h->ih != ih || g_tex_frame > h->used + 2 || e->reset) fresh = 1;
    h->net = e->net; h->iw = iw; h->ih = ih; h->ow = ow; h->oh = oh; h->used = g_tex_frame; tsr_image *was = &h->im[h->cur], *now = &h->im[h->cur ^= 1];
    VkDescriptorSet set = vk_alloc_set(g_t.dsl); if (!set) return 0;
    VkDescriptorImageInfo ii[5] = {{g_t.near, cv, VK_IMAGE_LAYOUT_GENERAL}, {g_t.near, dv, VK_IMAGE_LAYOUT_GENERAL}, {g_t.near, mv, VK_IMAGE_LAYOUT_GENERAL}, {g_t.lin, was->view, VK_IMAGE_LAYOUT_GENERAL}, {VK_NULL_HANDLE, now->view, VK_IMAGE_LAYOUT_GENERAL}};
    VkWriteDescriptorSet ws[5]; for (uint32_t i = 0; i < 5; i++) ws[i] = (VkWriteDescriptorSet){VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, set, i, 0, 1, i < 4 ? VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER : VK_DESCRIPTOR_TYPE_STORAGE_IMAGE, &ii[i], NULL, NULL};
    vkUpdateDescriptorSets(V.dev, 5, ws, 0, NULL);
    const char *sv = getenv("DM_VK_DLSS_SIGN"); const int sg = sv ? atoi(sv) : 0;
    tsr_pc pc = {{(float)iw, (float)ih}, {(float)ow, (float)oh}, {(sg & 1 ? -e->jitter[0] : e->jitter[0]) * sx, (sg & 2 ? -e->jitter[1] : e->jitter[1]) * sy}, {(sg & 4 ? -e->mv[0] : e->mv[0]) * sx, (sg & 8 ? -e->mv[1] : e->mv[1]) * sy},
                 {b[DLSS_COLOR][0], b[DLSS_COLOR][1]}, {b[DLSS_DEPTH][0], b[DLSS_DEPTH][1]}, {b[DLSS_MOTION][0], b[DLSS_MOTION][1]}, fresh || sg & 16 ? 0.0f : 1.0f, e->flags & DLSS_F_DEPTH_INVERTED ? 1.0f : -1.0f};
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, g_t.pipe);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, g_t.pl, 0, 1, &set, 0, NULL);
    vkCmdPushConstants(cb, g_t.pl, VK_SHADER_STAGE_COMPUTE_BIT, 0, sizeof pc, &pc);
    vkCmdDispatch(cb, (ow + 7) / 8, (oh + 7) / 8, 1);
    VkMemoryBarrier mb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, VK_ACCESS_SHADER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 1, &mb, 0, NULL, 0, NULL);
    const int32_t ox = b[DLSS_OUTPUT][0], oy = b[DLSS_OUTPUT][1];
    VkImageBlit bl = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {(int32_t)ow, (int32_t)oh, 1}}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{ox, oy, 0}, {ox + (int32_t)ow, oy + (int32_t)oh, 1}}};
    vkCmdBlitImage(cb, now->img, VK_IMAGE_LAYOUT_GENERAL, o->img, VK_IMAGE_LAYOUT_GENERAL, 1, &bl, VK_FILTER_NEAREST);
    o->gpu_w = 1; vk_img_barrier_all(cb); return 1;
}
