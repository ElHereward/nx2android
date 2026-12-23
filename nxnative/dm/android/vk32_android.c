// vk32_android.c: Vulkan for a 32-bit game (AArch32, translated: host/hle_arm32.c). vk_android.c passes a 64-bit game's structures to the driver as they are; a 32-bit
// game's have 4-byte pointers, size_t and dispatchable handles, so each call goes through a function of vk32_gen.h (dm/tools/gen_vk32.py) that copies what differs and
// then calls what a 64-bit game would get (vk_android.c's wrapper or the driver). Here is what the generated code stands on:
//   · dispatchable handles (instance, device, queue, command buffer) are tokens in the game, one per driver object, never given back: a driver reuses the addresses
//   · copies live in a per-thread arena for the length of one call
//   · mapped memory must lie in the game's 4 GiB window: the driver maps it at an address chosen here (VK_EXT_map_memory_placed; Turnip has it), above the heap. A memory
//     object is mapped whole at its first vkMapMemory and stays so until it is freed; freeing keeps the addresses reserved, so that nothing else lands in the window
//   · callbacks into the game (allocators, debug messages) are left out, as for a 64-bit game
#define DM_ARM32_IMPL
#include "../host/hle.h"
#include "../host/arm32.h"
#include <pthread.h>
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan_core.h>

#define V32RED(...) do { static atomic_int once_; if (!atomic_exchange(&once_, 1)) LOG("[vk guest] [RED] " __VA_ARGS__); } while (0)
typedef struct { const char *name; void (*fn)(arm32_ctx_t *c, void *host_fn); } vk32_ent;
PFN_vkVoidFunction vk_guest_device_fn(const char *name);   // vk_android.c: the driver's own function on the game's device
void *dm_vk32_bridge(const char *name);

// ---------- dispatchable handles ----------
#define OBJ_MAX 65536u   // tokens 0x40000000 | k << 4
#define OBJ_TAG 0x40000000u
static void *_Atomic g_obj[OBJ_MAX];
static uint32_t g_obj_at[OBJ_MAX * 2];   // host address -> k, open addressing
static uint32_t g_nobj = 1;
static pthread_mutex_t obj_mu = PTHREAD_MUTEX_INITIALIZER;

static void *vk32_obj(uint32_t tok) {
    if (!tok) return NULL;
    uint32_t k = (tok & ~OBJ_TAG) >> 4;
    void *p = (tok & 0xF000000Fu) == OBJ_TAG && k < OBJ_MAX ? atomic_load_explicit(&g_obj[k], memory_order_acquire) : NULL;
    if (!p) V32RED("%#x is no Vulkan object the game was given", tok);
    return p;
}
static uint32_t vk32_token(const void *p) {
    if (!p) return 0;
    uint32_t h = (uint32_t)(((uint64_t)(uintptr_t)p * 0x9E3779B97F4A7C15ull) >> 47);   // 17 bits
    pthread_mutex_lock(&obj_mu);
    for (;; h = (h + 1) & (OBJ_MAX * 2 - 1)) {
        uint32_t k = g_obj_at[h];
        if (k && atomic_load_explicit(&g_obj[k], memory_order_relaxed) != p) continue;
        if (!k) {
            if (g_nobj == OBJ_MAX) die("[RED] vk32: more than %u Vulkan objects", OBJ_MAX);
            k = g_obj_at[h] = g_nobj++;
            atomic_store_explicit(&g_obj[k], (void *)p, memory_order_release);
        }
        pthread_mutex_unlock(&obj_mu);
        return OBJ_TAG | k << 4;
    }
}

// ---------- arguments (AAPCS32, hard float) ----------
typedef struct { arm32_ctx_t *c; uint32_t gpr, stk, vfp; } v_args;
static uint32_t v_word(v_args *r) {
    if (r->gpr < 4) return r->c->r[r->gpr++];
    uint32_t v = *(const uint32_t *)arm32_ptr(r->c->r[13] + r->stk); r->stk += 4;
    return v;
}
static uint64_t v_wide(v_args *r) {
    if (r->gpr < 3) { r->gpr = (r->gpr + 1) & ~1u; uint64_t lo = r->c->r[r->gpr], hi = r->c->r[r->gpr + 1]; r->gpr += 2; return hi << 32 | lo; }
    r->gpr = 4; r->stk = (r->stk + 7) & ~7u;
    uint64_t v; memcpy(&v, arm32_ptr(r->c->r[13] + r->stk), 8); r->stk += 8;
    return v;
}
static float v_float(v_args *r) { float f; memcpy(&f, r->c->v + 4 * r->vfp++, 4); return f; }   // no Vulkan command has more than 16

