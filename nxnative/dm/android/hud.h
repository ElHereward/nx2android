// The performance overlay's contents and layout (the pause menu's Show FPS), in the manner of MangoHud: coloured labels, the values in columns with small units, a frame-time line.
// It turns the readings (hud_info) and the player's options (overlay_layout.h fpso_*) into one list of quads (hud_inst), which the backend draws with a single instanced draw.
// Nothing of a game, a graphics API or Android in here: every port has it, a new reading is a field of hud_info and a row in hud_rows, and tests/test_hud.py runs it on the computer.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "overlay_layout.h"
#include "pixel_font.h"
// ---- the glyph atlas: printable ASCII and the degree sign (written \x7f in the strings below), a cell each at the font's own size, one byte a texel; four sets: the letters, then
// the letters grown by 1, 2 and 3 texels every way (the outlines). It is made once: size and colour are the quads', so no option needs it made again ----
#define HUD_DEG "\x7f"
enum { HUD_NCH = 96, HUD_SETS = 4, HUD_COLS = 24, HUD_CW = 20, HUD_CH = 22, HUD_ORG = 3, HUD_BASE = 15,   // HUD_ORG: a letter's left edge in its cell; HUD_BASE: its baseline's row
       HUD_AW = HUD_COLS * HUD_CW, HUD_AH = HUD_CH * (HUD_NCH * HUD_SETS / HUD_COLS) };
typedef struct { uint8_t adv[HUD_NCH]; } hud_font;   // the advances in texels; the digits all as wide as the widest (a changing number does not jitter)
typedef struct { uint8_t *px; int x0, y0; } hud_cell_;
static inline void hud_plot_(void *u, int x, int y) { const hud_cell_ *c = u; if (x >= 0 && y >= 0 && x < HUD_CW && y < HUD_CH) c->px[(c->y0 + y) * HUD_AW + c->x0 + x] = 255; }
static inline void hud_atlas(const uint8_t *pack, uint8_t *px, hud_font *f) {   // px: HUD_AW x HUD_AH bytes, or NULL for the advances alone
    int dig = 0;
    if (px) memset(px, 0, (size_t)HUD_AW * HUD_AH);
    for (int i = 0; i < HUD_NCH; i++) {
        char s[3] = {(char)(32 + i), 0, 0}; if (i == HUD_NCH - 1) { s[0] = (char)0xC2; s[1] = (char)0xB0; }   // U+00B0
        int a = pf_width(pack, s); f->adv[i] = (uint8_t)(a > 255 ? 255 : a); if (i >= '0' - 32 && i <= '9' - 32 && a > dig) dig = a;
        for (int g = 0; px && g < HUD_SETS; g++) {
            int id = g * HUD_NCH + i; hud_cell_ c = {px, id % HUD_COLS * HUD_CW, id / HUD_COLS * HUD_CH};
            for (int dy = -g; dy <= g; dy++) for (int dx = -g; dx <= g; dx++) pf_draw(pack, s, HUD_ORG + dx, HUD_BASE + dy, 1, hud_plot_, &c);
        }
    }
    for (int i = '0' - 32; i <= '9' - 32; i++) f->adv[i] = (uint8_t)dig;
}
// ---- one quad: a letter (r < 0: u0 .. v1 in the atlas's texels) or a solid rectangle with corners of radius r. The vertex attributes of shaders/hud.vert ----
typedef struct { float x0, y0, x1, y1, u0, v0, u1, v1; uint8_t rgba[4]; float r; } hud_inst;
enum { HUD_MAX = 640, HUD_GRAPH_N = 120 };   // quads at most (a list that would need more is cut off); the graph's intervals
// ---- the readings. -1: not known, and its row is left out, but the frame rate's and the frame time's rows then show dashes. Temperatures: -1000. mw, min: -2 while charging ----
typedef struct { int fps, low, ft, ft_max;   // frames a second; the 1 % low; the last second's mean and longest frame time, tenths of a ms
                 int cpu, gpu;               // the game's load, percent: of all cores together; the time the GPU works on its frames
                 int soc, bat, bat_pct, mw, min; char driver[64]; } hud_info;
