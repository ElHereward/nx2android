// Which dispatches of a kernel in DM_VK_HALF_CS (gfx_vk_exec.c) may be left out of a present: only work the game asks for in every present, over the same images. The same kernels also
// fill images once: Fire Emblem Fortune's Weave filters its sky's small reflection cube in every present and, with the same five kernels, the light cubes of a dungeon's section when the
// player comes to it. Left out in three of four presents, those cubes kept what their memory held, and characters glowed red, pink or white there.
// `id` stands for the kernel and every image it is bound to. A dispatch is left out after HALF_STREAK presents in a row that asked for it (gaps of up to HALF_GAP presents, as of a
// game that waits), so a cube drawn over a few presents is filled in each of them, its last included.
#ifndef GFX_VK_HALF_H
#define GFX_VK_HALF_H
#include <stdint.h>
enum { HALF_SLOTS = 1024, HALF_PROBE = 16, HALF_GAP = 4, HALF_STREAK = 120 };
typedef struct { uint64_t id, first, seen; } half_slot;   // presents, counted from 1
static inline uint64_t half_mix(uint64_t h, uint64_t v) { h ^= v + 0x9e3779b97f4a7c15ull + (h << 6) + (h >> 2); h *= 0xff51afd7ed558ccdull; return h ^ h >> 33; }
static inline int half_skip(half_slot *t, uint64_t id, uint64_t present, unsigned every) {   // 1 = leave it out of this present
    if (!id) id = 1; present++;
    half_slot *e = 0, *old = 0;
    for (unsigned i = 0; i < HALF_PROBE; i++) {
        half_slot *s = &t[(id + i) % HALF_SLOTS];
        if (s->id == id) { e = s; break; }
        if (!old || s->seen < old->seen) old = s;
    }
    if (!e) { *old = (half_slot){id, present, present}; return 0; }
    if (present - e->seen > HALF_GAP) e->first = present;
    e->seen = present;
    return every > 1 && present - e->first >= HALF_STREAK && (present - 1) % every != 0;
}
#endif
