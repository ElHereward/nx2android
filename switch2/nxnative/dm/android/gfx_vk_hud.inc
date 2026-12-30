// The performance overlay in the present pass (part of gfx_vk_present.c): takes the readings, has hud.h lay them out and draws the list with one instanced draw. The text is laid out
// again only when a reading or an option changes (as often as the player chose: fps_update, twice a second by default); the frame-time line, when shown, is rebuilt for each frame. The glyph atlas is uploaded once.
__attribute__((weak)) void dm_android_temps(int *gpu, int *cpu, int *bat) { (void)gpu; (void)cpu; (void)bat; }   // (front_android.c; absent in other builds)
__attribute__((weak)) void dm_android_power(int *mw, int *min) { *mw = *min = -1; }   // (front_android.c: the draw in mW and the minutes left; -1 not known, -2 charging)
__attribute__((weak)) int dm_android_battery(void) { return -1; }   // (front_android.c: the battery's charge, percent)
__attribute__((weak)) double dm_perf_period_ms(void) { return 0; }   // perf_android.c: the present period in force (the game's, or the adaptive step's when longer)
__attribute__((weak)) void dm_android_sysinfo(int full, dm_sysinfo *out) { (void)full; memset(out, 255, sizeof *out); }   // (front_android.c: the memory, the clocks, the busiest thread, the thermal status)
extern uint64_t g_gpu_ns;   // gfx_vk_core.c: the GPU's time on the game's submissions so far (0: a game that draws through the device's own OpenGL ES or Vulkan driver)
static struct { VkImage img; VkDeviceMemory mem; VkImageView view; VkSampler samp; VkDescriptorSetLayout dsl; VkPipelineLayout layout; VkDescriptorPool pool; VkDescriptorSet set; VkPipeline pipe; VkFormat pfmt;
                VkBuffer buf; VkDeviceMemory bufm; uint8_t *map; int uploaded, bad;
                hud_inst q[HUD_MAX]; int n, gn; uint32_t ver, slot[8]; hud_info info; int opts; float w, h; hud_place at; } g_hud;   // q, n: the text's quads, ver: their version, slot: the one each present slot's part of buf holds; gn: this frame's graph quads