typedef struct { char label[24], val[2][24], unit[2][8]; uint8_t rgb[3]; int hot[2], small; } hud_row;   // hot: this value in red; small: the value is a text, in the units' size
static inline hud_row *hud_put_(hud_row *r, const char *label, uint32_t rgb) {
    memset(r, 0, sizeof *r); snprintf(r->label, sizeof r->label, "%s", label); r->rgb[0] = (uint8_t)(rgb >> 16); r->rgb[1] = (uint8_t)(rgb >> 8); r->rgb[2] = (uint8_t)rgb; return r;
}
#define HUD_VAL_(r, i, u, ...) (snprintf((r)->val[i], sizeof (r)->val[i], __VA_ARGS__), snprintf((r)->unit[i], sizeof (r)->unit[i], "%s", u))
enum { HUD_ROWS = 11 };
static inline int hud_rows(const hud_info *h, int opts, hud_row *out) {   // the rows shown, in their order
    int want = fpso_rows(opts), n = 0; hud_row *r;
    if (want & FPSO_FPS) { r = hud_put_(&out[n++], "FPS", 0xf0716b); if (h->fps < 0) HUD_VAL_(r, 0, "", "--"); else HUD_VAL_(r, 0, "", "%d", h->fps > 999 ? 999 : h->fps); }
    if (want & FPSO_LOW) { r = hud_put_(&out[n++], "1% LOW", 0xf0716b); if (h->low < 0) HUD_VAL_(r, 0, "", "--"); else HUD_VAL_(r, 0, "", "%d", h->low > 999 ? 999 : h->low); }
    if (want & FPSO_FT) { r = hud_put_(&out[n++], "FRAME", 0x5fe07a);   // mean and longest of the last second
        if (h->ft < 0) HUD_VAL_(r, 0, "ms", "--"); else { HUD_VAL_(r, 0, "ms", "%d.%d", h->ft / 10, h->ft % 10); HUD_VAL_(r, 1, "max", "%d.%d", h->ft_max / 10, h->ft_max % 10); } }
    if ((want & FPSO_GPU) && h->gpu >= 0) { r = hud_put_(&out[n++], "GPU", 0x4fc583); HUD_VAL_(r, 0, "%", "%d", h->gpu > 100 ? 100 : h->gpu); }
    if ((want & FPSO_CPU) && h->cpu >= 0) { r = hud_put_(&out[n++], "CPU", 0x4db4e6); HUD_VAL_(r, 0, "%", "%d", h->cpu > 100 ? 100 : h->cpu); }
    // red from where it is dangerously hot: the chip at 80 C (phones throttle hard in the high 80s), the battery at 45 C (Android's warnings and charging limits); under 20 minutes left
    if ((want & FPSO_SOC) && h->soc > -100 && h->soc < 1000) { r = hud_put_(&out[n++], "SOC", 0xd28fe0); HUD_VAL_(r, 0, HUD_DEG "C", "%d", h->soc); r->hot[0] = h->soc >= 80; }
    int bt = h->bat > -100 && h->bat < 1000;
    if ((want & FPSO_BAT) && (bt || h->bat_pct >= 0)) { r = hud_put_(&out[n++], "BAT", 0xff9d85); int k = 0;
        if (h->bat_pct >= 0) { HUD_VAL_(r, k, "%", "%d", h->bat_pct); r->hot[k++] = h->bat_pct <= 10; }
        if (bt) { HUD_VAL_(r, k, HUD_DEG "C", "%d", h->bat); r->hot[k] = h->bat >= 45; } }
    if ((want & FPSO_PWR) && h->mw != -1) { r = hud_put_(&out[n++], "PWR", 0xffc857); if (h->mw < 0) HUD_VAL_(r, 0, "", "CHG"); else { int d = (h->mw + 50) / 100; HUD_VAL_(r, 0, "W", "%d.%d", d / 10 > 99 ? 99 : d / 10, d % 10); } }
    if ((want & FPSO_TIME) && h->min != -1) { r = hud_put_(&out[n++], "TIME", 0xffc857); if (h->min < 0) HUD_VAL_(r, 0, "", "CHG");
        else { HUD_VAL_(r, 0, "h", "%d:%02d", h->min / 60 > 99 ? 99 : h->min / 60, h->min % 60); r->hot[0] = h->min < 20; } }
    if ((want & FPSO_EPF) && h->mw != -1) { r = hud_put_(&out[n++], "ENERGY", 0xffc857); if (h->mw < 0) HUD_VAL_(r, 0, "", "CHG"); else if (h->fps <= 0) HUD_VAL_(r, 0, "mJ", "--");
        else HUD_VAL_(r, 0, "mJ", "%d", h->mw / h->fps > 9999 ? 9999 : h->mw / h->fps); }   // a frame's: the draw over the frame rate
    if ((want & FPSO_DRV) && h->driver[0]) {   // "TURNIP 27.0.0": the name is the label
        const char *sp = strchr(h->driver, ' '); char nm[24]; snprintf(nm, sizeof nm, "%.*s", sp ? (int)(sp - h->driver) : 23, h->driver);
        r = hud_put_(&out[n++], nm, 0xaab4c4); r->small = 1; HUD_VAL_(r, 0, "", "%s", sp ? sp + 1 : ""); }
    return n;
}
// ---- the layout ----
typedef struct { hud_inst *q; int n, cap; const hud_font *f; } hud_list;
static inline hud_inst *hud_add_(hud_list *l) { static hud_inst spill; return l->n < l->cap ? &l->q[l->n++] : &spill; }
static inline void hud_box_(hud_list *l, float x0, float y0, float x1, float y1, float r, const uint8_t c[3], int a) {
    *hud_add_(l) = (hud_inst){x0, y0, x1, y1, 0, 0, 0, 0, {c[0], c[1], c[2], (uint8_t)a}, r};
}
static inline int hud_ch_(char c) { int i = (int)(uint8_t)c - 32; return i >= 0 && i < HUD_NCH ? i : '?' - 32; }
static inline int hud_len(const hud_font *f, const char *s, int k) { int w = 0; for (; *s; s++) w += (*s == ' ' ? f->adv['0' - 32] / 2 : f->adv[hud_ch_(*s)]) * k; return w; }
static inline float hud_text_(hud_list *l, const char *s, float x, float base, int k, const uint8_t c[3], int set) {   // k: screen pixels a texel, whole, so the letters stay sharp; returns where the text ends
    for (; *s; s++) {
        if (*s != ' ') { int id = set * HUD_NCH + hud_ch_(*s); float u = (float)(id % HUD_COLS * HUD_CW), v = (float)(id / HUD_COLS * HUD_CH), qx = x - (float)(HUD_ORG * k), qy = base - (float)(HUD_BASE * k);
            *hud_add_(l) = (hud_inst){qx, qy, qx + (float)(HUD_CW * k), qy + (float)(HUD_CH * k), u, v, u + HUD_CW, v + HUD_CH, {c[0], c[1], c[2], 255}, -1}; }
        char one[2] = {*s, 0}; x += (float)hud_len(l->f, one, k);
    }
    return x;
}
typedef struct { float box[4], graph[4]; int graph_line; } hud_place;   // box: everything drawn lies in it (x0, y0, x1, y1); graph: the frame-time line's area, x0 = x1 without one
// The rows as quads for a window of W x H pixels; returns their number, 0 when there is nothing to show. The frame-time line (hud_graph) goes on top, as it changes with every frame
static inline int hud_build(const hud_font *f, const hud_info *h, int opts, float W, float H, hud_inst *q, int cap, hud_place *pl) {
    static const uint8_t black[3] = {0, 0, 0}, dark[3] = {8, 10, 14}, white[3] = {255, 255, 255}, red[3] = {255, 84, 70}, dim[3] = {176, 184, 196};
    hud_row rows[HUD_ROWS]; int nr = hud_rows(h, opts, rows), gr = (fpso_rows(opts) & FPSO_GRAPH) != 0, line = fpso_layout(opts) == FPSO_LINE, ol = fpso_outline(opts);
    const uint8_t *ink = FPSO_RGB[fpso_colour(opts) < FPSO_COLOUR_N ? fpso_colour(opts) : 0];
    memset(pl, 0, sizeof *pl); if (!nr && !gr) return 0;
    int s = fpso_scale((int)fmaxf(1, roundf(H * 0.025f / PF_CAP)), fpso_size(opts)), s0 = s, us, pad, gap, lh, vw[2], uw[2], lw, bw, bh, gw, gh; float m = roundf(H * 0.015f);
    for (;; s--) {   // a size that does not fit the window goes down; one line that would need less than half its size is a table instead
        us = s > 1 ? (2 * s + 1) / 3 : 1; pad = 3 * s; gap = 4 * s; lh = 13 * s; gw = HUD_GRAPH_N * us; gh = (line ? 9 : 15) * s;
        if (!line) {   // columns: the labels, then two pairs of value and unit
            lw = vw[0] = vw[1] = uw[0] = uw[1] = 0; int text = 0;
            for (int i = 0; i < nr; i++) {
                int w = hud_len(f, rows[i].label, s); if (w > lw) lw = w;
                if (rows[i].small) { w = hud_len(f, rows[i].val[0], us); if (w > text) text = w; continue; }
                for (int c = 0; c < 2; c++) { w = hud_len(f, rows[i].val[c], s); if (w > vw[c]) vw[c] = w; w = hud_len(f, rows[i].unit[c], us); if (w > uw[c]) uw[c] = w; }
            }
            if (nr && vw[0] && vw[0] < 3 * f->adv['0' - 32] * s) vw[0] = 3 * f->adv['0' - 32] * s;   // (99 to 100 does not move the block)
            int cols = vw[0] + (uw[0] ? s + uw[0] : 0) + (vw[1] ? gap + vw[1] + (uw[1] ? s + uw[1] : 0) : 0);
            if (text > cols) cols = text;
            bw = nr ? lw + gap + cols : 0; if (gr && gw > bw) bw = gw;
            gw = bw; bw += 2 * pad; bh = 2 * pad + (nr ? nr * lh - 4 * s : 0) + (gr ? gh + (nr ? gap : 0) : 0);
        } else {   // one line: label, value, unit, the next after a thin rule
            bw = 2 * pad;
            for (int i = 0; i < nr; i++) {
                bw += (i ? 2 * gap : 0) + hud_len(f, rows[i].label, us) + 2 * s;
                for (int c = 0; c < 2; c++) if (rows[i].val[c][0]) bw += (c ? gap : 0) + hud_len(f, rows[i].val[c], rows[i].small ? us : s) + (rows[i].unit[c][0] ? s + hud_len(f, rows[i].unit[c], us) : 0);
            }
            if (gr) bw += gw + (nr ? 2 * gap : 0);
            bh = 2 * pad + 9 * s;
        }
        if ((float)bw + 2 * m <= W && (float)bh + 2 * m <= H) break;
        if (line && (s <= 1 || 2 * (s - 1) < s0)) { line = 0; s = s0 + 1; continue; }
        if (s <= 1) break;
    }
    int pos = fpso_pos(opts); float x0 = pos & 1 ? W - m - (float)bw : m, y0 = pos & 2 ? H - m - (float)bh : m; x0 = roundf(x0); y0 = roundf(y0);
    int o = ol >= FPSO_THIN ? ol - FPSO_NONE : 0; float ox = (float)(3 * s);   // (the letters' cells reach out of the box by the outline's room at most)
    pl->box[0] = fmaxf(0, x0 - ox); pl->box[1] = fmaxf(0, y0 - ox); pl->box[2] = fminf(W, x0 + (float)bw + ox); pl->box[3] = fminf(H, y0 + (float)bh + ox);
    hud_list l = {q, 0, cap, f};
    if (ol == FPSO_BOX) hud_box_(&l, x0, y0, x0 + (float)bw, y0 + (float)bh, (float)(3 * s), dark, 150);
    for (int pass = o ? 0 : 1; pass < 2; pass++) {   // the outlines under every letter
        int set = pass ? 0 : o; float x = x0 + (float)pad, base = y0 + (float)(pad + 9 * s);
        for (int i = 0; i < nr; i++) {
            const hud_row *r = &rows[i]; int vs = r->small ? us : s;
            hud_text_(&l, r->label, x, base, line ? us : s, pass ? r->rgb : black, set);
            float vx = line ? x + (float)(hud_len(f, r->label, us) + 2 * s) : x0 + (float)(pad + lw + gap);
            if (!line && r->small) vx = x0 + (float)(bw - pad - hud_len(f, r->val[0], us));   // a text ends at the block's edge
            for (int c = 0; c < 2; c++) {
                const uint8_t *ci = !pass ? black : r->hot[c] ? red : r->small ? dim : ink; int w = hud_len(f, r->val[c], vs);
                if (line) { if (!r->val[c][0]) continue; if (c) vx += (float)gap; vx = hud_text_(&l, r->val[c], vx, base, vs, ci, set); if (r->unit[c][0]) vx = hud_text_(&l, r->unit[c], vx + (float)s, base, us, pass ? dim : black, set); continue; }
                if (r->small) { if (!c) hud_text_(&l, r->val[0], vx, base, us, ci, set); continue; }
                hud_text_(&l, r->val[c], vx + (float)(vw[c] - w), base, s, ci, set);   // right-aligned: the figures stand under one another
                hud_text_(&l, r->unit[c], vx + (float)(vw[c] + s), base, us, pass ? dim : black, set);
                vx += (float)(vw[c] + (uw[c] ? s + uw[c] : 0) + gap);
            }
            if (!line) base += (float)lh;
            else { x = vx; if (pass && (i + 1 < nr || gr)) hud_box_(&l, x + (float)gap, y0 + (float)pad, x + (float)(gap + (s > 2 ? s / 2 : 1)), y0 + (float)(bh - pad), 0, white, 60); x += (float)(2 * gap); }
        }
    }
    if (gr) {
        pl->graph[0] = x0 + (float)(line ? bw - pad - gw : pad); pl->graph[1] = y0 + (float)(bh - pad - gh); pl->graph[2] = pl->graph[0] + (float)gw; pl->graph[3] = pl->graph[1] + (float)gh;
        pl->graph_line = s > 2 ? s - 1 : s;
        if (ol != FPSO_BOX) hud_box_(&l, pl->graph[0] - (float)s, pl->graph[1] - (float)s, pl->graph[2] + (float)s, pl->graph[3] + (float)s, (float)s, dark, 150);   // (without the block: a backdrop for the line alone)
    }
    return l.n;
}
// The frame-time line: ms[0..n) the intervals, newest first, drawn at the right end; target: the frame time the game is held to, a faint rule at 2/5 of the height.
// Green up to 1.15 x the target, amber up to 1.6 x, red above
static inline int hud_graph(const hud_place *pl, const float *ms, int n, float target, hud_inst *q, int cap) {
    static const uint8_t col[3][3] = {{70, 235, 110}, {255, 200, 60}, {255, 84, 70}}, grey[3] = {200, 208, 220};
    float x1 = pl->graph[2], y1 = pl->graph[3], h = y1 - pl->graph[1], t = (float)pl->graph_line, sw = (x1 - pl->graph[0]) / HUD_GRAPH_N; hud_list l = {q, 0, cap, NULL};
    if (x1 <= pl->graph[0]) return 0;
    if (!(target >= 4 && target <= 100)) target = 16.667f;
    float ty = roundf(y1 - h * 0.4f); hud_box_(&l, pl->graph[0], ty, x1, ty + 1, 0, grey, 70);
    if (n > HUD_GRAPH_N) n = HUD_GRAPH_N;
    float prev = 0;
    for (int i = 0; i < n; i++) {
        float v = fminf(ms[i] / target * 0.4f, 1), y = roundf(y1 - t - v * (h - t)); if (!i) prev = y;
        hud_box_(&l, roundf(x1 - (float)(i + 1) * sw), fminf(y, prev), roundf(x1 - (float)i * sw), fmaxf(y, prev) + t, 0, col[ms[i] <= target * 1.15f ? 0 : ms[i] <= target * 1.6f ? 1 : 2], 240); prev = y;
    }
    return l.n;
}
static inline int hud_low_fps(const float *ms, int n) {   // the 1 % low: the frame rate of the slowest hundredth of the last n frames; -1 with under 100
    float top[16]; int k = n / 100, c = 0; if (k < 1) return -1; if (k > 16) k = 16;
    for (int i = 0; i < n; i++) {
        if (c == k && ms[i] <= top[k - 1]) continue;
        int j = c < k ? c++ : k - 1; for (; j > 0 && top[j - 1] < ms[i]; j--) top[j] = top[j - 1];
        top[j] = ms[i];
    }
    float sum = 0; for (int i = 0; i < k; i++) sum += top[i];
    return sum > 0 ? (int)(1000.0f * (float)k / sum + 0.5f) : -1;
}
