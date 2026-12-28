// Zero FG (the pause menu's row, settings.txt zero_fg=; DM_VK_ZERO_FG=0/1 over it): a generated picture between two of the game's, for a game at 30 fps on a 60 Hz display. Part of
// gfx_vk_present.c. The picture is not made between two frames, which would hold the newer one back: the newest frame is moved on by half a frame's time along the motion that
// brought it there (shaders/zfg_*.frag), so the game's own frames go out as they do without it and nothing is shown later. What a motion uncovers is guessed.
// Off by default, and never counted as a frame: the frame counter, the frame times and every measurement are of the game's own frames (the log has a line of its own).
// It runs only while the game's frames come two or more vsyncs apart, and rests with the pause menu open. The motion search costs the GPU time in its own submission after the present's.
enum { ZFG_SLOTS = 4, ZFG_PASSES = 7, ZFG_LV = 4, ZFG_LUMA = 0, ZFG_MATCH, ZFG_MEDIAN, ZFG_WARP, ZFG_PIPES };
typedef struct { VkImage img; VkDeviceMemory mem; VkImageView all, top; uint32_t w, h; } zfg_img;   // all: every level, top: the one drawn into
typedef struct { float px[2], texel, lvl, mode, t, lin, pad; } zfg_push;   // shaders/zfg_*.frag
static struct {
    int dead, have, cur; uint32_t w, h, slot; VkFormat fmt;   // have: the old frame (its brightness and copy) is the last present's
    VkDescriptorSetLayout dsl; VkPipelineLayout layout; VkDescriptorPool pool; VkDescriptorSet set[ZFG_SLOTS][ZFG_PASSES]; VkSampler lin, near;
    VkPipeline pipe[ZFG_PIPES]; VkFormat warp_fmt; VkCommandPool cpool; VkCommandBuffer cb[ZFG_SLOTS]; VkFence fence[ZFG_SLOTS];
    zfg_img luma[2], motion[5], old; vkimg_t out; zfg_img outi;
    uint64_t last_ns, per_ns; int streak; uint64_t made, shown, logged; uint32_t ids[64];   // per_ns: the game's frames' distance, smoothed; ids: the generated pictures' present IDs
} g_zfg;
#define ZFG_PRESENT (-2.0)   // present_window's period for a generated picture (a redraw's is -1)
static _Atomic int g_zfg_run;   // it makes pictures now (mtl_present: the display's rate it asks for)
__attribute__((weak)) int dm_overlay_zero_fg(void) { return 0; }   // front_android.c: the pause menu's Zero FG
int dm_menu_zfg_available(void) { return V.has_dynrender && !g_zfg.dead; }
static int zfg_on(void) { const char *e = getenv("DM_VK_ZERO_FG"); return e && *e ? atoi(e) != 0 : dm_overlay_zero_fg(); }
// Whether a picture belongs behind the frame that came at now (r: the display's refresh, ns): the last frames each came 1.35 to 4.5 vsyncs after the one before, so there is a free
// vsync behind each. One that came sooner starts the count again: a game that runs at the display's own rate gets none
static int zfg_due(uint64_t *last, int *streak, uint64_t now, uint64_t r) {
    uint64_t d = *last ? now - *last : 0; *last = now;
    if (d * 20 < r * 27 || d * 2 > r * 9) *streak = 0; else if (*streak < 1000) ++*streak;
    return *streak >= 4;
}
static int zfg_id(uint32_t id) { return id && g_zfg.ids[id % 64] == id; }
static uint64_t zfg_desired(uint32_t id) {   // its place: half a frame behind the game's frame (0: the next vsync); its ID is noted, so that the game's pacing does not take it for a frame of its own
    g_zfg.ids[id % 64] = id;
    if (!V.has_dtiming || !g_pace_on || !g_refresh_ns || !g_cad.target) return 0;
    uint64_t n = (g_zfg.per_ns / 2 + g_refresh_ns / 2) / g_refresh_ns; return g_cad.target + (n ? n : 1) * g_refresh_ns - g_refresh_ns / 2;
}
static int zfg_images(int made) { static int now; const int on = zfg_on(); if (made) now = on; return made ? on : now; }
static void zfg_img_drop(zfg_img *i) {
    if (i->all) vkDestroyImageView(V.dev, i->all, NULL); if (i->top) vkDestroyImageView(V.dev, i->top, NULL);
    if (i->img) vkDestroyImage(V.dev, i->img, NULL); if (i->mem) vkFreeMemory(V.dev, i->mem, NULL);
    memset(i, 0, sizeof *i);
}
static int zfg_img_make(zfg_img *i, VkFormat f, uint32_t w, uint32_t h, uint32_t levels, VkImageUsageFlags usage) {
    i->w = w; i->h = h;
    VkImageCreateInfo ic = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 0, VK_IMAGE_TYPE_2D, f, {w, h, 1}, levels, 1, VK_SAMPLE_COUNT_1_BIT, VK_IMAGE_TILING_OPTIMAL,
        usage | VK_IMAGE_USAGE_SAMPLED_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED};
    VkResult r = vkCreateImage(V.dev, &ic, NULL, &i->img); if (r) { i->img = VK_NULL_HANDLE; return r; }
    VkMemoryRequirements rq; vkGetImageMemoryRequirements(V.dev, i->img, &rq);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, rq.size, vk_mem_type(rq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0)};
    r = vkAllocateMemory(V.dev, &ai, NULL, &i->mem); if (r) { i->mem = VK_NULL_HANDLE; return r; }
    r = vkBindImageMemory(V.dev, i->img, i->mem, 0);
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, NULL, 0, i->img, VK_IMAGE_VIEW_TYPE_2D, f, {0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, levels, 0, 1}};
    if (!r && (r = vkCreateImageView(V.dev, &vi, NULL, &i->all))) i->all = VK_NULL_HANDLE;
    vi.subresourceRange.levelCount = 1; if (!r && (r = vkCreateImageView(V.dev, &vi, NULL, &i->top))) i->top = VK_NULL_HANDLE;
    return r;
}
static void zfg_wait(void) { if (g_zfg.fence[0]) vkWaitForFences(V.dev, ZFG_SLOTS, g_zfg.fence, VK_TRUE, 1000000000ull); }   // (under g_present_mu)
static void zfg_drop(void) {   // the images of one picture size
    zfg_wait(); if (g_pfence[0]) vkWaitForFences(V.dev, sizeof g_pfence / sizeof *g_pfence, g_pfence, VK_TRUE, 1000000000ull);   // a present that still shows the generated picture
    for (int i = 0; i < 2; i++) zfg_img_drop(&g_zfg.luma[i]); for (int i = 0; i < 5; i++) zfg_img_drop(&g_zfg.motion[i]); zfg_img_drop(&g_zfg.old); zfg_img_drop(&g_zfg.outi);
    if (g_zfg.out.full) vkDestroyImageView(V.dev, g_zfg.out.full, NULL);
    memset(&g_zfg.out, 0, sizeof g_zfg.out); g_zfg.w = g_zfg.h = 0; g_zfg.have = 0;
}
static VkPipeline zfg_pipe(const uint32_t *code, size_t size, VkFormat f) {
    VkShaderModule vm = VK_NULL_HANDLE, fm = VK_NULL_HANDLE; VkPipeline p = VK_NULL_HANDLE;
    VkShaderModuleCreateInfo vc = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sizeof zfg_vert_spv, zfg_vert_spv}, fc = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, size, code};
    VkResult r = vkCreateShaderModule(V.dev, &vc, NULL, &vm); if (!r) r = vkCreateShaderModule(V.dev, &fc, NULL, &fm);
    VkPipelineShaderStageCreateInfo ss[2] = {{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_VERTEX_BIT, vm, "main", NULL},
                                            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_FRAGMENT_BIT, fm, "main", NULL}};
    VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, NULL, 0, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, 0};
    VkPipelineViewportStateCreateInfo vs = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, NULL, 0, 1, NULL, 1, NULL};
    VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, NULL, 0, 0, 0, VK_POLYGON_MODE_FILL, VK_CULL_MODE_NONE, VK_FRONT_FACE_COUNTER_CLOCKWISE, 0, 0, 0, 0, 1};
    VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, NULL, 0, VK_SAMPLE_COUNT_1_BIT};
    VkPipelineColorBlendAttachmentState ba = {0, 0, 0, 0, 0, 0, 0, 0xf};
    VkPipelineColorBlendStateCreateInfo cbs = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, NULL, 0, 0, 0, 1, &ba};
    VkDynamicState dyn[] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR}; VkPipelineDynamicStateCreateInfo dy = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, NULL, 0, 2, dyn};
    VkPipelineRenderingCreateInfo rci = {VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO, NULL, 0, 1, &f};
    VkGraphicsPipelineCreateInfo ci = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, &rci, 0, 2, ss, &vi, &ia, NULL, &vs, &rs, &ms, NULL, &cbs, &dy, g_zfg.layout, VK_NULL_HANDLE};
    if (!r && vkCreateGraphicsPipelines(V.dev, V.pcache, 1, &ci, NULL, &p)) p = VK_NULL_HANDLE;
    vk_pipeline_cache_changed();
    if (vm) vkDestroyShaderModule(V.dev, vm, NULL); if (fm) vkDestroyShaderModule(V.dev, fm, NULL);
    return p;
}
static int zfg_objects(void) {   // what does not depend on the picture
    if (g_zfg.fence[ZFG_SLOTS - 1]) return 1;
    VkDescriptorSetLayoutBinding b[3]; for (uint32_t i = 0; i < 3; i++) b[i] = (VkDescriptorSetLayoutBinding){i, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo li = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 3, b};
    VkPushConstantRange pr = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof(zfg_push)};
    VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 3 * ZFG_SLOTS * ZFG_PASSES}; VkDescriptorPoolCreateInfo pi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, ZFG_SLOTS * ZFG_PASSES, 1, &ps};
    VkSamplerCreateInfo si = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, NULL, 0, VK_FILTER_LINEAR, VK_FILTER_LINEAR, VK_SAMPLER_MIPMAP_MODE_NEAREST,
        VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE}; si.maxLod = 16;
    if (vkCreateDescriptorSetLayout(V.dev, &li, NULL, &g_zfg.dsl)) return 0;
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &g_zfg.dsl, 1, &pr};
    if (vkCreatePipelineLayout(V.dev, &pl, NULL, &g_zfg.layout) || vkCreateDescriptorPool(V.dev, &pi, NULL, &g_zfg.pool) || vkCreateSampler(V.dev, &si, NULL, &g_zfg.lin)) return 0;
    si.magFilter = si.minFilter = VK_FILTER_NEAREST; if (vkCreateSampler(V.dev, &si, NULL, &g_zfg.near)) return 0;
    for (int s = 0; s < ZFG_SLOTS; s++) for (int k = 0; k < ZFG_PASSES; k++) {
        VkDescriptorSetAllocateInfo ai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, g_zfg.pool, 1, &g_zfg.dsl}; if (vkAllocateDescriptorSets(V.dev, &ai, &g_zfg.set[s][k])) return 0; }
    if (!(g_zfg.pipe[ZFG_LUMA] = zfg_pipe(zfg_luma_frag_spv, sizeof zfg_luma_frag_spv, VK_FORMAT_R8_UNORM)) || !(g_zfg.pipe[ZFG_MATCH] = zfg_pipe(zfg_match_frag_spv, sizeof zfg_match_frag_spv, VK_FORMAT_R16G16_SFLOAT)) ||
        !(g_zfg.pipe[ZFG_MEDIAN] = zfg_pipe(zfg_median_frag_spv, sizeof zfg_median_frag_spv, VK_FORMAT_R16G16_SFLOAT))) return 0;
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, V.qf}; if (vkCreateCommandPool(V.dev, &pci, NULL, &g_zfg.cpool)) return 0;
    VkCommandBufferAllocateInfo ci = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, NULL, g_zfg.cpool, VK_COMMAND_BUFFER_LEVEL_PRIMARY, ZFG_SLOTS}; if (vkAllocateCommandBuffers(V.dev, &ci, g_zfg.cb)) return 0;
    for (int s = 0; s < ZFG_SLOTS; s++) { VkFenceCreateInfo f = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, NULL, VK_FENCE_CREATE_SIGNALED_BIT}; if (vkCreateFence(V.dev, &f, NULL, &g_zfg.fence[s])) return 0; }
    return 1;
}
static int zfg_size(vkimg_t *im) {   // the images for this picture
    if (g_zfg.w == im->w && g_zfg.h == im->h && g_zfg.fmt == im->fmt) return 1;
    zfg_drop();
    if (g_zfg.warp_fmt != im->fmt) { if (g_zfg.pipe[ZFG_WARP]) vkDestroyPipeline(V.dev, g_zfg.pipe[ZFG_WARP], NULL);
        g_zfg.warp_fmt = im->fmt; if (!(g_zfg.pipe[ZFG_WARP] = zfg_pipe(zfg_warp_frag_spv, sizeof zfg_warp_frag_spv, im->fmt))) return 0; }
    const uint32_t w = im->w, h = im->h; const VkImageUsageFlags ca = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT, ts = VK_IMAGE_USAGE_TRANSFER_SRC_BIT, td = VK_IMAGE_USAGE_TRANSFER_DST_BIT;
    VkResult r = 0; for (int i = 0; i < 2 && !r; i++) r = zfg_img_make(&g_zfg.luma[i], VK_FORMAT_R8_UNORM, w / 4, h / 4, ZFG_LV, ca | ts | td);
    static const uint32_t div[5] = {32, 16, 8, 8, 8}; for (int i = 0; i < 5 && !r; i++) r = zfg_img_make(&g_zfg.motion[i], VK_FORMAT_R16G16_SFLOAT, w / div[i], h / div[i], 1, ca);
    if (!r) r = zfg_img_make(&g_zfg.old, im->fmt, w, h, 1, td); if (!r) r = zfg_img_make(&g_zfg.outi, im->fmt, w, h, 1, ca | ts);
    if (r) { VKRED_ONCE(116, "Zero FG: an image for %ux%u: %d", w, h, r); return 0; }
    vkimg_t *o = &g_zfg.out; o->img = g_zfg.outi.img; o->fmt = im->fmt; o->w = w; o->h = h; o->d = o->layers = o->levels = o->samples = 1; o->aspect = VK_IMAGE_ASPECT_COLOR_BIT; o->layout = VK_IMAGE_LAYOUT_GENERAL;
    g_zfg.w = w; g_zfg.h = h; g_zfg.fmt = im->fmt; return 2;   // new: their layouts are to be set
}
static void zfg_general(VkCommandBuffer cb, const zfg_img *i, uint32_t levels) {
    VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, 0, VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_GENERAL,
        VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, i->img, {VK_IMAGE_ASPECT_COLOR_BIT, 0, levels, 0, 1}};
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &b);
}
static void zfg_pass(VkCommandBuffer cb, uint32_t s, int n, int pipe, const zfg_img *to, VkImageView v0, VkImageView v1, VkImageView v2, VkSampler s2, const zfg_push *p) {   // one draw over to
    VkDescriptorImageInfo ii[3] = {{g_zfg.lin, v0, VK_IMAGE_LAYOUT_GENERAL}, {g_zfg.lin, v1, VK_IMAGE_LAYOUT_GENERAL}, {s2, v2, VK_IMAGE_LAYOUT_GENERAL}};
    VkWriteDescriptorSet wr = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, g_zfg.set[s][n], 0, 0, 3, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, ii}; vkUpdateDescriptorSets(V.dev, 1, &wr, 0, NULL);
    vk_img_barrier_all(cb);
    VkRenderingAttachmentInfo ca = {VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO, NULL, to->top, VK_IMAGE_LAYOUT_GENERAL, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED, VK_ATTACHMENT_LOAD_OP_DONT_CARE, VK_ATTACHMENT_STORE_OP_STORE};
    VkRenderingInfo ri = {VK_STRUCTURE_TYPE_RENDERING_INFO, NULL, 0, {{0, 0}, {to->w, to->h}}, 1, 0, 1, &ca, NULL, NULL};
    vkCmdBeginRendering(cb, &ri);
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_zfg.pipe[pipe]);
    vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_zfg.layout, 0, 1, &g_zfg.set[s][n], 0, NULL);
    vkCmdPushConstants(cb, g_zfg.layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof *p, p);
    VkViewport vp = {0, 0, (float)to->w, (float)to->h, 0, 1}; VkRect2D sc = {{0, 0}, {to->w, to->h}}; vkCmdSetViewport(cb, 0, 1, &vp); vkCmdSetScissor(cb, 0, 1, &sc);
    vkCmdDraw(cb, 3, 1, 0, 0); vkCmdEndRendering(cb);
}
// The picture half a frame after im, from it and the one before; 1: g_zfg.out holds it (its submission is on the queue). Under g_present_mu, before im's ticket completes
static int zfg_make(vkimg_t *im) {
    if (g_zfg.dead || !V.has_dynrender || im->samples != 1 || im->layers != 1 || im->d != 1 || im->aspect != VK_IMAGE_ASPECT_COLOR_BIT || im->w < 320 || im->h < 180) return 0;
    if (!zfg_objects()) { g_zfg.dead = 1; VKRED_ONCE(117, "Zero FG: a pipeline, set or sampler was refused; it stays off"); return 0; }
    const int fresh = zfg_size(im); if (!fresh) { g_zfg.dead = 1; return 0; }
    if (!im->full) {   // as sr_ready's
        VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, NULL, 0, im->img, VK_IMAGE_VIEW_TYPE_2D, im->fmt, {0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, im->levels, 0, 1}};
        if (vkCreateImageView(V.dev, &vi, NULL, &im->full)) { im->full = VK_NULL_HANDLE; g_zfg.have = 0; return 0; } }
    const uint32_t s = g_zfg.slot++ % ZFG_SLOTS;
    if (vkWaitForFences(V.dev, 1, &g_zfg.fence[s], 1, 30000000ull)) { g_zfg.have = 0; return 0; }
    vkResetFences(V.dev, 1, &g_zfg.fence[s]);
    VkCommandBuffer cb = g_zfg.cb[s]; VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT}; vkBeginCommandBuffer(cb, &bi);
    if (fresh == 2) { for (int i = 0; i < 2; i++) zfg_general(cb, &g_zfg.luma[i], ZFG_LV); for (int i = 0; i < 5; i++) zfg_general(cb, &g_zfg.motion[i], 1); zfg_general(cb, &g_zfg.old, 1); zfg_general(cb, &g_zfg.outi, 1); }
    const int made = g_zfg.have; const zfg_img *n = &g_zfg.luma[g_zfg.cur], *o = &g_zfg.luma[!g_zfg.cur], *m = g_zfg.motion;
    const int lin = im->fmt == VK_FORMAT_R8G8B8A8_SRGB || im->fmt == VK_FORMAT_B8G8R8A8_SRGB || im->fmt == VK_FORMAT_A8B8G8R8_SRGB_PACK32 || im->fmt == VK_FORMAT_R16G16B16A16_SFLOAT || im->fmt == VK_FORMAT_B10G11R11_UFLOAT_PACK32;
    zfg_push p = {{1.0f / im->w, 1.0f / im->h}, 4, 0, 0, 0.5f, (float)lin, 0};
    zfg_pass(cb, s, 0, ZFG_LUMA, n, im->full, im->full, im->full, g_zfg.lin, &p);
    for (uint32_t l = 1; l < ZFG_LV; l++) {   // its smaller levels
        vk_img_barrier_all(cb);
        VkImageBlit b = {{VK_IMAGE_ASPECT_COLOR_BIT, l - 1, 0, 1}, {{0, 0, 0}, {(int32_t)(n->w >> (l - 1)), (int32_t)(n->h >> (l - 1)), 1}}, {VK_IMAGE_ASPECT_COLOR_BIT, l, 0, 1}, {{0, 0, 0}, {(int32_t)(n->w >> l), (int32_t)(n->h >> l), 1}}};
        vkCmdBlitImage(cb, n->img, VK_IMAGE_LAYOUT_GENERAL, n->img, VK_IMAGE_LAYOUT_GENERAL, 1, &b, VK_FILTER_LINEAR); }
    if (made) {
        for (int l = 3; l >= 0; l--) { p.lvl = (float)l; p.texel = (float)(4 << l); p.mode = l == 3 ? 0 : l ? 1 : 2;   // 32, 16, 8 and 4 pixels a texel
            zfg_pass(cb, s, 4 - l, ZFG_MATCH, &m[3 - l], n->all, o->all, l == 3 ? n->all : m[2 - l].all, g_zfg.near, &p); }
        zfg_pass(cb, s, 5, ZFG_MEDIAN, &m[4], n->all, o->all, m[3].all, g_zfg.near, &p);
        zfg_pass(cb, s, 6, ZFG_WARP, &g_zfg.outi, im->full, g_zfg.old.all, m[4].all, g_zfg.lin, &p); }
    vk_img_barrier_all(cb);
    VkImageCopy c = {{VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {im->w, im->h, 1}};
    vkCmdCopyImage(cb, im->img, VK_IMAGE_LAYOUT_GENERAL, g_zfg.old.img, VK_IMAGE_LAYOUT_GENERAL, 1, &c);
    vk_img_barrier_all(cb); vkEndCommandBuffer(cb);
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 1, &cb, 0, NULL}; extern pthread_mutex_t g_vk_queue_mu;
    pthread_mutex_lock(&g_vk_queue_mu); VkResult r = vkQueueSubmit(V.q, 1, &si, g_zfg.fence[s]); pthread_mutex_unlock(&g_vk_queue_mu);
    if (r) { g_zfg.dead = 1; VKRED_ONCE(118, "Zero FG: its submission failed (%d); it stays off", r); return 0; }
    g_zfg.cur = !g_zfg.cur; g_zfg.have = 1; g_zfg.out.top_down = im->top_down; g_zfg.made += (uint64_t)made;
    return made;
}
// After a game frame's present, under g_present_mu: 1 when g_zfg.out is to be shown behind it. waiting: the game's next frame is here already
static int zfg_after(vkimg_t *im, int waiting) {
    int run = 0;
    if (zfg_on() != zfg_images(0)) { swap_destroy(); g_zfg.have = 0; g_zfg.last_ns = 0; g_zfg.streak = 0; return 0; }   // switched: a swapchain with the images it needs, at the next present
    if (zfg_on() && dm_menu_state() < 0 && !dm_external_active()) {
        const uint64_t was = g_zfg.last_ns, now = mono_ns(); run = zfg_due(&g_zfg.last_ns, &g_zfg.streak, now, g_refresh_ns ? g_refresh_ns : 16666667ull) && !waiting;
        g_zfg.per_ns = g_zfg.streak > 1 ? (g_zfg.per_ns * 7 + (now - was)) / 8 : was ? now - was : 0;
    } else g_zfg.last_ns = 0, g_zfg.streak = 0;
    if (run != atomic_load(&g_zfg_run)) atomic_store(&g_zfg_run, run);
    if (!run) { g_zfg.have = 0; return 0; }
    if (g_zfg.made - g_zfg.logged >= 300) { g_zfg.logged = g_zfg.made; VKLOG("[perf] Zero FG: %llu pictures generated, %llu shown (not counted as frames)", (unsigned long long)g_zfg.made, (unsigned long long)g_zfg.shown); }
    return zfg_make(im);
}
