// Soft textures (DM_VK_TEX_SOFT=<levels>, 0 = off): a large block-compressed texture the game loaded is made without its finest levels. Each one left out saves three quarters of the
// texture's memory and of the bytes copied when it comes in; what stands close to the camera looks softer. A 3D resolution below the game's own reads the finest level less anyway.
// The candidate rule and the view arithmetic are Swap2-Native's (dm/gfx/vk_android/vka_softtex.h; MIT License, copyright the Swap2-Native contributors and moceure, Banana Native).
// Free of Vulkan, so that tests/test_vk_softtex.py checks it.
#ifndef GFX_VK_SOFTTEX_H
#define GFX_VK_SOFTTEX_H
#include <stdint.h>
enum { SOFT_MIN_LEVELS = 3, SOFT_MIN_LONG = 512, SOFT_MIN_SHORT = 256, SOFT_MAX = 3 };
typedef struct { int packaged, compressed, is_2d, gpu, sparse; uint32_t samples, levels, w, h; } soft_tex;   // gpu: something the GPU writes by its flags, or linear
// The finest levels to leave out: `want`, at most SOFT_MAX, always two left; 0 for a texture that stays whole
static inline uint32_t soft_levels(const soft_tex *t, int want) {
    uint32_t lo = t->w < t->h ? t->w : t->h, hi = t->w < t->h ? t->h : t->w;
    if (want <= 0 || !t->packaged || !t->compressed || !t->is_2d || t->gpu || t->sparse || t->samples > 1 || t->levels < SOFT_MIN_LEVELS || hi < SOFT_MIN_LONG || lo < SOFT_MIN_SHORT) return 0;
    uint32_t n = want > SOFT_MAX ? SOFT_MAX : (uint32_t)want;
    return n > t->levels - 2 ? t->levels - 2 : n;
}
// Levels [*lv0, *lv0 + *nlv) of the texture as levels of an image that begins at its level `left`: one that is left out is read from the finest there is
static inline void soft_view(uint32_t left, uint32_t *lv0, uint32_t *nlv) {
    if (*lv0 >= left) { *lv0 -= left; return; }
    uint32_t cut = left - *lv0; *nlv = *nlv > cut ? *nlv - cut : 1; *lv0 = 0;
}
#endif
