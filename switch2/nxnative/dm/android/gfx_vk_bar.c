// Barriers around compute work. NVN orders a dispatch against other work only through the game's own barriers, and the replay records one before and one after every dispatch
// besides, each of them full: the GPU drains and flushes its caches three times for one small dispatch. A game with many small ones pays for that in time and power. BananaNative found it on
// Pokemon Pokopia, whose particle effects grow from 11 to over 1,000 dispatches a frame in a long session (60 to 30 fps in 55 minutes on an Adreno 750); the idea is theirs, the code is not.
// Here a full barrier with nothing recorded since the last one is left out, and one between two dispatches becomes a compute-to-compute barrier. Everything else stays full.
// Between two dispatches only the game's own barriers count (vk_img_barrier_own): Fire Emblem Fortune's Weave filters a reflection cube every frame, six faces a level side by side
// and a barrier after each level; with one after every face its 54 dispatches of 1x1 to 8x8 groups took 7 of the frame's 23 ms. DM_VK_BAR_OWN=1: one between every two, as before
// And of the game's own only those that order something: its engine may put one after each of many small dispatches that share no memory (its particle effects: 256 dispatches of one
// group a frame on a battle map, a barrier after each, 14 % of the GPU's time). The dispatch says what it touches (vk_bar_use, from its shader's bindings); a barrier waits until a
// dispatch touches what an earlier one wrote, or writes what one read. DM_VK_BAR_SPANS=0 (live): each one is recorded.
// Every command that does work goes through a wrapper, so that no caller has to know; draws need none (their pass's begin and end count). DM_VK_BAR_NARROW=0: every barrier full, as before.
#include "gfx_vk.h"
#include "gfx_vk_bar.h"
#include <stdlib.h>

#define BAR_WORK(X) X(vkCmdPipelineBarrier) X(vkCmdCopyBuffer) X(vkCmdCopyBufferToImage) X(vkCmdCopyImageToBuffer) X(vkCmdCopyImage) X(vkCmdBlitImage) X(vkCmdFillBuffer) X(vkCmdUpdateBuffer) \
    X(vkCmdClearColorImage) X(vkCmdClearDepthStencilImage) X(vkCmdResolveImage) X(vkCmdBeginRenderPass) X(vkCmdEndRenderPass) X(vkCmdBeginRendering) X(vkCmdEndRendering) \
    X(vkCmdDispatch) X(vkCmdDispatchIndirect) X(vkBeginCommandBuffer) X(vkEndCommandBuffer)
#define BAR_REAL(f) static PFN_##f r_##f;
BAR_WORK(BAR_REAL)

enum { NBUF = 4096 };   // command buffers are made once and kept; one the table has no room for gets every barrier full
static _Atomic(VkCommandBuffer) g_key[NBUF]; static bar_state g_st[NBUF];   // a state belongs to the thread that records its buffer, as the buffer does
static int g_on, g_live = 1, g_own, g_spans = 1;
static _Thread_local struct { VkCommandBuffer cb; bar_epoch ep; } t_ep;   // the dispatches since the last barrier recorded in cb: one buffer a thread, any other is unknown
static _Thread_local bar_use t_use; static _Thread_local int t_use_set;     // what the next dispatch touches; none told: unknown
uint64_t g_vk_nbar, g_vk_nbar_comp, g_vk_nbar_skip;   // full barriers recorded, compute ones in their place, left out: the per-frame pass-work line (gfx_vk_present.c)

