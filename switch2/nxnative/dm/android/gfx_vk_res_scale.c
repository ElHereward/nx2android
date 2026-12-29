// Android port, Vulkan backend: the shader side of the 3D resolution (DM_VK_RES_SCALE, gfx_vk_exec_res_scale.inc). Plain C over the SPIR-V words, without Vulkan,
// so tests/test_vk_res_scale.py builds and checks it on the PC.
//
// A pass drawn at a part of the game's size gives its fragment shaders a gl_FragCoord in the small image's pixels, while the shader reckons in the game's:
// spv_frag_coord_scale makes a variant whose x and y are multiplied back. Textures need no variant: a binding whose shader reads single texels or asks for the
// size (spv_texel_bindings) takes a variant that reckons in the game's texels (spv_texel_scale), or the full-size image where none can be made.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

uint32_t *spv_frag_coord_scale(const uint32_t *w, uint32_t nw, float k, uint32_t *onw);
int spv_uses_frag_coord(const uint32_t *w, uint32_t nw);
uint64_t spv_texel_bindings(const uint32_t *w, uint32_t nw, const uint16_t *binding, int nb);

int vk_rs_scene_size(uint32_t w, uint32_t h);
int vk_rs_shadow_size(uint32_t w, uint32_t h);
uint32_t *spv_texel_scale(const uint32_t *w, uint32_t nw, const uint16_t *binding, int nb, uint64_t mask, float k, uint32_t *onw);
float vk_rs_factor(int pct);

// A target the size of a scene: wide as a screen is (4:3 to 21:9), at least 400 lines. Not square ones and not powers of two both ways (shadow maps, atlases), and not
// the small targets of bloom and ambient occlusion, whose cost is low already
int vk_rs_scene_size(uint32_t w, uint32_t h) { return h >= 400 && w * 10ull >= h * 13ull && w * 10ull <= h * 24ull && !(!(w & (w - 1)) && !(h & (h - 1))); }
int vk_rs_shadow_size(uint32_t w, uint32_t h) { return w == h && w >= 2048; }   // a shadow map large enough that two thirds of it still serve a scene of two thirds
static uint32_t frag_coord_var(const uint32_t *w, uint32_t nw) {   // the variable decorated BuiltIn FragCoord, 0: none
    if (nw < 5 || w[0] != 0x07230203) return 0;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; if (!n || i + n > nw || op == 54) return 0;
        if (op == 71 && n >= 4 && w[i + 2] == 11 && w[i + 3] == 15) return w[i + 1];
        i += n; }
    return 0;
}
int spv_uses_frag_coord(const uint32_t *w, uint32_t nw) {   // 1: a function names it (a declaration alone does not count)
    uint32_t v = frag_coord_var(w, nw); int fn = 0; if (!v) return 0;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; if (!n || i + n > nw) return 0;
        if (op == 54) fn = 1;
        if (fn && (op == 61 || op == 65 || op == 66 || op == 83) && n >= 4 && w[i + 3] == v) return 1;
        i += n; }
    return 0;
}
// The module with every load of gl_FragCoord (whole, or one component through an access chain) multiplied by (k, k, 1, 1); malloc'd, *onw words. NULL when it has
// none, or reads it in a way not covered (its pointer copied or passed on)
uint32_t *spv_frag_coord_scale(const uint32_t *w, uint32_t nw, float k, uint32_t *onw) {
    *onw = 0;
    uint32_t v = frag_coord_var(w, nw), bound = v ? w[3] : 0, fn = 0, f32 = 0, v4 = 0, sites = 0;
    if (!v || bound > 1u << 22) return NULL;
    uint32_t *idx = calloc(bound, sizeof *idx), *o = NULL;   // per id: the index of an access chain into it
    if (!idx) return NULL;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; const uint32_t *x = &w[i]; if (!n || i + n > nw) goto out;
        if (op == 54 && !fn) fn = i;
        if (!fn) { if (op == 22 && n == 3 && x[2] == 32) f32 = x[1]; else if (op == 23 && n == 4 && f32 && x[2] == f32 && x[3] == 4) v4 = x[1]; }
        else if ((op == 65 || op == 66) && n >= 4 && x[3] == v) { if (n != 5 || x[2] >= bound) goto out; idx[x[2]] = x[4]; }
        else if (op == 61 && n >= 4 && (x[3] == v || (x[3] < bound && idx[x[3]]))) sites++;
        else if (op != 61 && op != 59) {   // any other use of the pointer: a call, a copy, a select
            if (op == 57 || op == 83 || op == 169 || op == 245 || op == 63) for (uint32_t j = 3; j < n; j++) if (x[j] == v || (x[j] < bound && idx[x[j]])) goto out; }
        i += n; }
    if (!fn || !sites || !f32 || !v4 || !(o = malloc(((size_t)nw + 16 + 10 * (size_t)sites) * 4))) goto out;
    uint32_t nb = bound, kk = nb++, one = nb++, kv = nb++, no = 5, kb; memcpy(&kb, &k, 4);
    memcpy(o, w, 20);
    for (uint32_t i = 5; i < nw; i += w[i] >> 16) { const uint32_t *x = &w[i]; uint32_t n = x[0] >> 16, op = x[0] & 0xffff;
        if (i == fn) { const uint32_t d[15] = {4u << 16 | 43, f32, kk, kb, 4u << 16 | 43, f32, one, 0x3f800000u, 7u << 16 | 44, v4, kv, kk, kk, one, one}; memcpy(o + no, d, sizeof d); no += 15; }
        memcpy(o + no, x, (size_t)n * 4);
        if (i > fn && op == 61 && n >= 4 && (x[3] == v || (x[3] < bound && idx[x[3]]))) {
            uint32_t raw = nb++, f = kv; o[no + 2] = raw; no += n;
            if (x[3] != v) { f = nb++; const uint32_t e[5] = {5u << 16 | 77, f32, f, kv, idx[x[3]]}; memcpy(o + no, e, sizeof e); no += 5; }   // OpVectorExtractDynamic: the index may be a run-time one
            const uint32_t m[5] = {5u << 16 | 133, x[1], x[2], raw, f}; memcpy(o + no, m, sizeof m); no += 5; }   // OpFMul
        else no += n; }
    o[3] = nb; *onw = no;