#define HUD_SLOT (sizeof(hud_inst) * (HUD_MAX + HUD_GRAPH_N))
static int64_t g_fg_menu;   // the last time the pause menu was drawn (the game is held while it is open): an interval across it is no frame drop
static int fg_intervals(float *ms, int max) {   // newest first: the intervals (ms) between shown presents, at most max; 0 when fewer than two presents
    uint64_t h = atomic_load_explicit(&g_fg_head, memory_order_acquire), a, b = 0; int m = h > FG_RING - 1 ? FG_RING - 1 : (int)h, c = 0;   // (the oldest slot is the next one written)
    for (int j = 0; j < m && c < max; j++, b = a) {
        a = atomic_load_explicit(&g_fg_ts[(h - 1 - (uint64_t)j) & (FG_RING - 1)], memory_order_relaxed); if (!j || b <= a) continue;
        if (b - a > 2000000000ull) break;   // a pause (the background, a long load): the history before it is not shown
        if (g_fg_menu && a <= (uint64_t)g_fg_menu && (uint64_t)g_fg_menu < b) continue;   // the interval the menu held the game in
        ms[c++] = (float)(b - a) / 1e6f;
    }
    return c;
}
static struct { int w, h, dw, dh, hz; } g_hud_pic;   // present_window: the part of the game's picture shown, the display's window and its refresh rate
static void hud_read(hud_info *h, int level, int upd, int64_t now) {   // the readings a level shows, new ones every upd ms (fps_update)
    static uint64_t n0, gpu0; static int64_t t0, cpu0, last, fresh; static int was = -1, had = -1; static hud_info k;   // k: what is shown until the next span is over
    int64_t span = (int64_t)upd * 1000000, gap = last ? now - last : 0; last = now;   // gap: since the last present
    int held = dm_menu_state() >= 0, due = 0;
    if ((k.fps < 0 || had != level) && span > 500000000ll) span = 500000000ll;   // had: the level the last span measured; a first one, or one with new rows, does not wait for a long interval
    uint64_t n = atomic_load(&g_fps_frames), g = __atomic_load_n(&g_gpu_ns, __ATOMIC_RELAXED); int64_t dt = now - t0;
    int load = level >= FPSO_L_LINE, full = level == FPSO_L_FULL, table = full || level == FPSO_L_MEDIUM; double per = dm_perf_period_ms();
    if (t0 && held) { t0 = now; n0 = n; gpu0 = g; cpu0 = -1; }   // the pause menu over the held game: its overlay keeps the values from before
    else if (!t0 || gap > 2000000000ll) { k.fps = k.avg = k.low = k.low01 = k.ft_min = k.ft_max = k.cpu = k.gpu = -1; cpu0 = -1; t0 = 0; }   // the first frame, or after a pause in the presents (the menu, the background): measure anew
    else if (dt >= span && (n > n0 || dt >= 500000000ll)) {   // (at 1 ms: with each new frame of the game)
        due = 1; had = level;
        k.fps = (int)((double)(n - n0) * 1e9 / (double)dt + 0.5); k.gpu = g ? (int)fmin(100, (double)(g - gpu0) * 100 / (double)dt + 0.5) : -1; k.avg = k.low = k.low01 = k.ft_min = k.ft_max = k.cpu = -1;
        if (table) {
            static float ms[FG_RING]; int c = fg_intervals(ms, full ? FG_RING : HUD_GRAPH_N); float sum = 0, lo = 1e9f, hi = 0;
            for (int i = 0; i < c; i++) { sum += ms[i]; if (i < HUD_GRAPH_N) lo = fminf(lo, ms[i]), hi = fmaxf(hi, ms[i]); }
            if (c > 1) k.ft_min = (int)(lo * 10 + 0.5f), k.ft_max = (int)(hi * 10 + 0.5f);
            if (full && c > 1) k.avg = (int)(1000 * (float)c / sum + 0.5f), k.low = hud_low_fps(ms, c, 100), k.low01 = hud_low_fps(ms, c, 1000);
        }
    }
    if (!t0 || due) {
        if (load) {   // the whole process against all cores (an app may not read the other processes' share)
            struct timespec ts; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &ts); int64_t c = (int64_t)ts.tv_sec * 1000000000 + ts.tv_nsec; static long cores; if (!cores) { cores = sysconf(_SC_NPROCESSORS_CONF); if (cores < 1) cores = 1; }
            if (cpu0 >= 0 && due) k.cpu = (int)((double)(c - cpu0) * 100 / (double)dt / (double)cores + 0.5);
            cpu0 = c;
        } else cpu0 = -1;
        t0 = now; n0 = n; gpu0 = g;
    }
    // what other threads read (the draw, temperatures, memory, clocks): asked for with each frame, as that keeps them reading, and shown with the span's figures; at once in the
    // first seconds, after a change of the level and under the menu, so that no value stays missing for a whole long span
    hud_info v; memset(&v, 0, sizeof v); v.gpu_t = v.cpu_t = v.bat_t = -1000; v.bat_pct = v.mw = v.min = v.thread = v.gpu_mhz = v.cpu_mhz = v.ram = v.swap = v.pmem = v.throttle = -1;
    if (level >= FPSO_L_COMPACT) { dm_android_power(&v.mw, &v.min); v.bat_pct = dm_android_battery(); }
    if (load) { dm_android_temps(&v.gpu_t, &v.cpu_t, &v.bat_t); dm_sysinfo s; dm_android_sysinfo(full, &s); v.ram = s.ram; v.swap = s.swap; v.pmem = s.pmem; v.gpu_mhz = s.gpu_mhz; v.cpu_mhz = s.cpu_mhz; v.thread = s.thread; v.throttle = s.throttle; }
    if (level != was || gap > 2000000000ll || !fresh) { was = level; fresh = now + 5000000000ll; }
    if (due || held || now < fresh) { v.fps = k.fps; v.avg = k.avg; v.low = k.low; v.low01 = k.low01; v.ft_min = k.ft_min; v.ft_max = k.ft_max; v.cpu = k.cpu; v.gpu = k.gpu; k = v; }
    *h = k; h->target = per > 1 ? (int)(1000 / per + 0.5) : 0;
    if (full) {
        h->w = g_hud_pic.w; h->h = g_hud_pic.h; h->dw = g_hud_pic.dw; h->dh = g_hud_pic.dh; h->scale = OV_RES_PCT[dm_overlay_res()]; h->hz = g_hud_pic.hz;
        snprintf(h->driver, sizeof h->driver, "%s", g_vk_driver);
    }
}
static int hud_objects(void) {   // everything but the pipeline, once; 0: not available
    VkDescriptorSetLayoutBinding b = {0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo li = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO, NULL, 0, 1, &b}; VKCHK(vkCreateDescriptorSetLayout(V.dev, &li, NULL, &g_hud.dsl));
    VkPushConstantRange pr = {VK_SHADER_STAGE_VERTEX_BIT, 0, 6 * sizeof(float)};
    VkPipelineLayoutCreateInfo pl = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO, NULL, 0, 1, &g_hud.dsl, 1, &pr}; VKCHK(vkCreatePipelineLayout(V.dev, &pl, NULL, &g_hud.layout));
    VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1}; VkDescriptorPoolCreateInfo pi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO, NULL, 0, 1, 1, &ps};
    VKCHK(vkCreateDescriptorPool(V.dev, &pi, NULL, &g_hud.pool));
    VkDescriptorSetAllocateInfo da = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO, NULL, g_hud.pool, 1, &g_hud.dsl}; VKCHK(vkAllocateDescriptorSets(V.dev, &da, &g_hud.set));
    VkSamplerCreateInfo si = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO, NULL, 0, VK_FILTER_LINEAR, VK_FILTER_LINEAR, VK_SAMPLER_MIPMAP_MODE_NEAREST,
        VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE, VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE}; VKCHK(vkCreateSampler(V.dev, &si, NULL, &g_hud.samp));
    VkImageCreateInfo ic = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, NULL, 0, VK_IMAGE_TYPE_2D, VK_FORMAT_R8_UNORM, {HUD_AW, HUD_AH, 1}, 1, 1, VK_SAMPLE_COUNT_1_BIT, VK_IMAGE_TILING_OPTIMAL,
        VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT, VK_SHARING_MODE_EXCLUSIVE, 0, NULL, VK_IMAGE_LAYOUT_UNDEFINED};
    VKCHK(vkCreateImage(V.dev, &ic, NULL, &g_hud.img)); VkMemoryRequirements rq; vkGetImageMemoryRequirements(V.dev, g_hud.img, &rq);
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, rq.size, vk_mem_type(rq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0)};
    VKCHK(vkAllocateMemory(V.dev, &ai, NULL, &g_hud.mem)); VKCHK(vkBindImageMemory(V.dev, g_hud.img, g_hud.mem, 0));
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO, NULL, 0, g_hud.img, VK_IMAGE_VIEW_TYPE_2D, VK_FORMAT_R8_UNORM, {0}, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
    VKCHK(vkCreateImageView(V.dev, &vi, NULL, &g_hud.view));
    VkDescriptorImageInfo ii = {g_hud.samp, g_hud.view, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet wr = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET, NULL, g_hud.set, 0, 0, 1, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, &ii}; vkUpdateDescriptorSets(V.dev, 1, &wr, 0, NULL);
    // one mapped buffer: the quads of each of the 8 present slots (a slot's fence is waited for before it is written), then the atlas on its way to the image
    VkBufferCreateInfo bc = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, NULL, 0, 8 * HUD_SLOT + HUD_AW * HUD_AH, VK_BUFFER_USAGE_VERTEX_BUFFER_BIT | VK_BUFFER_USAGE_TRANSFER_SRC_BIT, VK_SHARING_MODE_EXCLUSIVE};
    VKCHK(vkCreateBuffer(V.dev, &bc, NULL, &g_hud.buf)); VkMemoryRequirements bq; vkGetBufferMemoryRequirements(V.dev, g_hud.buf, &bq);
    VkMemoryAllocateInfo bi = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, bq.size, vk_mem_type(bq.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT, 0)};
    VKCHK(vkAllocateMemory(V.dev, &bi, NULL, &g_hud.bufm)); VKCHK(vkBindBufferMemory(V.dev, g_hud.buf, g_hud.bufm, 0));
    void *p; VKCHK(vkMapMemory(V.dev, g_hud.bufm, 0, VK_WHOLE_SIZE, 0, &p)); g_hud.map = p;
    if (!hud_font_ok(hud_font_bin, sizeof hud_font_bin)) { VKRED_ONCE(97, "the performance overlay's letters (hud_font.bin) do not fit hud.h"); return 0; }
    memcpy(g_hud.map + 8 * HUD_SLOT, hud_font_bin + HUD_HEAD, (size_t)HUD_AW * HUD_AH);
    return 1;
}
static int hud_pipeline(void) {   // for the swapchain's format (every path that changes it waited for the device: swap_destroy)
    if (g_hud.pipe) { vkDestroyPipeline(V.dev, g_hud.pipe, NULL); g_hud.pipe = VK_NULL_HANDLE; }
    VkRenderPass rp = V.has_dynrender ? VK_NULL_HANDLE : ov_rp(); if (!V.has_dynrender && !rp) return 0;
    VkShaderModule vm, fm;
    VkShaderModuleCreateInfo vc = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sizeof hud_vert_spv, hud_vert_spv}; VKCHK(vkCreateShaderModule(V.dev, &vc, NULL, &vm));
    VkShaderModuleCreateInfo fc = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO, NULL, 0, sizeof hud_frag_spv, hud_frag_spv}; VKCHK(vkCreateShaderModule(V.dev, &fc, NULL, &fm));
    VkPipelineShaderStageCreateInfo ss[2] = {{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_VERTEX_BIT, vm, "main", NULL},
                                            {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, NULL, 0, VK_SHADER_STAGE_FRAGMENT_BIT, fm, "main", NULL}};
    VkVertexInputBindingDescription vb = {0, sizeof(hud_inst), VK_VERTEX_INPUT_RATE_INSTANCE};
    VkVertexInputAttributeDescription va[4] = {{0, 0, VK_FORMAT_R32G32B32A32_SFLOAT, offsetof(hud_inst, x0)}, {1, 0, VK_FORMAT_R32G32B32A32_SFLOAT, offsetof(hud_inst, u0)},
                                               {2, 0, VK_FORMAT_R8G8B8A8_UNORM, offsetof(hud_inst, rgba)}, {3, 0, VK_FORMAT_R32_SFLOAT, offsetof(hud_inst, r)}};
    VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO, NULL, 0, 1, &vb, 4, va};
    VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO, NULL, 0, VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST, 0};
    VkPipelineViewportStateCreateInfo vs = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO, NULL, 0, 1, NULL, 1, NULL};
    VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, NULL, 0, 0, 0, VK_POLYGON_MODE_FILL, VK_CULL_MODE_NONE, VK_FRONT_FACE_COUNTER_CLOCKWISE, 0, 0, 0, 0, 1};
    VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO, NULL, 0, VK_SAMPLE_COUNT_1_BIT};
    VkPipelineColorBlendAttachmentState ba = {1, VK_BLEND_FACTOR_SRC_ALPHA, VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA, VK_BLEND_OP_ADD, VK_BLEND_FACTOR_ZERO, VK_BLEND_FACTOR_ONE, VK_BLEND_OP_ADD, 0xf};
    VkPipelineColorBlendStateCreateInfo cbs = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO, NULL, 0, 0, 0, 1, &ba};
    VkDynamicState dyn[] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR}; VkPipelineDynamicStateCreateInfo dy = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO, NULL, 0, 2, dyn};
    VkPipelineRenderingCreateInfo rci = {VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO, NULL, 0, 1, &g_sfmt};
    VkGraphicsPipelineCreateInfo ci = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, rp ? NULL : &rci, 0, 2, ss, &vi, &ia, NULL, &vs, &rs, &ms, NULL, &cbs, &dy, g_hud.layout, rp};
    VkResult r = vkCreateGraphicsPipelines(V.dev, V.pcache, 1, &ci, NULL, &g_hud.pipe); vk_pipeline_cache_changed();
    vkDestroyShaderModule(V.dev, vm, NULL); vkDestroyShaderModule(V.dev, fm, NULL);
    if (r) { VKRED_ONCE(96, "performance overlay pipeline failed: %d", r); g_hud.pipe = VK_NULL_HANDLE; return 0; }
    g_hud.pfmt = g_sfmt; return 1;
}
// Before the target's rendering scope: this frame's quads into present slot k's part of the buffer (its fence has signalled) and, once, the atlas into its image. 0: nothing to draw
static int hud_ready(VkCommandBuffer cb, uint32_t k, int64_t now) {
    if (g_hud.bad) return 0;
    if (!g_hud.dsl && !hud_objects()) { g_hud.bad = 1; return 0; }
    if (g_hud.pfmt != g_sfmt && !hud_pipeline()) { g_hud.bad = 1; return 0; }
    if (!g_hud.uploaded) {
        VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER, NULL, 0, VK_ACCESS_TRANSFER_WRITE_BIT, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL,
            VK_QUEUE_FAMILY_IGNORED, VK_QUEUE_FAMILY_IGNORED, g_hud.img, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &b);
        VkBufferImageCopy c = {8 * HUD_SLOT, HUD_AW, 0, {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {0, 0, 0}, {HUD_AW, HUD_AH, 1}};
        vkCmdCopyBufferToImage(cb, g_hud.buf, g_hud.img, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &c);
        b.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; b.dstAccessMask = VK_ACCESS_SHADER_READ_BIT; b.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL; b.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 0, NULL, 0, NULL, 1, &b);
        g_hud.uploaded = 1;
    }
    float W = (float)g_sext.width, H = (float)g_sext.height; int o = dm_fps_opts(); hud_info h; hud_read(&h, fpso_level(o), FPSO_UPD_MS[fpso_upd(o)], now);
    if (!g_hud.ver || o != g_hud.opts || W != g_hud.w || H != g_hud.h || memcmp(&h, &g_hud.info, sizeof h)) {
        g_hud.info = h; g_hud.opts = o; g_hud.w = W; g_hud.h = H; g_hud.ver++;
        g_hud.n = hud_build(&h, o, W, H, g_hud.q, HUD_MAX, &g_hud.at);
    }
    g_hud.gn = 0; if (!g_hud.n) return 0;
    hud_inst *dst = (hud_inst *)(void *)(g_hud.map + k * HUD_SLOT);
    if (g_hud.slot[k] != g_hud.ver) { memcpy(dst, g_hud.q, (size_t)g_hud.n * sizeof *dst); g_hud.slot[k] = g_hud.ver; }
    if (g_hud.at.graph[2] > g_hud.at.graph[0]) { float ms[HUD_GRAPH_N]; hud_inst gq[HUD_GRAPH_N]; int c = fg_intervals(ms, HUD_GRAPH_N);   // (built beside: the buffer is write-combined)
        g_hud.gn = hud_graph(&g_hud.at, ms, c, gq, HUD_GRAPH_N); memcpy(dst + g_hud.n, gq, (size_t)g_hud.gn * sizeof *dst); }
    return 1;
}
static void hud_draw(VkCommandBuffer cb, uint32_t k) {   // inside the scope; the pipeline and its set are the caller's to bind again
    float pc[6] = {(float)g_sext.width, (float)g_sext.height, HUD_AW, HUD_AH, g_sfmt == VK_FORMAT_R8G8B8A8_SRGB || g_sfmt == VK_FORMAT_B8G8R8A8_SRGB ? 1.0f : 0.0f, g_turn}; VkDeviceSize off = k * HUD_SLOT;
    vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_hud.pipe); vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, g_hud.layout, 0, 1, &g_hud.set, 0, NULL);
    vkCmdPushConstants(cb, g_hud.layout, VK_SHADER_STAGE_VERTEX_BIT, 0, sizeof pc, pc); vkCmdBindVertexBuffers(cb, 0, 1, &g_hud.buf, &off);
    vkCmdDraw(cb, 6, (uint32_t)(g_hud.n + g_hud.gn), 0, 0);
}
static VkRect2D hud_area(void) {   // the part of the window it touches: alone on the screen, the pass loads and stores no more than that
    int x0 = (int)g_hud.at.box[0] & ~15, y0 = (int)g_hud.at.box[1] & ~15, x1 = ((int)ceilf(g_hud.at.box[2]) + 15) & ~15, y1 = ((int)ceilf(g_hud.at.box[3]) + 15) & ~15;
    if (x1 > (int)g_sext.width) x1 = (int)g_sext.width; if (y1 > (int)g_sext.height) y1 = (int)g_sext.height;
    return (VkRect2D){{x0, y0}, {(uint32_t)(x1 - x0), (uint32_t)(y1 - y0)}};
}
