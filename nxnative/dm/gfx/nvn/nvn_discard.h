// Discarded render targets (DM_VK_DISCARD=1). A game says with nvnCommandBufferDiscardColor / DiscardDepthStencil that it needs a bound target's contents no more: a tile-based GPU
// then need not write them from its tile memory to the main memory. A pass's store operation is fixed when it begins, long before the discard is reached, so the recording marks the
// SET_RT record the discard belongs to (nvn_disc_*, hle_nvn.c), and the replay leaves the store out when it begins that pass (disc_hist_*, gfx_vk_exec_passes.inc).
// Marked is only a stretch the host will draw as one pass: SET_RT, draws and clears, the discard, and no draw or clear before the next SET_RT of the same recording. What cannot be
// seen here (the host itself may end a pass and go on with a load, which would read what was not stored) the replay learns: a set of targets is trusted after DISC_TRUST passes in
// one piece, and never again after one that was not.
#pragma once
#include <stdint.h>
#include <string.h>
enum { DISC_DEPTH = 0x100, DISC_TRUST = 30, DISC_SLOTS = 256 };   // the mask: colour target i is bit i, the depth-stencil bit 8
// ---- the recording ----
static inline void nvn_disc_reset(nvn_disc *d) { uint8_t on = d->on; memset(d, 0, sizeof *d); d->on = on; }   // BeginRecording, EndRecording: what follows the recording is not known, so an open mask is dropped
static inline void nvn_disc_set_rt(nvn_disc *d, p_set_rt *next) {
    p_set_rt *r = d->rt; if (r && d->mask && !d->broken) { r->discard_c = (uint8_t)d->mask; r->discard_d = (d->mask & DISC_DEPTH) != 0; }
    nvn_disc_reset(d); d->rt = next;
}
static inline void nvn_disc_target(nvn_disc *d, uint32_t bit) { if (d->rt) d->mask |= bit; }
static inline void nvn_disc_op(nvn_disc *d, uint32_t op) {   // every other record
    if (!d->rt || d->broken) return;
    switch (op) {
    case OP_DRAW: case OP_DRAW_IDX: case OP_CLEAR_COLOR: case OP_CLEAR_DS: d->drawn = 1; if (d->mask) d->broken = 1; break;   // (drawn on after the discard: the new contents may be wanted)
    case OP_CALL: case OP_DRAW_TF: case OP_TF_STATE: case OP_RENDER_COND: d->broken = 1; break;   // (what another recording draws is not known; a capture or a condition may split the pass)
    case OP_BARRIER: case OP_DISPATCH: case OP_COPY_B2B: case OP_COPY_B2T: case OP_COPY_T2B: case OP_COPY_T2T: case OP_CLEAR_TEX: case OP_CLEAR_BUF: case OP_REPORT_COUNTER: case OP_RESET_COUNTER:
        if (d->drawn && !d->mask) d->broken = 1; break;   // these end the pass: harmless before its first draw and after the discard
    default: break;
    }
}
// ---- the replay ----
typedef struct { struct { uint64_t key; uint32_t good; uint8_t bad; } e[DISC_SLOTS]; } disc_hist;
static inline uint64_t disc_key(const p_set_rt *r) {   // the targets, by their texture objects' serials, and the mask
    uint64_t k = 0xcbf29ce484222325ull ^ (uint64_t)r->discard_c ^ (uint64_t)r->discard_d << 8;
    for (int i = 0; i < 9; i++) { const tex_t *t = i < 8 ? i < r->n ? r->color[i] : 0 : r->depth; k = (k ^ (t ? t->serial + 1 : 0)) * 0x100000001b3ull; k ^= k >> 29; }
    return k ? k : 1;
}
static inline int disc_hist_trusted(const disc_hist *h, uint64_t k) { unsigned s = (unsigned)(k % DISC_SLOTS); return h->e[s].key == k && !h->e[s].bad && h->e[s].good >= DISC_TRUST; }
static inline int disc_hist_note(disc_hist *h, uint64_t k, int whole) {   // after the stretch: drawn as one pass or not; 1: trusted from now on
    unsigned s = (unsigned)(k % DISC_SLOTS);
    if (h->e[s].key != k) { if (h->e[s].bad) return 0; h->e[s].key = k; h->e[s].good = 0; h->e[s].bad = 0; }   // (a refusal keeps its slot: forgetting it would show the fault again)
    if (!whole) { h->e[s].bad = 1; return 0; }
    if (h->e[s].bad || h->e[s].good >= DISC_TRUST) return 0;
    return ++h->e[s].good == DISC_TRUST;
}