out:
    free(idx);
    return o;
}
// The bindings (bit = place in binding[], the first 64) whose texture the shader reads by texel or asks for its size: OpImageFetch, OpImageQuerySize(Lod), the sparse
// fetch. All of them when such an instruction's image cannot be followed back to its variable
uint64_t spv_texel_bindings(const uint32_t *w, uint32_t nw, const uint16_t *binding, int nb) {
    if (nw < 5 || w[0] != 0x07230203 || w[3] > 1u << 22) return ~0ull;
    uint32_t bound = w[3], *from = calloc(bound, sizeof *from); uint64_t *bits = calloc(bound, sizeof *bits), r = 0;   // from: the id a value was loaded or taken from
    if (!from || !bits) { free(from); free(bits); return ~0ull; }
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; const uint32_t *x = &w[i]; if (!n || i + n > nw) { r = ~0ull; break; }
        if (op == 71 && n >= 4 && x[2] == 33 && x[1] < bound) { for (int j = 0; j < nb && j < 64; j++) if (binding[j] == x[3]) bits[x[1]] |= 1ull << j; }
        else if ((op == 61 || op == 65 || op == 66 || op == 83 || op == 86 || op == 100) && n >= 4 && x[2] < bound) from[x[2]] = x[3];   // Load, AccessChain, CopyObject, SampledImage, Image
        else if ((op == 95 || op == 103 || op == 104 || op == 313) && n >= 4) {
            uint32_t a = x[3]; int hops = 0; while (a < bound && !bits[a] && from[a] && hops++ < 32) a = from[a];
            r |= a < bound && bits[a] ? bits[a] : ~0ull; }
        i += n; }
    free(from); free(bits);
    return r;
}
// The module with every single-texel read (OpImageFetch) of the bindings in mask taken at its place in an image k times the size (0 < k < 1), and every size asked of
// them (OpImageQuerySize, QuerySizeLod) as the game's own: the shader goes on reckoning in the game's texels while the binding holds the small image. The texel read is the
// one under the asked texel's centre: ((c + 0.5) * k) rounded down, which gives the small image's own pixel back in a pass of its size (the game's texel there is
// floor((p + 0.5) / k), less than one texel off). Only 2D images (also arrayed, whose layer stays); malloc'd, *onw words. NULL when there is nothing to change, or a
// read whose image or types cannot be followed
uint32_t *spv_texel_scale(const uint32_t *w, uint32_t nw, const uint16_t *binding, int nb, uint64_t mask, float k, uint32_t *onw) {
    *onw = 0; if (nw < 5 || w[0] != 0x07230203 || w[3] > 1u << 22 || !mask) return NULL;
    uint32_t bound = w[3], fn = 0, sites = 0, f32 = 0, i32[2] = {0}, *o = NULL, vf[4] = {0}, vi[4] = {0}, *from = calloc(bound, sizeof *from), *type = calloc(bound, sizeof *type); uint64_t *bits = calloc(bound, sizeof *bits);
    uint8_t *dim = calloc(bound, 1);   // dim: per image type 2 (2D) or 3 (2D array), 0 any other; type: the image type of a loaded image
    if (!from || !type || !bits || !dim) goto out;
    #define TEXEL_OF(x, hit, n_) do { uint32_t a_ = (x)[3]; int hops_ = 0; while (a_ < bound && !bits[a_] && from[a_] && hops_++ < 32) a_ = from[a_]; \
        if (a_ >= bound || !bits[a_]) goto out; (n_) = (x)[3] < bound && type[(x)[3]] < bound ? dim[type[(x)[3]]] : 0; (hit) = (bits[a_] & mask) != 0 && (n_); } while (0)
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; const uint32_t *x = &w[i]; if (!n || i + n > nw) goto out;
        if (op == 54 && !fn) fn = i;
        if (op == 71 && n >= 4 && x[2] == 33 && x[1] < bound) { for (int j = 0; j < nb && j < 64; j++) if (binding[j] == x[3]) bits[x[1]] |= 1ull << j; }
        else if (op == 22 && n == 3 && x[2] == 32) f32 = x[1];
        else if (op == 21 && n == 4 && x[2] == 32) i32[x[3] & 1] = x[1];
        else if (op == 23 && n == 4 && (x[3] == 2 || x[3] == 3)) { if (f32 && x[2] == f32) vf[x[3]] = x[1]; else if ((i32[0] && x[2] == i32[0]) || (i32[1] && x[2] == i32[1])) vi[x[3]] = x[1]; }
        else if (op == 25 && n >= 9 && x[1] < bound) dim[x[1]] = x[3] == 1 && !x[6] ? (x[5] ? 3 : 2) : 0;
        else if ((op == 61 || op == 65 || op == 66 || op == 83 || op == 86 || op == 100) && n >= 4 && x[2] < bound) { from[x[2]] = x[3]; if (op == 61 || op == 100 || op == 83) type[x[2]] = x[1]; }
        else if ((op == 95 || op == 103 || op == 104) && n >= 4) { int hit, d; TEXEL_OF(x, hit, d); if (hit) { if (op == 95 && !vi[d]) goto out; sites++; } }
        else if (op == 313) goto out;
        i += n; }
    if (!fn || !sites || !f32 || !(o = malloc(((size_t)nw + 64 + 20 * (size_t)sites) * 4))) goto out;
    uint32_t id = bound, no = 5, ck = id++, cr = id++, ch = id++, c1 = id++, kv[4], rv[4], hv[4], b[3]; const float r = 1.0f / k, h = 0.5f; memcpy(b, &k, 4); memcpy(b + 1, &r, 4); memcpy(b + 2, &h, 4);
    for (int d = 2; d < 4; d++) { kv[d] = id++; rv[d] = id++; hv[d] = id++; }
    memcpy(o, w, 20);
    #define EMIT(...) do { const uint32_t e_[] = {__VA_ARGS__}; memcpy(o + no, e_, sizeof e_); no += sizeof e_ / 4; } while (0)
    for (uint32_t i = 5; i < nw; i += w[i] >> 16) { const uint32_t *x = &w[i]; uint32_t n = x[0] >> 16, op = x[0] & 0xffff;
        if (i == fn) {
            EMIT(4u << 16 | 43, f32, ck, b[0]); EMIT(4u << 16 | 43, f32, cr, b[1]); EMIT(4u << 16 | 43, f32, ch, b[2]); EMIT(4u << 16 | 43, f32, c1, 0x3f800000u);
            for (uint32_t d = 2; d < 4; d++) if (!vf[d]) { vf[d] = id++; EMIT(4u << 16 | 23, vf[d], f32, d); }
            EMIT(5u << 16 | 44, vf[2], kv[2], ck, ck); EMIT(5u << 16 | 44, vf[2], rv[2], cr, cr); EMIT(5u << 16 | 44, vf[2], hv[2], ch, ch);
            EMIT(6u << 16 | 44, vf[3], kv[3], ck, ck, c1); EMIT(6u << 16 | 44, vf[3], rv[3], cr, cr, c1); EMIT(6u << 16 | 44, vf[3], hv[3], ch, ch, ch); }
        int hit = 0, d = 0; if (i > fn && n >= 4 && (op == 95 || op == 103 || op == 104)) TEXEL_OF(x, hit, d);
        if (hit && op == 95) {
            uint32_t a = id++, s = id++, m = id++, c = id++;
            EMIT(4u << 16 | 111, vf[d], a, x[4]); EMIT(5u << 16 | 129, vf[d], s, a, hv[d]); EMIT(5u << 16 | 133, vf[d], m, s, kv[d]); EMIT(4u << 16 | 110, vi[d], c, m);   // ConvertSToF, FAdd, FMul, ConvertFToS
            memcpy(o + no, x, (size_t)n * 4); o[no + 4] = c; no += n; }
        else if (hit) {
            uint32_t q = id++, a = id++, m = id++, s = id++;
            memcpy(o + no, x, (size_t)n * 4); o[no + 2] = q; no += n;
            EMIT(4u << 16 | 111, vf[d], a, q); EMIT(5u << 16 | 133, vf[d], m, a, rv[d]); EMIT(5u << 16 | 129, vf[d], s, m, hv[d]); EMIT(4u << 16 | 110, x[1], x[2], s); }
        else { memcpy(o + no, x, (size_t)n * 4); no += n; } }
    o[3] = id; *onw = no;
    #undef EMIT
    #undef TEXEL_OF
