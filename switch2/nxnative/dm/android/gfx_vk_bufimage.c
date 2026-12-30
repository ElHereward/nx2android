// Android port, Vulkan backend: a 2D texture that is only read as a buffer, rewritten as a texel buffer (see gfx_vk.h; called by gfx_vk_shader.c vk_shader).
// Plain C over the SPIR-V words, without Vulkan, so tests/test_vk_buffer_image.py builds and checks it on the PC.
//
// On the Switch the texture's header says what it is, not the shader: a buffer texture (NVN_TEXTURE_TARGET_BUFFER) read by an instruction for 2D textures works, its
// x is the element. Koei Tecmo's effect engine (Pokemon Pokopia) binds its emitters' parameters that way and reads element i at (i & 16383, i >> 14). A Vulkan 2D
// binding cannot take a buffer view: it got the dummy picture, so every parameter read 0. The particle shaders then never saw the flag that ends a particle, and
// each pick-up or step in the grass left an effect that was simulated for the rest of the session (from 5 to 43 dispatches a frame in minutes).
// A binding is rewritten when each of its reads is a texel fetch at level 0 at those coordinates of one element: the image becomes a Buffer one and the fetch takes
// x + (y << 14). Any other use (a filtered read, a size query, other coordinates) leaves it as it is.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

uint32_t *spv_buffer_images(const uint32_t *w, uint32_t nw, uint32_t set, const uint16_t *bind, uint8_t *hit, int nb, uint32_t *onw);

