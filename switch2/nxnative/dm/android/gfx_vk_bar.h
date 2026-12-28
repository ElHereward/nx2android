// Which barrier a full barrier of the replay has to be (gfx_vk_bar.c), as a function of what the command buffer holds since the last full one. No Vulkan in here:
// tests/test_vk_bar.py plays every sequence of commands through it against the rule "two commands with a barrier between them are ordered by a recorded one".
#pragma once
enum { BAR_DIRTY, BAR_CLEAN, BAR_COMP };            // since the last full barrier: anything, nothing, only direct dispatches
enum { BAR_CMD_OTHER, BAR_CMD_DISPATCH };           // an indirect dispatch reads its counts outside the compute stage: OTHER
enum { BAR_NONE, BAR_FULL, BAR_COMPUTE };           // what to record now
typedef struct { unsigned char st, pending, owed; } bar_state;   // pending: a barrier asked for after dispatches, not recorded yet; owed: only a compute one was, other work still needs the full one

static inline int bar_ask(bar_state *b) {           // the replay wants a full barrier here
    if (b->st == BAR_CLEAN) return BAR_NONE;
    if (b->st == BAR_COMP) { b->pending = 1; return BAR_NONE; }
    b->st = BAR_CLEAN; b->pending = b->owed = 0; return BAR_FULL;
}
static inline int bar_before(bar_state *b, int cmd) {   // the command is recorded right after the answer
    if (cmd == BAR_CMD_DISPATCH) {
        int r = b->pending ? BAR_COMPUTE : BAR_NONE;
        if (b->pending) { b->pending = 0; b->owed = 1; }
        if (b->st == BAR_CLEAN) b->st = BAR_COMP;
        return r;
    }
    int r = b->pending || b->owed ? BAR_FULL : BAR_NONE;
    b->st = BAR_DIRTY; b->pending = b->owed = 0; return r;
}