out:
    free(from); free(type); free(bits); free(dim);
    return o;
}
// A percentage of the 3D resolution as a factor: 67 is two thirds (720 lines of 1080)
float vk_rs_factor(int pct) { return pct == 67 ? 2.0f / 3.0f : (float)pct / 100.0f; }
// ---- Super resolution for the small picture (shaders/rs_up.frag) ----
// A fragment shader that reads one 2D texture once and nothing else of an image (the draw that puts the finished scene into the window) with that read replaced by a call
// of the function rs_up(sampler2D, vec2, float, float) of the module lib, whose types, constants and code are taken over. malloc'd, *onw words; NULL when the shader reads
// more than that, or in a way not covered. lib NULL: only the question whether it is such a shader (any non-NULL answer is a copy to free)
typedef struct { uint8_t from, to, res; } spv_ids;   // which words of an instruction are ids: [from, to), and the word of its result (0 none)
static spv_ids spv_op_ids(const uint32_t *x, uint32_t n) {
    const uint32_t op = x[0] & 0xffff; const uint8_t m = (uint8_t)(n > 255 ? 255 : n);
    switch (op) {
    case 19: case 20: case 21: case 22: return (spv_ids){1, 2, 1};                              // TypeVoid, Bool, Int, Float
    case 23: return (spv_ids){1, 3, 1}; case 25: return (spv_ids){1, 3, 1};                     // TypeVector, TypeImage
    case 27: case 28: case 30: case 33: return (spv_ids){1, m, 1};                              // TypeSampledImage, Array, Struct, Function
    case 32: return (spv_ids){3, 4, 1};                                                         // TypePointer (word 2 is its storage class; the result is mapped by res)
    case 41: case 42: case 43: return (spv_ids){1, 3, 2};                                       // ConstantTrue, False, Constant
    case 54: return (spv_ids){1, 3, 2};                                                         // Function (its type, word 4, by the caller)
    case 59: return (spv_ids){1, 3, 2}; case 61: return (spv_ids){1, 4, 2};                     // Variable, Load
    case 62: return (spv_ids){1, 3, 0}; case 79: return (spv_ids){1, 5, 2}; case 81: return (spv_ids){1, 4, 2};   // Store, VectorShuffle, CompositeExtract
    case 12: return (spv_ids){1, m, 2};                                                         // ExtInst (its number, word 4, is kept by the caller)
    case 88: return (spv_ids){1, m, 2};                                                         // ImageSampleExplicitLod (its operand mask, word 5, is kept by the caller)
    case 246: return (spv_ids){1, 3, 0}; case 247: return (spv_ids){1, 2, 0}; case 250: return (spv_ids){1, 4, 0};   // LoopMerge, SelectionMerge, BranchConditional
    case 248: return (spv_ids){1, 2, 1}; case 249: case 254: return (spv_ids){1, 2, 0}; case 56: case 253: return (spv_ids){1, 1, 0};
    default: return (spv_ids){1, m, 2}; }
}
static int spv_known_op(uint32_t op) {   // the function's instructions: every operand an id, or listed above
    return op == 12 || (op >= 54 && op <= 57) || op == 59 || op == 61 || op == 62 || op == 65 || (op >= 79 && op <= 81) || op == 88 || op == 96 || op == 100 || op == 103 ||
           (op >= 109 && op <= 112) || op == 124 || op == 207 || op == 208 || (op >= 126 && op <= 148) || (op >= 154 && op <= 191) || op == 245 || (op >= 246 && op <= 250) || op == 253 || op == 254;
}
uint32_t *spv_upscale(const uint32_t *w, uint32_t nw, const uint32_t *lib, uint32_t nl, float sharp, float lin, uint32_t *onw);
uint32_t *spv_upscale(const uint32_t *w, uint32_t nw, const uint32_t *lib, uint32_t nl, float sharp, float lin, uint32_t *onw) {
    *onw = 0; if (nw < 5 || w[0] != 0x07230203 || w[3] > 1u << 20) return NULL;
    uint32_t bound = w[3], fn = 0, site = 0, reads = 0, f32 = 0, v2 = 0, glsl = 0, var = 0, caps = 5, mm = 0, *o = NULL, *map = NULL; int query = 0;
    uint32_t *from = calloc(bound, sizeof *from), *type = calloc(bound, sizeof *type), *def = calloc(bound, sizeof *def); uint8_t *need = NULL, *inside = NULL;   // def: where a global is declared
    if (!from || !type || !def) goto out;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; const uint32_t *x = &w[i]; if (!n || i + n > nw) goto out;
        if (op == 17) { caps = i + n; if (x[1] == 50) query = 1; }
        if (op == 11 && n >= 3 && !memcmp(&x[2], "GLSL.std.450", 12)) glsl = x[1];
        if (op == 14) mm = i;   // OpMemoryModel: the extended instruction sets are imported before it
        if (op == 54 && !fn) fn = i;
        if (op == 22 && n == 3 && x[2] == 32) f32 = x[1];
        else if (op == 23 && n == 4 && f32 && x[2] == f32 && x[3] == 2) v2 = x[1];
        if (!fn && op >= 19 && op <= 32 && n >= 2 && x[1] < bound) def[x[1]] = i;
        if (!fn && op == 59 && x[2] < bound) def[x[2]] = i;
        if (fn && op >= 54 && n >= 3 && op != 62 && x[1] < bound && x[2] < bound) type[x[2]] = x[1];
        if ((op == 61 || op == 83) && n >= 4 && x[2] < bound) from[x[2]] = x[3];
        if ((op >= 87 && op <= 107) || op == 313 || (op >= 305 && op <= 320)) { if (op == 100) goto next; reads++; if (op == 87 || op == 88) site = i; }
    next: i += n; }
    if (reads != 1 || !site || !fn || !f32 || !v2 || !mm) goto out;
    { const uint32_t *x = &w[site]; uint32_t a = x[3], hops = 0; while (a < bound && from[a] && hops++ < 8) a = from[a];
      if (a >= bound || !def[a] || (w[def[a]] & 0xffff) != 59 || w[def[a] + 3] != 0 || x[4] >= bound || type[x[4]] != v2) goto out;   // a sampler variable of its own (UniformConstant), a vec2 place
      uint32_t p = w[def[a] + 1]; if (p >= bound || !def[p] || (w[def[p]] & 0xffff) != 32) goto out;
      uint32_t si = w[def[p] + 3]; if (si >= bound || !def[si] || (w[def[si]] & 0xffff) != 27) goto out;
      uint32_t im = w[def[si] + 2]; if (im >= bound || !def[im] || (w[def[im]] & 0xffff) != 25) goto out;
      const uint32_t *t = &w[def[im]]; if (t[2] != f32 || t[3] != 1 || t[4] != 0 || t[5] != 0 || t[6] != 0) goto out;   // float, 2D, no comparison, not arrayed, one sample
      var = a; }
    if (!lib) { if ((o = malloc((size_t)nw * 4))) { memcpy(o, w, (size_t)nw * 4); *onw = nw; } goto out; }
    if (nl < 5 || lib[0] != 0x07230203 || lib[3] > 1u << 16) goto out;
    {   // the library: the one function called rs_up is the one that is not the entry point
        uint32_t lb = lib[3], entry = 0, l0 = 0, l1 = 0, fid = 0, lglsl = 0, id = bound, no;
        map = calloc(lb, sizeof *map); need = calloc(lb, 1); inside = calloc(lb, 1); if (!map || !need || !inside) goto out;
        for (uint32_t i = 5; i < nl;) { uint32_t n = lib[i] >> 16, op = lib[i] & 0xffff; const uint32_t *x = &lib[i]; if (!n || i + n > nl) goto out;
            if (op == 15) entry = x[2];
            if (op == 11) lglsl = x[1];
            if (op == 54 && x[2] != entry) { if (l0) goto out; l0 = i; fid = x[2]; }
            if (op == 56 && l0 && !l1 && i > l0) l1 = i + n;
            i += n; }
        if (!l0 || !l1 || !lglsl) goto out;
        map[lglsl] = glsl ? glsl : id++;
        #define EACH_ID(x, n, j) for (uint32_t j = 1; j < (n); j++) if (id_word(x, n, j))
        #define id_word(x, n, j) ({ const spv_ids s_ = spv_op_ids(x, n); const uint32_t op_ = (x)[0] & 0xffff; ((j) >= s_.from && (j) < s_.to && !(op_ == 12 && (j) == 4) && !(op_ == 88 && (j) == 5) && !(op_ == 25 && (j) > 2)) || (j) == s_.res || (op_ == 54 && (j) == 4); })
        for (uint32_t i = l0; i < l1; i += lib[i] >> 16) { const uint32_t *x = &lib[i]; const uint32_t n = x[0] >> 16; if (!spv_known_op(x[0] & 0xffff) || (x[0] & 0xffff) == 57) goto out;
            EACH_ID(x, n, j) { if (x[j] >= lb) goto out; need[x[j]] = 1; } }
        for (int again = 1; again;) { again = 0;   // the globals those name, and the ones they name
            for (uint32_t i = 5; i < l0 && (lib[i] & 0xffff) != 54; i += lib[i] >> 16) { const uint32_t *x = &lib[i]; const uint32_t n = x[0] >> 16, op = x[0] & 0xffff; if (op < 19 || op > 50) continue;
                const uint32_t r = x[op >= 41 ? 2 : 1]; if (r >= lb || !need[r]) continue;
                EACH_ID(x, n, j) { if (x[j] >= lb) goto out; if (!need[x[j]]) { need[x[j]] = 1; again = 1; } } } }
        o = malloc(((size_t)nw + nl + 64) * 4); if (!o) goto out;
        memcpy(o, w, (size_t)caps * 4); no = caps; if (!query) { o[no++] = 2u << 16 | 17; o[no++] = 50; }   // capability ImageQuery (textureSize)
        memcpy(o + no, &w[caps], (size_t)(mm - caps) * 4); no += mm - caps;
        if (!glsl) { o[no++] = 6u << 16 | 11; o[no++] = map[lglsl]; memcpy(o + no, "GLSL.std.450\0\0\0", 16); no += 4; }
        memcpy(o + no, &w[mm], (size_t)(fn - mm) * 4); no += fn - mm;
        for (uint32_t i = 5; i < l0 && (lib[i] & 0xffff) != 54; i += lib[i] >> 16) { const uint32_t *x = &lib[i]; const uint32_t n = x[0] >> 16, op = x[0] & 0xffff; if (op < 19 || op > 50) continue;
            const uint32_t at = op >= 41 ? 2 : 1, r = x[at]; if (r >= lb || !need[r] || n > 64) { if (r < lb && need[r]) goto fail; continue; }
            uint32_t c[64]; memcpy(c, x, (size_t)n * 4); EACH_ID(x, n, j) if (j != at) { if (!map[x[j]]) goto fail; c[j] = map[x[j]]; }
            for (uint32_t k = 5; k < no && !map[r]; k += o[k] >> 16) if (o[k] == c[0]) {   // the same declaration in the game's module (two equal types are not allowed)
                int same = 1; for (uint32_t j = 1; j < n; j++) if (j != at && o[k + j] != c[j]) { same = 0; break; }
                if (same) map[r] = o[k + at]; }
            if (!map[r]) { map[r] = c[at] = id++; memcpy(o + no, c, (size_t)n * 4); no += n; } }
        const uint32_t cs = id++, cl = id++; uint32_t fb[2]; memcpy(fb, &sharp, 4); memcpy(fb + 1, &lin, 4);
        { const uint32_t e[8] = {4u << 16 | 43, f32, cs, fb[0], 4u << 16 | 43, f32, cl, fb[1]}; memcpy(o + no, e, sizeof e); no += 8; }
        for (uint32_t i = l0; i < l1; i += lib[i] >> 16) { const uint32_t *x = &lib[i]; const spv_ids s = spv_op_ids(x, x[0] >> 16); if (s.res && s.res < x[0] >> 16 && !map[x[s.res]]) { map[x[s.res]] = id++; inside[x[s.res]] = 1; } }
        memcpy(o + no, &w[fn], (size_t)(site - fn) * 4); no += site - fn;
        { const uint32_t *x = &w[site]; const uint32_t e[8] = {8u << 16 | 57, x[1], x[2], map[fid], var, x[4], cs, cl}; memcpy(o + no, e, sizeof e); no += 8;   // OpFunctionCall
          const uint32_t next = site + (x[0] >> 16); memcpy(o + no, &w[next], (size_t)(nw - next) * 4); no += nw - next; }
        for (uint32_t i = l0; i < l1; i += lib[i] >> 16) { const uint32_t *x = &lib[i]; const uint32_t n = x[0] >> 16; memcpy(o + no, x, (size_t)n * 4);
            EACH_ID(x, n, j) { if (!map[x[j]]) goto fail; o[no + j] = map[x[j]]; }
            no += n; }
        {   // its RelaxedPrecision decorations (mediump), behind the game's own
            uint32_t at = 5, k = 0; while (at < no && ((o[at] & 0xffff) < 19 || (o[at] & 0xffff) > 39)) at += o[at] >> 16;
            for (uint32_t pass = 0; pass < 2; pass++) { uint32_t p = at;
                for (uint32_t i = 5; i < l0 && (lib[i] & 0xffff) != 54; i += lib[i] >> 16) if (lib[i] == (3u << 16 | 71) && lib[i + 2] == 0 && lib[i + 1] < lb && inside[lib[i + 1]]) {
                    if (pass) { o[p++] = lib[i]; o[p++] = map[lib[i + 1]]; o[p++] = 0; } else k += 3; }
                if (!pass) { memmove(&o[at + k], &o[at], (size_t)(no - at) * 4); no += k; } } }
        o[3] = id; *onw = no; goto out;
        #undef EACH_ID
        #undef id_word
    fail: free(o); o = NULL;
    }
out:
    free(from); free(type); free(def); free(map); free(need); free(inside);
    return o;
}