// ---------- the copies of one call ----------
#define ARENA (128u << 10)
typedef struct v_more { struct v_more *next; } v_more;
typedef struct { uint8_t *mem; size_t used; v_more *more; } v_arena;
static __thread v_arena t_arena;   // a guest thread keeps its block; the threads that draw live as long as the game
static void *v_new(v_arena *A, size_t n) {
    n = (n + 15) & ~(size_t)15;
    if (!A->mem && !(A->mem = malloc(ARENA))) die("vk32: arena malloc");
    void *p;
    if (n <= ARENA - A->used) { p = A->mem + A->used; A->used += n; }
    else { v_more *m = malloc(n + 16); if (!m) die("vk32: arena malloc %#zx", n); m->next = A->more; A->more = m; p = (uint8_t *)m + 16; }
    return memset(p, 0, n);
}
static void v_done(v_arena *A) { A->used = 0; while (A->more) { v_more *m = A->more; A->more = m->next; free(m); } }
#define V_ARENA(A) v_arena *A = &t_arena
#define V_ARR(T, g, n) ({ const T##_32 *p_ = arm32_ptr(g); size_t n_ = p_ ? (n) : 0; T *d_ = n_ ? v_new(A, n_ * sizeof *d_) : NULL; for (size_t i_ = 0; i_ < n_; i_++) in_##T(A, &p_[i_], &d_[i_]); d_; })
// One structure, by its sType: a pointer the specification lets a game leave as garbage (pInheritanceInfo of a primary command buffer) is passed as NULL
#define V_ONE(T, g, st) ({ const T##_32 *p_ = arm32_ptr(g); T *d_ = NULL; if (p_ && p_->sType == (st)) { d_ = v_new(A, sizeof *d_); in_##T(A, p_, d_); } d_; })
static const void *const *v_objs(v_arena *A, uint32_t g, size_t n) {
    const uint32_t *s = arm32_ptr(g); if (!s || !n) return NULL;
    const void **d = v_new(A, n * sizeof *d);
    for (size_t i = 0; i < n; i++) d[i] = vk32_obj(s[i]);
    return d;
}
static const char *const *v_strs(v_arena *A, uint32_t g, size_t n) {
    const uint32_t *s = arm32_ptr(g); if (!s || !n) return NULL;
    const char **d = v_new(A, n * sizeof *d);
    for (size_t i = 0; i < n; i++) d[i] = arm32_ptr(s[i]);
    return d;
}
// A link of a pNext chain, with the game's structure before it for the way back
static void *v_link(v_arena *A, size_t n, const void *from) { uint8_t *p = v_new(A, n + 16); *(const void **)p = from; return p + 16; }

static int gp_tess(const void *ci), gp_raster(const void *ci);
#include "vk32_gen.h"

static void *v_chain(v_arena *A, uint32_t g) {
    typedef struct { VkStructureType sType; uint32_t pNext; } base32;
    for (const base32 *s; (s = arm32_ptr(g)); g = s->pNext) {
        void *d;
        if (v_chain_one(A, s->sType, s, &d)) return d;   // it carries the rest of the chain
        static atomic_int said; if (atomic_fetch_add(&said, 1) < 8) LOG("[vk guest] [RED] structure %d is unknown to the 32-bit layer: left out of its chain", (int)s->sType);
    }
    return NULL;
}
static void v_chain_out(const void *h) { if (h) v_chain_one_out(h, *(void **)((uint8_t *)h - 16)); }

// Which parts of a graphics pipeline the driver reads: the others may be garbage
static int gp_tess(const void *ci) {
    const VkGraphicsPipelineCreateInfo_32 *s = ci; const VkPipelineShaderStageCreateInfo_32 *st = arm32_ptr(s->pStages);
    for (uint32_t i = 0; st && i < s->stageCount; i++) if (st[i].stage & (VK_SHADER_STAGE_TESSELLATION_CONTROL_BIT | VK_SHADER_STAGE_TESSELLATION_EVALUATION_BIT)) return 1;
    return 0;
}
static int gp_raster(const void *ci) {
    const VkGraphicsPipelineCreateInfo_32 *s = ci; const VkPipelineRasterizationStateCreateInfo_32 *rs = arm32_ptr(s->pRasterizationState);
    if (!rs || !rs->rasterizerDiscardEnable) return 1;
    const VkPipelineDynamicStateCreateInfo_32 *dy = arm32_ptr(s->pDynamicState); const VkDynamicState *l = dy ? arm32_ptr(dy->pDynamicStates) : NULL;
    for (uint32_t i = 0; l && i < dy->dynamicStateCount; i++) if (l[i] == VK_DYNAMIC_STATE_RASTERIZER_DISCARD_ENABLE) return 1;
    return 0;
}

