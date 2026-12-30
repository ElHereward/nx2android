// Part of gfx_vk_exec.c: a game's programs compiled before their first draw (dev's gfx_vk_exec_pipelines.inc)
#include <CommonCrypto/CommonDigest.h>
// ---- the game's programs compiled before play (DM_VK_PROGRAM_PREP=1, a profile's, start-up; porter puts the list, vk_programs.bin, into the data pack). The record above
// covers what this device met before; the first visit to a place still built its pipelines in the middle of play. Animal Crossing: New Horizons (which needs
// DM_VK_ASYNC_PIPE=0: a draw left out flashes black) built 393 of them on the replay thread in its first 217 s on a Snapdragon 8 Gen 2, 16 s in all, up to 2,013 ms in one
// frame. Nearly all of a build is the compile of the two shaders, which the draw's other state hardly changes: with them in the driver's pipeline cache the same build took
// 0.05 ms instead of 46 (Turnip). So every vertex + fragment pair of the game's shader files is built once into a pipeline with a plain state, which is thrown away; V.pcache
// keeps the compiled shaders. It runs once for each driver, on every core, while the game is held with a panel that shows the progress (front_android.c dm_prep_progress);
// the player can go on at once (the rest then runs below the game's threads). No draw is left out or drawn differently, whatever the outcome here.
#define PROGRAMS_MAGIC 0x32475250u   // "PRG2", the number of rows, then the rows (vertex key, fragment key, their integer-view bindings, the fragment shader's bindings read by texel from a small image of the 3D resolution; porter/pipeline.py programs_file: a profile's shader_drawn.tsv, else the pairs of the game's files)
enum { PREP_COLS = 5 }; static uint64_t (*g_prep)[PREP_COLS]; static size_t g_prep_n; static size_t g_prep_next, g_prep_left; static uint64_t g_prep_t0; static uint8_t g_prep_hash[32];
#define PREP_CACHE_MAX (1792u << 20)   // a long list ends here: a cache over PCACHE_MAX_BYTES (2 GB) is not saved at all, and play adds to it (about 28 KB a pair with Turnip,
// 80 with the variants). Entries of an older list or another 3D resolution stay in it: Fire Emblem Fortune's Weave's held 217 MB after one evening and 317 with a second resolution, so at 192 and at 320 a changed list was not prepared
static _Atomic size_t g_prep_built; static _Atomic int g_prep_full;
__attribute__((weak)) void dm_prep_progress(int permille) { (void)permille; }   // front_android.c: 0..1000 the panel's bar, -1 done
__attribute__((weak)) int dm_prep_background(void) { return 1; }                 // front_android.c: 1 once the player went on
static int g_prep_fdz;   // the list has a fragment shader that writes its depth: draws on that depth buffer take a variant of theirs (prepare_draw's fdz), so each pair is built with it too
static void program_build(uint64_t vs, uint64_t fs, uint32_t flip, const uint64_t um[2], uint64_t sm, int fdz) {   // um, sm: a recorded variant's masks (vk_shader_module); um NULL: none
    if (sm && (g_rs_pct >= 100 || !fs)) return;   // (a small image's variant, at full resolution)
      // fs 0: depth only; flip: the integer inputs fetched with the other sign than the shader declares (build_pipeline's vi_flip)
    vkshader_t *stg[3] = {vk_shader(vs, 0), fs ? vk_shader(fs, 1) : NULL, NULL}; if (!stg[0] || (fs && !stg[1]) || stg[0]->xfb) return;
    pkey k; memset(&k, 0, sizeof k); k.key[0] = vs; k.key[1] = fs; k.topo = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST; k.mode = 2; k.samples = 1; k.dfmt = VK_FORMAT_D32_SFLOAT; k.dt = k.dw = 1;
    for (uint32_t l = 0; l < 16; l++) if (stg[0]->local[0] >> l & 1)
        k.attr[k.nattr++] = (typeof(k.attr[0])){l, 16, (stg[0]->local[1] | stg[0]->local[2]) >> l & 1 ? (stg[0]->local[1] ^ flip) >> l & 1 ? VK_FORMAT_R32G32B32A32_SINT : VK_FORMAT_R32G32B32A32_UINT : VK_FORMAT_R32G32B32A32_SFLOAT, 0};
    if (stg[1] && g_rs_pct < 100 && ((void)rs_texel(stg[1], 0), stg[1]->rs_coord)) k.fdz = (uint32_t)g_rs_pct << 8;   // the 3D resolution's variant (rs_variant)
    if (um) { k.um[0] = um[0]; k.um[1] = um[1]; } if ((k.sm[1] = sm)) k.rs_pct = (uint32_t)g_rs_pct;
    if (k.nattr) k.bind[k.nbind++] = (typeof(k.bind[0])){16, 0, 0, 0};
    for (uint32_t i = 0; stg[1] && i < 8; i++) if (stg[1]->out_locs >> i & 1) k.ncol = i + 1;
    for (uint32_t i = 0; i < k.ncol; i++) { k.cfmt[i] = VK_FORMAT_R8G8B8A8_UNORM; k.wmask[i] = 0xf; }
    VkDescriptorSetLayout dsl[VK_NSETS] = {vk_tbl_dsl()}; int nsets = 1;
    for (int s = 0; s < 2; s++) if (stg[s]) { dsl[stg[s]->set] = stg[s]->dsl; if (stg[s]->set + 1 > nsets) nsets = stg[s]->set + 1; }
    VkPipeline p = build_pipeline(&k, vk_pipeline_layout(dsl, nsets), stg); if (p != (void *)1) vkDestroyPipeline(V.dev, p, NULL);
    if (!fdz || !stg[1] || stg[1]->depth_repl) return;
    k.fdz |= 1; p = build_pipeline(&k, vk_pipeline_layout(dsl, nsets), stg); if (p != (void *)1) vkDestroyPipeline(V.dev, p, NULL);   // (the vertex shader comes from the cache)
}
static void *program_prep_thread(void *arg) {
    int me = (int)(intptr_t)arg, low = 0; pthread_setname_np(pthread_self(), "vk program prep");
    for (;;) {
        if (!low && dm_prep_background()) { low = 1; setpriority(PRIO_PROCESS, 0, 10); if (me >= 3) break; }   // the player went on: three threads, below the game's
        size_t i = __atomic_fetch_add(&g_prep_next, 1, __ATOMIC_RELAXED); if (i >= g_prep_n) break;
        if (!g_prep_full) {
            program_build(g_prep[i][0], g_prep[i][1], 0, &g_prep[i][2], g_prep[i][4], g_prep_fdz); size_t bytes = 0;
            if (++g_prep_built % 128 == 0 && vkGetPipelineCacheData(V.dev, V.pcache, &bytes, NULL) == VK_SUCCESS && bytes > PREP_CACHE_MAX) g_prep_full = 1;
        }
        size_t left = __atomic_sub_fetch(&g_prep_left, 1, __ATOMIC_ACQ_REL);
        dm_prep_progress((int)((g_prep_n - left) * 1000 / g_prep_n));
        if (left) continue;
        void vk_pipeline_cache_save(void); void vk_prep_note(const uint8_t list[32]); int vk_pipeline_cache_renew(void); int renew = g_prep_full && vk_pipeline_cache_renew();
        VKLOG("programs prepared: %zu of %zu in %.1f s (DM_VK_PROGRAM_PREP)%s; %s", (size_t)g_prep_built, g_prep_n, (tick() - g_prep_t0) / 1e9, g_prep_full ? ", the cache is full" : "", renew ? "all of them at the next start, with an empty cache" : "not again with this driver");
        vk_pipeline_cache_save(); if (!renew) vk_prep_note(g_prep_hash);
        dm_prep_progress(-1);
    }
    return NULL;
}
static void pa_masks(const uint64_t *rows, size_t n, int cols);
static void program_prep_start(void) {
    const char *e = getenv("DM_VK_PROGRAM_PREP"), *root = getenv("DM_ROOT"); if (!e || !atoi(e) || !root || !V.pcache || getenv("DM_VK_NOPREWARM")) return;
    char path[1024]; snprintf(path, sizeof path, "%s/vk_programs.bin", root); FILE *f = fopen(path, "rb"); uint32_t h[2] = {0};
    if (!f || fread(h, sizeof h, 1, f) != 1 || h[0] != PROGRAMS_MAGIC || !h[1] || h[1] > 1u << 20 || !(g_prep = malloc((size_t)h[1] * sizeof *g_prep)) || fread(g_prep, sizeof *g_prep, h[1], f) != h[1]) {
        VKLOG("[RED] DM_VK_PROGRAM_PREP: no whole program list at %s: programs are compiled at their first draw", path); if (f) fclose(f); free(g_prep); g_prep = NULL; return; }
    fclose(f); g_prep_n = g_prep_left = h[1]; pa_masks(g_prep[0], g_prep_n, PREP_COLS); { CC_SHA256_CTX c; int32_t pct = g_rs_pct; CC_SHA256_Init(&c); CC_SHA256_Update(&c, g_prep, (CC_LONG)(g_prep_n * sizeof *g_prep)); CC_SHA256_Update(&c, &pct, sizeof pct); CC_SHA256_Final(g_prep_hash, &c); }   // (another resolution has other variants)
    int vk_prep_noted(const uint8_t list[32]); if (vk_prep_noted(g_prep_hash)) { VKLOG("programs: all %zu prepared in an earlier run with this driver", g_prep_n); free(g_prep); g_prep = NULL; return; }
    long nc = sysconf(_SC_NPROCESSORS_ONLN); int nt = nc > 1 ? (int)nc : 1; g_prep_t0 = tick(); dm_prep_progress(0);
    for (size_t i = 0; i < g_prep_n && g_fdz && !g_prep_fdz; i++) { vkshader_t *fs = g_prep[i][1] ? vk_shader(g_prep[i][1], 1) : NULL; g_prep_fdz = fs && fs->depth_repl; }
    VKLOG("programs: preparing %zu on %d threads before play (DM_VK_PROGRAM_PREP)%s", g_prep_n, nt, g_prep_fdz ? ", each with its depth-writing variant" : "");
    for (int i = 0; i < nt; i++) { pthread_t t; pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); pthread_create(&t, &a, program_prep_thread, (void *)(intptr_t)i); pthread_attr_destroy(&a); }
}
// ---- programs compiled as soon as the game sets them (DM_VK_PROGRAM_AHEAD=1, a profile's, start-up). A list from the game's files (above) has only the pairs those files
// make: of the 380 that Pokemon Shield drew with up to its first town, 23 were in it, as its models' shaders are paired by the game. But the game sets its programs while a
// place loads, before it draws them. Built one after the other at their first draws into new targets (async_pipe leaves those alone), 652 pipelines held the picture for
// 2.9 and 4.5 s on a Snapdragon 8 Elite, 10.3 s in another run, which looks like a freeze. So each vertex + fragment pair is queued at SetShaders and built by several
// threads into V.pcache (program_build), and the draw's own build then finds its shaders there. A draw that meets a pair in work waits for it; one still queued is built by
// the replay thread itself, while the others go on. No draw is left out. For a game that sets everything at its start it does little (Animal Crossing: about 2,940)
enum { PA_QUEUED = 1, PA_WORK, PA_DONE };   // g_pa_seen's values
typedef struct { uint64_t vs, fs, flip; } pa_pair;   // fs 0: no fragment stage; flip: program_build's
static nvn_hmap g_pa_seen = {.klen = sizeof(pa_pair)}; static pa_pair *g_pa_q; static size_t g_pa_head, g_pa_n, g_pa_cap; static int g_pa_on;
static pthread_mutex_t g_pa_mu = PTHREAD_MUTEX_INITIALIZER; static pthread_cond_t g_pa_cv = PTHREAD_COND_INITIALIZER, g_pa_done_cv = PTHREAD_COND_INITIALIZER;
static uint64_t g_pa_built, g_pa_ns, g_pa_taken, g_pa_waits, g_pa_wait_ns;   // under g_pa_mu
// The list's integer views of a pair, for the pairs built here: the plain variant would be one no draw takes
typedef struct { uint64_t um[2]; } pa_mask; static nvn_hmap g_pa_masks = {.klen = sizeof(pa_pair)};   // under g_pa_mu
static void pa_masks(const uint64_t *rows, size_t n, int cols) {
    if (!g_pa_on) return;
    pthread_mutex_lock(&g_pa_mu);
    for (size_t i = 0; i < n; i++) { const uint64_t *r = rows + i * (size_t)cols; pa_pair k = {r[0], r[1], 0}; pa_mask *m = r[2] || r[3] ? malloc(sizeof *m) : NULL; if (m) { *m = (pa_mask){{r[2], r[3]}}; nvn_hm_put(&g_pa_masks, &k, m); } }
    pthread_mutex_unlock(&g_pa_mu);
}
static void pa_queue(pa_pair k) {
    pthread_mutex_lock(&g_pa_mu);
    if (!nvn_hm_get(&g_pa_seen, &k)) {
        if (g_pa_n == g_pa_cap) { size_t c = g_pa_cap ? g_pa_cap * 2 : 1024; pa_pair *q = realloc(g_pa_q, c * sizeof *q); if (q) { g_pa_q = q; g_pa_cap = c; } }
        if (g_pa_n < g_pa_cap) { g_pa_q[g_pa_n++] = k; nvn_hm_put(&g_pa_seen, &k, (void *)PA_QUEUED); pthread_cond_signal(&g_pa_cv); }
    }
    pthread_mutex_unlock(&g_pa_mu);
}
int vk_shader_stage(uint64_t key);
static void program_set(const uint8_t key[6][8], int n) {   // (the game's thread, in SetShaders)
    if (n != 2) return;
    uint64_t a = key64(key[0]), b = key64(key[1]); int sa = vk_shader_stage(a), sb = vk_shader_stage(b);
    if (sa == 0 && sb == 1) pa_queue((pa_pair){a, b, 0}); else if (sa == 1 && sb == 0) pa_queue((pa_pair){b, a, 0});
}
static int pa_next(pa_pair *k) {   // the oldest pair still queued (under g_pa_mu); 0: none
    while (g_pa_head < g_pa_n) { *k = g_pa_q[g_pa_head++]; if (nvn_hm_get(&g_pa_seen, k) == (void *)PA_QUEUED) { nvn_hm_put(&g_pa_seen, k, (void *)PA_WORK); return 1; } }
    g_pa_head = g_pa_n = 0; return 0;
}
static void *program_ahead_thread(void *arg) {
    (void)arg; pthread_setname_np(pthread_self(), "vk prog ahead"); setpriority(PRIO_PROCESS, 0, 5);
    pthread_mutex_lock(&g_pa_mu);
    for (;;) {
        pa_pair k; while (!pa_next(&k)) pthread_cond_wait(&g_pa_cv, &g_pa_mu);
        const pa_mask *m = nvn_hm_get(&g_pa_masks, &(pa_pair){k.vs, k.fs, 0}); pthread_mutex_unlock(&g_pa_mu);
        uint64_t t0 = tick(); program_build(k.vs, k.fs, (uint32_t)k.flip, m ? m->um : NULL, 0, 0); uint64_t ns = tick() - t0;
        pthread_mutex_lock(&g_pa_mu); nvn_hm_put(&g_pa_seen, &k, (void *)PA_DONE); g_pa_built++; g_pa_ns += ns; pthread_cond_broadcast(&g_pa_done_cv);
        static uint64_t last; if (g_pa_head >= g_pa_n && tick() - last > 5000000000ull) { last = tick();
            VKLOG("programs built ahead so far: %llu in %.0f ms of work; the draws were first for %llu and waited for %llu, %.0f ms (DM_VK_PROGRAM_AHEAD)",
                  (unsigned long long)g_pa_built, g_pa_ns / 1e6, (unsigned long long)g_pa_taken, (unsigned long long)g_pa_waits, g_pa_wait_ns / 1e6); }
    }
    return NULL;
}
void vk_program_ahead_init(void) {   // before the game's first SetShaders (env.txt is read by then)
    extern void (*g_nvn_on_program)(const uint8_t (*)[8], int);
    const char *e = getenv("DM_VK_PROGRAM_AHEAD"); if (!e || !atoi(e)) return;
    g_pa_on = 1; g_nvn_on_program = program_set;
}
static void program_ahead_start(void) {   // once V is up
    if (!g_pa_on || !V.pcache) return;
    long nc = sysconf(_SC_NPROCESSORS_ONLN); int nt = nc > 3 ? (int)nc - 2 : 1;
    for (int i = 0; i < nt; i++) { pthread_t t; pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setdetachstate(&a, PTHREAD_CREATE_DETACHED); pthread_create(&t, &a, program_ahead_thread, NULL); pthread_attr_destroy(&a); }
}
static void program_ahead_take(const pkey *key) {   // the replay thread, before it builds a pipeline itself
    if (!g_pa_on || key->key[2]) return;
    pa_pair k = {key->key[0], key->key[1], 0};
    pthread_mutex_lock(&g_pa_mu); void *st = nvn_hm_get(&g_pa_seen, &k);
    if (st == (void *)PA_QUEUED) { nvn_hm_put(&g_pa_seen, &k, (void *)PA_DONE); g_pa_taken++; }
    else if (st == (void *)PA_WORK) { uint64_t t0 = tick(); g_pa_waits++; while (nvn_hm_get(&g_pa_seen, &k) == (void *)PA_WORK) pthread_cond_wait(&g_pa_done_cv, &g_pa_mu); g_pa_wait_ns += tick() - t0; }
    pthread_mutex_unlock(&g_pa_mu);
}