static bar_state *state_of(VkCommandBuffer cb) {
    for (size_t h = ((uintptr_t)cb >> 4) * 0x9e3779b1u % NBUF, i = 0; i < 64; i++, h = (h + 1) % NBUF) {
        VkCommandBuffer k = atomic_load_explicit(&g_key[h], memory_order_acquire);
        if (!k && atomic_compare_exchange_strong(&g_key[h], &k, cb)) return &g_st[h];
        if (k == cb) return &g_st[h];
    }
    return NULL;
}
static void record(VkCommandBuffer cb, int what) {
    if (what == BAR_NONE) return;
    t_ep.cb = cb; bar_epoch_reset(&t_ep.ep);
    int comp = what == BAR_COMPUTE; if (comp) g_vk_nbar_comp++; else g_vk_nbar++;
    VkMemoryBarrier b = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, NULL, comp ? VK_ACCESS_SHADER_WRITE_BIT : VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT,
                         comp ? VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT | VK_ACCESS_UNIFORM_READ_BIT : VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT};
    VkPipelineStageFlags s = comp ? VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT : VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    (g_on ? r_vkCmdPipelineBarrier : vkCmdPipelineBarrier)(cb, s, s, 0, 1, &b, 0, NULL, 0, NULL);
}
void vk_img_barrier_all(VkCommandBuffer cb) {
    bar_state *s = g_on ? state_of(cb) : NULL;
    if (!s) { record(cb, BAR_FULL); return; }
    if (!g_live) { s->st = BAR_CLEAN; s->pending = s->owed = 0; record(cb, BAR_FULL); return; }
    int st = s->st, was = s->pending, r = bar_ask(s); if (r == BAR_NONE && (st == BAR_CLEAN || was)) g_vk_nbar_skip++;
    record(cb, r);
}
void vk_img_barrier_own(VkCommandBuffer cb) {   // before and after a dispatch of the game's
    bar_state *s = g_on && g_live && !g_own ? state_of(cb) : NULL;
    if (!s) { vk_img_barrier_all(cb); return; }
    int st = s->st, r = bar_ask_own(s); if (r == BAR_NONE && st == BAR_CLEAN) g_vk_nbar_skip++;
    record(cb, r);
}
void vk_bar_use(const bar_use *u) { t_use = *u; t_use_set = 1; }   // for the next vkCmdDispatch of this thread
void vk_bar_spans(int on) { g_spans = on; }   // live
void vk_bar_own(int on) { g_own = on; }   // live
void vk_bar_narrow(int on) { g_live = on; }   // live: what is pending or owed is still recorded before the next work
static void before(VkCommandBuffer cb, int cmd) { bar_state *s = state_of(cb); if (s) record(cb, bar_before(s, cmd, 0)); }

#define W(f, sig, call) static VKAPI_ATTR void VKAPI_CALL w_##f sig { before(cb, BAR_CMD_OTHER); r_##f call; }
W(vkCmdPipelineBarrier, (VkCommandBuffer cb, VkPipelineStageFlags a, VkPipelineStageFlags b, VkDependencyFlags d, uint32_t nm, const VkMemoryBarrier *m, uint32_t nb, const VkBufferMemoryBarrier *bb,
  uint32_t ni, const VkImageMemoryBarrier *im), (cb, a, b, d, nm, m, nb, bb, ni, im))