typedef struct { const uint32_t *w; uint32_t nw, nid, *at; } bic;   // at: the word an id is defined at
static uint32_t bi_op(const bic *c, uint32_t id) { return id < c->nid && c->at[id] ? c->w[c->at[id]] & 0xffff : 0; }
static int bi_const(const bic *c, uint32_t id, uint32_t v) { return bi_op(c, id) == 43 && c->w[c->at[id]] >> 16 == 4 && c->w[c->at[id] + 3] == v; }   // OpConstant, 32-bit
// one step back from id: through a copy, a load of a variable (its last store before) or the translator's coordinate scale function (its first argument); 0 at the value's own instruction
static uint32_t bi_back(const bic *c, uint32_t id) {
    uint32_t op = bi_op(c, id), i = id < c->nid ? c->at[id] : 0, ptr = 0, val = 0;
    if (op == 83 || op == 124) return c->w[i + 3];                              // CopyObject, Bitcast
    if (op == 61) ptr = c->w[i + 3];                                            // Load
    else if (op == 57 && c->w[i] >> 16 >= 5) ptr = c->w[i + 4];                 // FunctionCall: f(coordinate, ...)
    if (!ptr || bi_op(c, ptr) != 59) return 0;
    for (uint32_t j = c->at[ptr]; j < i;) { uint32_t n = c->w[j] >> 16; if ((c->w[j] & 0xffff) == 62 && c->w[j + 1] == ptr) val = c->w[j + 2]; j += n; }
    return val;
}
static uint32_t bi_value(const bic *c, uint32_t id) { for (int h = 0; h < 8; h++) { uint32_t b = bi_back(c, id); if (!b) break; id = b; } return id; }
static int bi_same(const bic *c, uint32_t a, uint32_t b) {   // both come from one value, at most 8 steps back (a loop's counter leads further)
    for (int h = 0; a && h < 8; h++, a = bi_back(c, a)) { uint32_t x = b; for (int g = 0; x && g < 8; g++, x = bi_back(c, x)) if (x == a) return 1; }
    return 0;
}
// the coordinate of a fetch is (i & 16383, i >> 14): the id of the constant 14, else 0
static uint32_t bi_coord(const bic *c, uint32_t co) {
    uint32_t i = co < c->nid ? c->at[co] : 0; if (!i || (c->w[i] & 0xffff) != 80 || c->w[i] >> 16 != 5) return 0;   // CompositeConstruct x y
    uint32_t x = bi_value(c, c->w[i + 3]), y = bi_value(c, c->w[i + 4]); if (x >= c->nid || y >= c->nid) return 0;
    uint32_t xi = c->at[x], yi = c->at[y], xo = bi_op(c, x), yo = bi_op(c, y);
    if (xo != 199 || (yo != 194 && yo != 195)) return 0;                            // BitwiseAnd; ShiftRight{Logical,Arithmetic}
    uint32_t of = bi_const(c, c->w[xi + 4], 16383) ? c->w[xi + 3] : bi_const(c, c->w[xi + 3], 16383) ? c->w[xi + 4] : 0;
    if (!of || !bi_const(c, c->w[yi + 4], 14)) return 0;
    return bi_same(c, of, c->w[yi + 3]) ? c->w[yi + 4] : 0;
}
// bind[nb]: the set's 2D texture bindings; hit[k] is set for each one rewritten. NULL when none is
uint32_t *spv_buffer_images(const uint32_t *w, uint32_t nw, uint32_t set, const uint16_t *bind, uint8_t *hit, int nb, uint32_t *onw) {
    memset(hit, 0, (size_t)nb);
    int has = 0; for (uint32_t i = 5; i < nw && !has;) { uint32_t n = w[i] >> 16; if (!n || i + n > nw) return NULL; has = (w[i] & 0xffff) == 43 && n == 4 && w[i + 3] == 16383; i += n; }
    if (!has || !nb) return NULL;   // (nearly every shader ends here)
    bic c = {.w = w, .nw = nw, .nid = w[3]}; uint32_t base = w[3], *o = NULL;
    c.at = calloc(base, 4); uint32_t *dset = malloc((size_t)base * 4), *k14 = calloc(nw, 4); uint8_t *var = calloc(base, 1), *img = calloc(base, 1), *bad = calloc((size_t)nb + 1, 1), *seen = calloc((size_t)nb + 1, 1);
    if (!c.at || !dset || !k14 || !var || !img || !bad || !seen) goto done;
    memset(dset, 0xff, (size_t)base * 4);
    uint32_t fn0 = 0;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff;
        if (op == 54 && !fn0) fn0 = i;
        if (op == 71 && n >= 4 && w[i + 2] == 34 && w[i + 1] < base) dset[w[i + 1]] = w[i + 3];
        else if (op >= 19 && op <= 39) { if (op != 39 && w[i + 1] < base) c.at[w[i + 1]] = i; }   // OpType*
        else if ((op == 43 || op == 54 || op == 55 || op == 57 || op == 59 || op == 61 || op == 65 || op == 66 || op == 80 || op == 81 || op == 83 || op == 86 || (op >= 87 && op <= 98) || op == 100 ||
                  (op >= 103 && op <= 107) || op == 124 || (op >= 126 && op <= 205)) && n >= 3 && w[i + 2] < base) c.at[w[i + 2]] = i;
        i += n; }
    if (!fn0) goto done;
    for (uint32_t i = 5; i < fn0;) { uint32_t n = w[i] >> 16;
        if ((w[i] & 0xffff) == 71 && n >= 4 && w[i + 2] == 33 && w[i + 1] < base && dset[w[i + 1]] == set) for (int k = 0; k < nb; k++) if (w[i + 3] == bind[k]) var[w[i + 1]] = (uint8_t)(k + 1);
        i += n; }
    for (uint32_t v = 1; v < base; v++) if (var[v]) {   // a pointer to a sampled 2D image, one, not an array
        uint32_t vi = c.at[v], p = vi && bi_op(&c, v) == 59 ? c.at[w[vi + 1]] : 0, s = p && (w[p] & 0xffff) == 32 ? c.at[w[p + 3]] : 0, t = s && (w[s] & 0xffff) == 27 ? c.at[w[s + 2]] : 0;
        if (!t || (w[t] & 0xffff) != 25 || w[t] >> 16 != 9 || w[t + 3] != 1 || w[t + 5] || w[t + 6]) bad[var[v]] = 1;
    }
    for (uint32_t i = fn0; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff;
        uint32_t a = n >= 4 ? w[i + 3] : 0;
        if (op == 61 && a < base && var[a]) img[w[i + 2]] = var[a];                          // the sampled image
        else if (op == 100 && a < base && img[a]) img[w[i + 2]] = img[a];                    // its image
        else if (op == 95 && a < base && img[a]) {
            if (n == 5 || (n == 7 && w[i + 5] == 2 && bi_const(&c, w[i + 6], 0))) k14[i] = bi_coord(&c, w[i + 4]);
            if (k14[i]) seen[img[a]] = 1; else bad[img[a]] = 1;
        } else {   // any other instruction that takes one: by where its operands are ids (a literal can equal an id's number)
            uint32_t k0 = op == 57 ? 4 : op == 62 || op == 99 ? 1 : op == 60 || op == 65 || op == 66 || op == 83 || (op >= 86 && op <= 98) || (op >= 103 && op <= 107) ? 3 : 0, k1 = op == 57 ? n : op == 62 ? 3 : k0 + 1;
            for (uint32_t k = k0; k0 && k < k1 && k < n; k++) { uint32_t x = w[i + k]; if (x < base && (img[x] || var[x])) bad[img[x] ? img[x] : var[x]] = 1; }
        }
        i += n; }
    int any = 0; for (int k = 0; k < nb; k++) any |= hit[k] = seen[k + 1] && !bad[k + 1];
    if (!any) goto done;
    uint32_t nfetch = 0, nvar = 0; for (uint32_t i = 5; i < nw; i += w[i] >> 16) { nfetch += (w[i] & 0xffff) == 95; nvar += (w[i] & 0xffff) == 59; }
    o = malloc(((size_t)nw + 24 * (size_t)nfetch + 24 * (size_t)nvar + 16) * 4); if (!o) { memset(hit, 0, (size_t)nb); goto done; }
    uint32_t no = 5, next = base, cap = 0, tim[8][3], ntim = 0; memcpy(o, w, 20);   // tim: a sampled type, its Buffer image type, the pointer to it
    for (uint32_t i = 5; i < fn0; i += w[i] >> 16) cap |= (w[i] & 0xffff) == 17 && w[i + 1] == 46;
    if (!cap) { o[no++] = 2u << 16 | 17; o[no++] = 46; }                                     // OpCapability SampledBuffer
    for (uint32_t i = 5; i < fn0;) { uint32_t n = w[i] >> 16; if (!((w[i] & 0xffff) == 59 && var[w[i + 2]] && hit[var[w[i + 2]] - 1])) { memcpy(&o[no], &w[i], n * 4); no += n; } i += n; }
    int full = 0; uint32_t *vt = dset;   // (reused: a rewritten variable's image type)
    for (uint32_t v = 1; v < base; v++) if (var[v] && hit[var[v] - 1]) {
        uint32_t t = c.at[w[c.at[w[c.at[w[c.at[v] + 1]] + 3]] + 2]], st = w[t + 2], j = 0;
        while (j < ntim && tim[j][0] != st) j++;
        if (j == ntim) { if (ntim == 8) { full = 1; break; }
            uint32_t it = 0, pt = 0;   // types are unique in a module: what it has already is used
            for (uint32_t i = 5; i < fn0; i += w[i] >> 16) if (w[i] == (9u << 16 | 25) && w[i + 2] == st && w[i + 3] == 5 && !w[i + 4] && !w[i + 5] && !w[i + 6] && w[i + 7] == 1 && !w[i + 8]) it = w[i + 1];
            if (it) for (uint32_t i = 5; i < fn0; i += w[i] >> 16) if (w[i] == (4u << 16 | 32) && !w[i + 2] && w[i + 3] == it) pt = w[i + 1];
            if (!it) { it = next++; uint32_t d[9] = {9u << 16 | 25, it, st, 5, 0, 0, 0, 1, 0}; memcpy(&o[no], d, sizeof d); no += 9; }   // OpTypeImage, Dim Buffer
            if (!pt) { pt = next++; uint32_t d[4] = {4u << 16 | 32, pt, 0, it}; memcpy(&o[no], d, sizeof d); no += 4; }                // OpTypePointer UniformConstant
            tim[ntim][0] = st; tim[ntim][1] = it; tim[ntim++][2] = pt; }
        vt[v] = tim[j][1]; uint32_t d[4] = {4u << 16 | 59, tim[j][2], v, 0}; memcpy(&o[no], d, sizeof d); no += 4;
    }
    for (uint32_t i = fn0; i < nw && !full;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff, a = n >= 4 ? w[i + 3] : 0;
        if (op == 95 && a < base && img[a] && hit[img[a] - 1]) {
            uint32_t ct = w[c.at[w[c.at[w[i + 4]] + 1]] + 2], q = c.at[w[i + 4]], hi = next++, el = next++;   // the coordinate's component type; its x and y
            uint32_t d[15] = {5u << 16 | 196, ct, hi, w[q + 4], k14[i], 5u << 16 | 197, ct, el, w[q + 3], hi, 5u << 16 | 95, w[i + 1], w[i + 2], a, el};   // ShiftLeftLogical, BitwiseOr, ImageFetch
            memcpy(&o[no], d, sizeof d); no += 15; i += n; continue; }
        memcpy(&o[no], &w[i], n * 4);
        if (op == 61 && a < base && var[a] && hit[var[a] - 1]) { o[no + 1] = vt[a]; vt[w[i + 2]] = vt[a]; }
        else if (op == 100 && a < base && img[a] && hit[img[a] - 1]) { o[no] = n << 16 | 83; o[no + 1] = vt[a]; vt[w[i + 2]] = vt[a]; }   // OpImage of what is an image now: a copy
        no += n; i += n; }
    if (full) { free(o); o = NULL; memset(hit, 0, (size_t)nb); } else { o[3] = next; *onw = no; }
done:
    free(c.at); free(dset); free(k14); free(var); free(img); free(bad); free(seen);
    return o;
}
