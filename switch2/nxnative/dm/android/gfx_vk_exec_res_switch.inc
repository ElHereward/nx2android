// Part of gfx_vk_exec.c: the 3D resolution changed in play (DM_VK_RES_SCALE, the pause menu's row).
// A shader that reads gl_FragCoord or single texels has a variant for every percentage (rs_variant, rs_texel), so a new percentage met each of them for the first time, one after
// the other on the replay thread: Fire Emblem Fortune's Weave stood still for 6.7 s (107 pipelines) and 7.0 s (124) at the changes of one evening. So the picture keeps the old
// percentage while the pipelines of RS_GATHER presents are noted and several threads build their variants, and the change is taken when they are there. The variants of all the
// other pipelines made so far (1,661 there, 23 s on every core) follow after the change on two threads of low priority. What the guess below misses is built at its draw as before.
enum { RS_GATHER = 8 };   // presents: some passes are drawn every second or fourth one only
enum { RSJ_IDLE, RSJ_GATHER, RSJ_DRAWN, RSJ_REST };
static struct { pkey *g; uint64_t (*c)[5]; size_t ng, nc, next, left; int pct, phase, stop; uint64_t t0, until; } g_rsj;   // the job: graphics keys, then compute keys
static uint64_t rs_small_mask(vkshader_t *s) { if (!s) return 0; (void)rs_texel(s, 0); return s->rs_fix ? s->rs_texel & s->rs_scene : 0; }
static void *rs_switch_thread(void *arg) {
    pthread_setname_np(pthread_self(), "vk res switch"); setpriority(PRIO_PROCESS, 0, arg ? 15 : 5);
    for (;;) {
        size_t i = __atomic_fetch_add(&g_rsj.next, 1, __ATOMIC_RELAXED); if (i >= g_rsj.ng + g_rsj.nc) break;
        if (__atomic_load_n(&g_rsj.stop, __ATOMIC_RELAXED)) ;
        else if (i < g_rsj.ng) pipe_make(&g_rsj.g[i]);
        else { const uint64_t *c = g_rsj.c[i - g_rsj.ng]; vkshader_t *cs = vk_shader(c[0], 5); VkPipeline p = cs ? compute_build(cs, c[1], c[2], c[3], c[4]) : (VkPipeline)1;
            pthread_mutex_lock(&g_cpipe_mu); if (!nvn_hm_get(&g_cpipes, c)) nvn_hm_put(&g_cpipes, c, p); else if (p != (void *)1) vkDestroyPipeline(V.dev, p, NULL); pthread_mutex_unlock(&g_cpipe_mu); }
        __atomic_sub_fetch(&g_rsj.left, 1, __ATOMIC_ACQ_REL);   // (the last access to the job)
    }
    return NULL;
}
static void rs_job_add(nvn_hmap *seen, const pkey *k) {   // (under g_pipe_mu)
    if (nvn_hm_get(&g_pipes, k) || nvn_hm_get(seen, k)) return;
    pkey *g = realloc(g_rsj.g, (g_rsj.ng + 1) * sizeof *g); if (!g) return;
    g_rsj.g = g; g[g_rsj.ng++] = *k; nvn_hm_put(seen, k, (void *)1);
}
static void rs_job_variants(nvn_hmap *seen, pkey k, int pct) {   // (under g_pipe_mu) what a pipeline becomes at pct
    if (!k.key[1] || k.raster_discard || k.alt || k.flat || k.up) return;
    k.fdz &= 0xff; k.rs_pct = 0; for (int s = 0; s < 3; s++) k.sm[s] = 0;
    if (pct >= 100) { rs_job_add(seen, &k); return; }   // (a pair first met at the lower percentage)
    vkshader_t *fs = vk_shader(k.key[1], 1); if (!fs) return;
    uint64_t sm = 0; for (int s = 0; s < 3; s++) if (k.key[s]) sm |= k.sm[s] = rs_small_mask(vk_shader(k.key[s], s));
    (void)rs_texel(fs, 0); if (sm) { k.rs_pct = (uint32_t)pct; rs_job_add(seen, &k); }   // drawn at full size, reading a small image
    if (fs->rs_coord) { k.fdz |= (uint32_t)pct << 8; rs_job_add(seen, &k); }
}
static void rs_job_collect(int pct, int drawn) {   // the variants of the noted pipelines and of every kernel, or of every pipeline made so far
    free(g_rsj.g); free(g_rsj.c); g_rsj.g = NULL; g_rsj.c = NULL; g_rsj.ng = g_rsj.nc = g_rsj.next = 0;
    nvn_hmap seen = {.klen = sizeof(pkey)}; const nvn_hmap *from = drawn ? &g_rs_drawn : &g_pipes;
    pthread_mutex_lock(&g_pipe_mu);
    for (uint32_t i = 0; i < from->cap; i++) {
        void *p = from->vals[i]; if (!p || (!drawn && (p == (void *)1 || p == (void *)PIPE_PENDING))) continue;
        pkey k; memcpy(&k, from->keys + (size_t)i * from->klen, sizeof k); rs_job_variants(&seen, k, pct);
    }
    pthread_mutex_unlock(&g_pipe_mu); free(seen.keys); free(seen.vals);
    if (!drawn) return;
    nvn_hmap cseen = {.klen = 40};
    pthread_mutex_lock(&g_cpipe_mu);
    for (uint32_t i = 0; i < g_cpipes.cap; i++) {
        void *p = g_cpipes.vals[i]; if (!p || p == (void *)1) continue;
        uint64_t c[5]; memcpy(c, g_cpipes.keys + (size_t)i * g_cpipes.klen, sizeof c);
        c[3] = pct < 100 ? rs_small_mask(vk_shader(c[0], 5)) : 0; c[4] = c[3] ? (uint64_t)pct : 0;
        if (nvn_hm_get(&g_cpipes, c) || nvn_hm_get(&cseen, c)) continue;
        void *n = realloc(g_rsj.c, (g_rsj.nc + 1) * sizeof *g_rsj.c); if (!n) break;
        g_rsj.c = n; memcpy(g_rsj.c[g_rsj.nc++], c, sizeof c); nvn_hm_put(&cseen, c, (void *)1);
    }
    pthread_mutex_unlock(&g_cpipe_mu); free(cseen.keys); free(cseen.vals);
}
static int rs_job_start(int phase, int nt) {   // 1: threads are at it
    if (g_rsj.ng + g_rsj.nc == 0) return 0;
    g_rsj.left = g_rsj.ng + g_rsj.nc; g_rsj.stop = 0; g_rsj.t0 = tick(); int up = 0;
    for (int i = 0; i < nt; i++) { pthread_t t; pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); up += pthread_create(&t, &a, rs_switch_thread, phase == RSJ_REST ? (void *)1 : NULL) == 0; pthread_attr_destroy(&a); }
    if (up) g_rsj.phase = phase;
    return up > 0;
}
static int rs_switch(int want) {   // x_read, the replay thread: the percentage to draw at from here on
    static int first = 1; if (first) { first = 0; return want; }   // (the start: program_prep_start builds for it)
    if (g_rsj.phase == RSJ_IDLE && want == g_rs_pct) return want;
    if (g_rsj.phase == RSJ_GATHER) {
        if (g_tex_frame < g_rsj.until) return g_rs_pct;
        g_rs_gather = 0; g_rsj.phase = RSJ_IDLE; if (want == g_rs_pct) return want;
        g_rsj.pct = want; rs_job_collect(want, 1);
        return rs_job_start(RSJ_DRAWN, sysconf(_SC_NPROCESSORS_ONLN) > 5 ? 4 : 2) ? g_rs_pct : want;
    }
    if (g_rsj.phase == RSJ_DRAWN || g_rsj.phase == RSJ_REST) {
        if (g_rsj.phase == RSJ_REST && want != g_rs_pct) __atomic_store_n(&g_rsj.stop, 1, __ATOMIC_RELAXED);
        if (__atomic_load_n(&g_rsj.left, __ATOMIC_ACQUIRE)) return g_rs_pct;   // (also when the player went on to another step: that one follows)
        const int drawn = g_rsj.phase == RSJ_DRAWN;
        VKLOG("3D resolution %d %%: %zu pipelines and %zu kernels %s in %.1f s", g_rsj.pct, g_rsj.ng, g_rsj.nc, drawn ? "built ahead" : g_rsj.stop ? "left behind" : "more", (double)(tick() - g_rsj.t0) / 1e9);
        g_rsj.phase = RSJ_IDLE;
        if (drawn && g_rsj.pct == want) { rs_job_collect(want, 0); rs_job_start(RSJ_REST, 2); return want; }
        if (want == g_rs_pct) return want;
    }
    free(g_rs_drawn.keys); free(g_rs_drawn.vals); g_rs_drawn = (nvn_hmap){.klen = sizeof(pkey)};
    g_rs_gather = 1; g_rsj.until = g_tex_frame + RS_GATHER; g_rsj.phase = RSJ_GATHER;
    return g_rs_pct;
}