W(vkCmdCopyBuffer, (VkCommandBuffer cb, VkBuffer s, VkBuffer d, uint32_t n, const VkBufferCopy *r), (cb, s, d, n, r))
W(vkCmdCopyBufferToImage, (VkCommandBuffer cb, VkBuffer s, VkImage d, VkImageLayout l, uint32_t n, const VkBufferImageCopy *r), (cb, s, d, l, n, r))
W(vkCmdCopyImageToBuffer, (VkCommandBuffer cb, VkImage s, VkImageLayout l, VkBuffer d, uint32_t n, const VkBufferImageCopy *r), (cb, s, l, d, n, r))
W(vkCmdCopyImage, (VkCommandBuffer cb, VkImage s, VkImageLayout sl, VkImage d, VkImageLayout dl, uint32_t n, const VkImageCopy *r), (cb, s, sl, d, dl, n, r))
W(vkCmdBlitImage, (VkCommandBuffer cb, VkImage s, VkImageLayout sl, VkImage d, VkImageLayout dl, uint32_t n, const VkImageBlit *r, VkFilter f), (cb, s, sl, d, dl, n, r, f))
W(vkCmdFillBuffer, (VkCommandBuffer cb, VkBuffer b, VkDeviceSize o, VkDeviceSize n, uint32_t v), (cb, b, o, n, v))
W(vkCmdUpdateBuffer, (VkCommandBuffer cb, VkBuffer b, VkDeviceSize o, VkDeviceSize n, const void *p), (cb, b, o, n, p))
W(vkCmdClearColorImage, (VkCommandBuffer cb, VkImage i, VkImageLayout l, const VkClearColorValue *c, uint32_t n, const VkImageSubresourceRange *r), (cb, i, l, c, n, r))
W(vkCmdClearDepthStencilImage, (VkCommandBuffer cb, VkImage i, VkImageLayout l, const VkClearDepthStencilValue *c, uint32_t n, const VkImageSubresourceRange *r), (cb, i, l, c, n, r))
W(vkCmdResolveImage, (VkCommandBuffer cb, VkImage s, VkImageLayout sl, VkImage d, VkImageLayout dl, uint32_t n, const VkImageResolve *r), (cb, s, sl, d, dl, n, r))
W(vkCmdBeginRenderPass, (VkCommandBuffer cb, const VkRenderPassBeginInfo *bi, VkSubpassContents c), (cb, bi, c))
W(vkCmdEndRenderPass, (VkCommandBuffer cb), (cb))
W(vkCmdBeginRendering, (VkCommandBuffer cb, const VkRenderingInfo *ri), (cb, ri))
W(vkCmdEndRendering, (VkCommandBuffer cb), (cb))
W(vkCmdDispatchIndirect, (VkCommandBuffer cb, VkBuffer b, VkDeviceSize o), (cb, b, o))
static VKAPI_ATTR void VKAPI_CALL w_vkCmdDispatch(VkCommandBuffer cb, uint32_t x, uint32_t y, uint32_t z) {
    static const bar_use none; const bar_use *u = t_use_set ? &t_use : &none; t_use_set = 0;
    bar_state *s = state_of(cb); if (t_ep.cb != cb) t_ep.ep.known = 0;
    if (s) { int p = s->pending, r = bar_before(s, BAR_CMD_DISPATCH, g_spans && p && bar_indep(&t_ep.ep, u)); if (p && r == BAR_NONE) g_vk_nbar_skip++; record(cb, r); }
    if (t_ep.cb == cb) bar_epoch_add(&t_ep.ep, u);
    r_vkCmdDispatch(cb, x, y, z); }
static VKAPI_ATTR VkResult VKAPI_CALL w_vkBeginCommandBuffer(VkCommandBuffer cb, const VkCommandBufferBeginInfo *bi) {   // what earlier submissions did is unknown: the first barrier is full
    bar_state *s = state_of(cb); if (s) *s = (bar_state){BAR_DIRTY, 0, 0}; if (t_ep.cb == cb) t_ep.ep.known = 0; return r_vkBeginCommandBuffer(cb, bi); }
static VKAPI_ATTR VkResult VKAPI_CALL w_vkEndCommandBuffer(VkCommandBuffer cb) { before(cb, BAR_CMD_OTHER); return r_vkEndCommandBuffer(cb); }   // the next buffer's work

void vk_bar_init(void) {   // vk_init, after vk_dq_init: the outermost wrappers, on the thread that decides
    const char *e = getenv("DM_VK_BAR_NARROW"); g_live = !(e && *e && !atoi(e));
#define BAR_SWAP(f) r_##f = f; if (r_##f) f = w_##f;
    BAR_WORK(BAR_SWAP)
    g_on = 1; if (!g_live) VKLOG("DM_VK_BAR_NARROW=0: every barrier around compute work is a full one");
}