// ---------- device memory in the guest window ----------
// The heap ends at the application's pool at the latest (hle_svc.c SetHeapSize); what lies above it is free for mapped memory
#define WIN_START (ARM32_HEAP_START + (uint32_t)DM_GAME_APP_POOL)
#define WIN_END g_arm32_heap_end
#define WIN_ALIGN 0x10000u
#define MEM_MAX 8192
typedef struct { VkDeviceMemory mem; VkDeviceSize size; uint32_t at, len; } vmem_t;   // at: 0 not mapped
static vmem_t g_vm[MEM_MAX];
static int g_nvm;
static uint64_t g_win_used;
static pthread_mutex_t vm_mu = PTHREAD_MUTEX_INITIALIZER;

// What vk_android.c's vkCreateDevice chains before the game's structures (it is built against the NDK's older Vulkan header)
const void *vk32_device_features(const void *next);
const void *vk32_device_features(const void *next) {
    static VkPhysicalDeviceMapMemoryPlacedFeaturesEXT f;
    f = (VkPhysicalDeviceMapMemoryPlacedFeaturesEXT){VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_MAP_MEMORY_PLACED_FEATURES_EXT, (void *)next, VK_TRUE, VK_FALSE, VK_TRUE};
    return &f;
}

static vmem_t *vm_find(VkDeviceMemory m) { for (int i = 0; i < g_nvm; i++) if (g_vm[i].mem == m) return &g_vm[i]; return NULL; }   // vm_mu held
// The lowest gap of the window that holds len bytes; 0 when there is none
static uint32_t win_find(uint32_t len) {
    uint32_t at = (WIN_START + WIN_ALIGN - 1) & ~(WIN_ALIGN - 1);
    for (int i = 0; i < g_nvm; i++) if (g_vm[i].at && at < g_vm[i].at + g_vm[i].len && g_vm[i].at < (uint64_t)at + len) { at = g_vm[i].at + g_vm[i].len; i = -1; }
    return (uint64_t)at + len <= WIN_END ? at : 0;
}
static void c_vkAllocateMemory(arm32_ctx_t *c, void *fn) {
    v_args r = {c, 0, 0, 0}; V_ARENA(A);
    VkDevice d = vk32_obj(v_word(&r));
    const VkMemoryAllocateInfo *ai = V_ONE(VkMemoryAllocateInfo, v_word(&r), VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO);
    v_word(&r); VkDeviceMemory *out = arm32_ptr(v_word(&r));
    VkResult e = ((PFN_vkAllocateMemory)fn)(d, ai, NULL, out);
    if (e == VK_SUCCESS) {
        pthread_mutex_lock(&vm_mu);
        if (g_nvm < MEM_MAX) g_vm[g_nvm++] = (vmem_t){*out, ai->allocationSize, 0, 0};
        else V32RED("more than %d memory objects: the later ones cannot be mapped", MEM_MAX);
        pthread_mutex_unlock(&vm_mu);
    }
    v_done(A); c->r[0] = (uint32_t)e;
}
static void c_vkMapMemory(arm32_ctx_t *c, void *fn) {
    (void)fn; v_args r = {c, 0, 0, 0};
    VkDevice d = vk32_obj(v_word(&r)); VkDeviceMemory m = (VkDeviceMemory)v_wide(&r); VkDeviceSize off = v_wide(&r); v_wide(&r); v_word(&r);
    uint32_t *pp = arm32_ptr(v_word(&r)); VkResult e = VK_SUCCESS;
    pthread_mutex_lock(&vm_mu);
    vmem_t *v = vm_find(m);
    if (!v) { V32RED("vkMapMemory of memory the game did not allocate"); e = VK_ERROR_MEMORY_MAP_FAILED; }
    else if (!v->at) {
        static PFN_vkMapMemory2 map2; if (!map2) map2 = (PFN_vkMapMemory2)vk_guest_device_fn("vkMapMemory2");
        // a block more than asked for: the driver maps its whole buffer, which the kernel may have rounded up
        uint64_t len = ((v->size + WIN_ALIGN - 1) & ~(uint64_t)(WIN_ALIGN - 1)) + WIN_ALIGN;
        uint32_t at = len < WIN_END - WIN_START ? win_find((uint32_t)len) : 0;
        VkMemoryMapPlacedInfoEXT pi = {VK_STRUCTURE_TYPE_MEMORY_MAP_PLACED_INFO_EXT, NULL, arm32_ptr(at)};
        VkMemoryMapInfo mi = {VK_STRUCTURE_TYPE_MEMORY_MAP_INFO, &pi, VK_MEMORY_MAP_PLACED_BIT_EXT, m, 0, VK_WHOLE_SIZE};
        void *got = NULL;
        if (!map2) { V32RED("the driver cannot place mapped memory in the 32-bit game's window (VK_EXT_map_memory_placed): this game needs Turnip"); e = VK_ERROR_MEMORY_MAP_FAILED; }
        else if (!at) { V32RED("no room to map %#llx bytes: %#llx of the window's %#x are in use (the profile's app_pool sets where it starts)", (unsigned long long)len, (unsigned long long)g_win_used, WIN_END - WIN_START); e = VK_ERROR_MEMORY_MAP_FAILED; }
        else if ((e = map2(d, &mi, &got)) == VK_SUCCESS && got != pi.pPlacedAddress) { V32RED("the driver mapped memory at %p, not at %p", got, pi.pPlacedAddress); e = VK_ERROR_MEMORY_MAP_FAILED; }
        else if (e != VK_SUCCESS) V32RED("mapping %#llx bytes failed: %d", (unsigned long long)v->size, e);
        if (e == VK_SUCCESS) {
            v->at = at; v->len = (uint32_t)len; g_win_used += len;
            static uint64_t said; if (g_win_used >= said + (64u << 20)) { said = g_win_used; LOG("[vk guest] %llu of %u MB of the window hold mapped memory", (unsigned long long)(g_win_used >> 20), (WIN_END - WIN_START) >> 20); }
        }
    }
    if (pp) *pp = e == VK_SUCCESS ? v->at + (uint32_t)off : 0;
    pthread_mutex_unlock(&vm_mu);
    c->r[0] = (uint32_t)e;
}
static void c_vkUnmapMemory(arm32_ctx_t *c, void *fn) { (void)c; (void)fn; }
static void c_vkFreeMemory(arm32_ctx_t *c, void *fn) {
    v_args r = {c, 0, 0, 0}; VkDevice d = vk32_obj(v_word(&r)); VkDeviceMemory m = (VkDeviceMemory)v_wide(&r);
    if (!m) return;
    pthread_mutex_lock(&vm_mu);
    vmem_t *v = vm_find(m);
    if (v && v->at) {
        static PFN_vkUnmapMemory2 unmap2; if (!unmap2) unmap2 = (PFN_vkUnmapMemory2)vk_guest_device_fn("vkUnmapMemory2");
        VkMemoryUnmapInfo ui = {VK_STRUCTURE_TYPE_MEMORY_UNMAP_INFO, NULL, VK_MEMORY_UNMAP_RESERVE_BIT_EXT, m};
        VkResult e = unmap2 ? unmap2(d, &ui) : VK_ERROR_MEMORY_MAP_FAILED;
        if (e != VK_SUCCESS) V32RED("unmapping memory failed: %d (its addresses in the window are no longer reserved)", e);
        g_win_used -= v->len;
    }
    if (v) *v = g_vm[--g_nvm];
    ((PFN_vkFreeMemory)fn)(d, m, NULL);   // under the lock: a new object may get this handle at once
    pthread_mutex_unlock(&vm_mu);
}

