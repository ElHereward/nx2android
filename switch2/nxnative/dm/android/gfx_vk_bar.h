// Which barrier a full barrier of the replay has to be (gfx_vk_bar.c), as a function of what the command buffer holds since the last full one. No Vulkan in here:
// tests/test_vk_bar.py plays every sequence of commands through it against the rule "two commands with a barrier between them are ordered by a recorded one".
#pragma once
#include <stdint.h>
enum { BAR_DIRTY, BAR_CLEAN, BAR_COMP };            // since the last full barrier: anything, nothing, only direct dispatches
enum { BAR_CMD_OTHER, BAR_CMD_DISPATCH };           // an indirect dispatch reads its counts outside the compute stage: OTHER
enum { BAR_NONE, BAR_FULL, BAR_COMPUTE };           // what to record now
typedef struct { unsigned char st, pending, owed; } bar_state;   // pending: a barrier asked for after dispatches, not recorded yet; owed: only a compute one was, other work still needs the full one

static inline int bar_ask(bar_state *b) {           // the replay wants a full barrier here
    if (b->st == BAR_CLEAN) return BAR_NONE;
    if (b->st == BAR_COMP) { b->pending = 1; return BAR_NONE; }
    b->st = BAR_CLEAN; b->pending = b->owed = 0; return BAR_FULL;
}
// The replay's own barrier around one of the game's dispatches, which orders it against everything but another dispatch: NVN runs two dispatches side by side unless the game puts a
// barrier between them, so between those only the game's (bar_ask) counts
static inline int bar_ask_own(bar_state *b) {
    if (b->st == BAR_COMP) { b->owed = 1; return BAR_NONE; }
    return bar_ask(b);
}
// indep: this dispatch touches no memory that a dispatch since the last recorded barrier wrote, nor writes any that one read (bar_indep). The barrier asked for then stays pending:
// the next dispatch is held against all of them again, and other work still gets its full one
static inline int bar_before(bar_state *b, int cmd, int indep) {   // the command is recorded right after the answer
    if (cmd == BAR_CMD_DISPATCH) {
        if (b->pending && indep) return BAR_NONE;
        int r = b->pending ? BAR_COMPUTE : BAR_NONE;
        if (b->pending) { b->pending = 0; b->owed = 1; }
        if (b->st == BAR_CLEAN) b->st = BAR_COMP;
        return r;
    }
    int r = b->pending || b->owed ? BAR_FULL : BAR_NONE;
    b->st = BAR_DIRTY; b->pending = b->owed = 0; return r;
}

// What the direct dispatches since the last recorded barrier touched, as guest address ranges: the storage buffers a shader writes (w) and all it reads (r). A dispatch whose memory is
// not known in full (a storage image, a raw pointer, a range without a size) makes the list unknown, and every barrier asked for is recorded
enum { BAR_USE_N = 24, BAR_EPOCH_N = 128 };
typedef struct { uint64_t a, e; } bar_span;
typedef struct { int known, nr, nw; bar_span r[BAR_USE_N], w[BAR_USE_N]; } bar_use;
typedef struct { int known, nr, nw; bar_span r[BAR_EPOCH_N], w[BAR_EPOCH_N]; } bar_epoch;

static inline void bar_use_add(bar_use *u, int write, uint64_t a, uint64_t n) {
    if (!a || !n || (write ? u->nw : u->nr) == BAR_USE_N) { u->known = 0; return; }
    bar_span s = {a, a + n}; if (write) u->w[u->nw++] = s; else u->r[u->nr++] = s;
}
static inline int bar_hit(const bar_span *x, int nx, const bar_span *y, int ny) {
    for (int i = 0; i < nx; i++) for (int j = 0; j < ny; j++) if (x[i].a < y[j].e && y[j].a < x[i].e) return 1;
    return 0;
}
static inline int bar_indep(const bar_epoch *ep, const bar_use *u) {   // (a full list counts as unknown: a barrier then starts it anew, which bounds the search)
    return ep->known && u->known && ep->nr + u->nr <= BAR_EPOCH_N && ep->nw + u->nw <= BAR_EPOCH_N
        && !bar_hit(u->w, u->nw, ep->w, ep->nw) && !bar_hit(u->w, u->nw, ep->r, ep->nr) && !bar_hit(u->r, u->nr, ep->w, ep->nw);
}
static inline void bar_epoch_reset(bar_epoch *ep) { ep->known = 1; ep->nr = ep->nw = 0; }   // a barrier was recorded
static inline void bar_epoch_add(bar_epoch *ep, const bar_use *u) {
    if (!ep->known || !u->known || ep->nw + u->nw > BAR_EPOCH_N) { ep->known = 0; return; }
    for (int i = 0; i < u->nw; i++) ep->w[ep->nw++] = u->w[i];
    for (int i = 0; i < u->nr; i++) {
        int have = 0; for (int j = 0; j < ep->nr && !have; j++) have = ep->r[j].a <= u->r[i].a && ep->r[j].e >= u->r[i].e;   // the constants dispatches share
        if (have) continue;
        if (ep->nr == BAR_EPOCH_N) { ep->known = 0; return; }
        ep->r[ep->nr++] = u->r[i];
    }
}