// ---------- names ----------
// A function by name: the trampoline a 32-bit import of it gets; NULL when the driver has none or no conversion is here
static void proc(arm32_ctx_t *c, void *fn) {
    const char *name = arm32_ptr(c->r[1]);
    void *(*gpa)(void *, const char *) = fn;
    int have = name && gpa(vk32_obj(c->r[0]), name) != NULL;
    if (have && !dm_vk32_bridge(name)) { LOG("[vk guest] [RED] %s has no 32-bit side: the game gets no pointer", name); have = 0; }
    c->r[0] = have ? arm32_hle_register(name) : 0;
}
static const vk32_ent vk32_hand[] = {
    {"vkGetInstanceProcAddr", proc}, {"vkGetDeviceProcAddr", proc}, {"vkAllocateMemory", c_vkAllocateMemory}, {"vkFreeMemory", c_vkFreeMemory},
    {"vkMapMemory", c_vkMapMemory}, {"vkUnmapMemory", c_vkUnmapMemory}};
static void *in_table(const vk32_ent *t, size_t n, const char *name, size_t len) {
    for (size_t i = 0; i < n; i++) if (!strncmp(t[i].name, name, len) && !t[i].name[len]) return (void *)t[i].fn;
    return NULL;
}
// hle_arm32.c asks here for a vk* import: the function that converts its call. A KHR or EXT name that became core has the core name's
void *dm_vk32_bridge(const char *name) {
    size_t n = strlen(name);
    for (int k = 0; k < 2; k++, n -= 3) {
        void *f = in_table(vk32_hand, sizeof vk32_hand / sizeof *vk32_hand, name, n);
        if (!f) f = in_table(vk32_gen, sizeof vk32_gen / sizeof *vk32_gen, name, n);
        if (f || n < 6 || (strcmp(name + n - 3, "KHR") && strcmp(name + n - 3, "EXT"))) return f;
    }
    return NULL;
}
