// The performance overlay's contents and layout (the pause menu's FPS tab), made as MangoHud makes it: its font (Unispace Bold), its colours, a label and up to three values a row with
// small raised units, a frame-time line, and levels of detail (overlay_layout.h FPSO_*) instead of a switch a row.
// It turns the readings (hud_info) and the player's options (fpso_*) into one list of quads (hud_inst), which the backend draws with a single instanced draw.
// Nothing of a game, a graphics API or Android in here: every port has it, a new reading is a field of hud_info and a line in hud_rows, and tests/test_hud.py runs it on the computer.
#pragma once
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "overlay_layout.h"
// ---- the glyph atlas (hud_font.bin, made by dm/tools/make_hud_font.py): printable ASCII and the degree sign (written \x7f in the strings below), a cell each, as a signed distance field:
// one atlas for every size, and the outline comes from the same texels (shaders/hud.frag). Every letter is as wide as the next, so a changing number does not jitter ----
#define HUD_DEG "\x7f"
enum { HUD_NCH = 96, HUD_COLS = 16, HUD_CW = 33, HUD_CH = 52, HUD_SPREAD = 6, HUD_LINE = 40, HUD_ADV256 = 5214,   // the file's header, which hud_font_ok compares
       HUD_AW = HUD_COLS * HUD_CW, HUD_AH = HUD_CH * (HUD_NCH / HUD_COLS), HUD_HEAD = 16 };
static inline int hud_font_ok(const uint8_t *b, size_t n) {
    return n == HUD_HEAD + (size_t)HUD_AW * HUD_AH && !memcmp(b, "HUDF", 4) && b[4] == HUD_COLS && b[5] == HUD_NCH / HUD_COLS && b[6] == HUD_CW && b[7] == HUD_CH && b[8] == HUD_SPREAD && b[9] == HUD_LINE && (b[10] | b[11] << 8) == HUD_ADV256;
}
// ---- one quad: a letter (r < 0: u0 .. v1 in the atlas's texels, grown by -1 - r screen pixels every way: the outline) or a solid rectangle with corners of radius r.
// The vertex attributes of shaders/hud.vert ----
typedef struct { float x0, y0, x1, y1, u0, v0, u1, v1; uint8_t rgba[4]; float r; } hud_inst;
enum { HUD_MAX = 1200, HUD_GRAPH_N = 200 };   // quads at most (a list that would need more is cut off); the graph's intervals
// ---- the readings. Not known: -1, a temperature -1000; its value is then left out, and its row when nothing of it is known (the frame rate's shows dashes). mw, min: -2 while charging ----
typedef struct { int fps, target, avg, low, low01;   // frames a second: the last half second's, the rate the game is held to, the mean and the slowest hundredth and thousandth of the last 1,023 frames
                 int ft_min, ft_max;                 // the graph's shortest and longest frame time, tenths of a ms
                 int gpu, cpu, thread;               // the game's load, percent: the time the GPU works on its frames; of all cores together; its busiest thread's share of one core
                 int gpu_t, cpu_t, bat_t, gpu_mhz, cpu_mhz;
                 int ram, swap, pmem;                // MB: the device's memory in use, swapped out, the game's own
                 int bat_pct, mw, min, w, h, scale, dw, dh, hz, throttle;   // the picture's size and its 3D resolution in percent; the window's size; the display's rate; Android's thermal status, 0 to 6
                 char driver[64]; } hud_info;
enum { HC_TEXT, HC_WHITE, HC_GPU, HC_CPU, HC_RAM, HC_BAT, HC_FPS, HC_SEP, HC_GOOD, HC_MID, HC_BAD, HC_BLACK, HC_N };   // MangoHud's colours; HC_TEXT: the values, in the player's
static const uint8_t HUD_RGB[HC_N][3] = {{255, 255, 255}, {255, 255, 255}, {0x2e, 0x97, 0x62}, {0x2e, 0x97, 0xcb}, {0xc2, 0x66, 0x93}, {0xff, 0x90, 0x78}, {0xeb, 0x5b, 0x5b}, {0xad, 0x64, 0xc1}, {0x39, 0xf9, 0x00}, {0xfd, 0xfd, 0x09}, {0xff, 0x46, 0x3c}, {0, 0, 0}};
typedef struct { char t[12], u[4]; uint8_t c, big; } hud_val;   // a value, its unit, its colour; big: the unit in the letters' own size (% and degrees)
typedef struct { char label[24], text[48]; uint8_t c, small, n; hud_val v[3]; } hud_row;   // small: one line of small letters, the label on the left and text on the right
enum { HUD_ROWS = 18 };
static inline hud_row *hud_put_(hud_row *r, const char *label, int c) { memset(r, 0, sizeof *r); snprintf(r->label, sizeof r->label, "%s", label); r->c = (uint8_t)c; return r; }
#define HUD_VAL_(r, i, col, unit, ...) do { hud_val *v_ = &(r)->v[i]; snprintf(v_->t, sizeof v_->t, __VA_ARGS__); snprintf(v_->u, sizeof v_->u, "%s", unit); v_->c = (uint8_t)(col); \
    v_->big = v_->u[0] == '%' || v_->u[0] == HUD_DEG[0]; if ((r)->n < (i) + 1) (r)->n = (uint8_t)((i) + 1); } while (0)
#define HUD_SMALL_(r, name, ...) do { hud_row *s_ = hud_put_(r, name, HC_WHITE); s_->small = 1; snprintf(s_->text, sizeof s_->text, __VA_ARGS__); } while (0)
static inline int hud_cap_(int v, int hi) { return v > hi ? hi : v; }
static inline int hud_temp_(int t) { return t > -100 && t < 1000; }
static inline void hud_gib_(hud_row *r, int i, int mb) { int d = (int)((int64_t)hud_cap_(mb, 1000000) * 10 / 1024); HUD_VAL_(r, i, HC_TEXT, "GiB", "%d.%d", d / 10, d % 10); }
static inline int hud_battery_(const hud_info *h, int level, hud_row *out) {
    int n = 0, full = level == FPSO_L_FULL, line = level == FPSO_L_LINE; hud_row *r;
    if (h->bat_pct >= 0 || h->mw != -1) { r = hud_put_(&out[n++], "BATT", HC_BAT); int k = 1;
        if (h->bat_pct >= 0) HUD_VAL_(r, 0, h->bat_pct <= 10 ? HC_BAD : HC_TEXT, "%", "%d", h->bat_pct);
        if (full && hud_temp_(h->bat_t)) { HUD_VAL_(r, k, h->bat_t >= 45 ? HC_BAD : HC_TEXT, HUD_DEG "C", "%d", h->bat_t); k++; }
        if (h->mw == -2) HUD_VAL_(r, k, HC_TEXT, "", "CHG"); else if (h->mw >= 0) { int d = hud_cap_((h->mw + 50) / 100, 999); HUD_VAL_(r, k, HC_TEXT, "W", "%d.%d", d / 10, d % 10); }
        if (line && h->min >= 0) HUD_VAL_(r, 2, h->min < 20 ? HC_BAD : HC_TEXT, "h", "%d:%02d", hud_cap_(h->min / 60, 99), h->min % 60); }
    if (!line && h->min >= 0) { HUD_SMALL_(&out[n], "Remaining Time", "%02d:%02d", hud_cap_(h->min / 60, 99), h->min % 60); if (h->min < 20) out[n].c = HC_BAD; n++; }
    return n;
}
static inline void hud_fps_(const hud_info *h, int level, hud_row *out) {
    hud_row *r = hud_put_(out, "FPS", HC_FPS);
    if (h->fps < 0) HUD_VAL_(r, 0, HC_TEXT, "", "--");
    else {   // green while the game holds its rate, yellow from a twentieth under it, red from a fifth
        int t = h->target > 0 ? h->target : h->fps; HUD_VAL_(r, 0, h->fps * 20 >= t * 19 ? HC_GOOD : h->fps * 5 >= t * 4 ? HC_MID : HC_BAD, "", "%d", hud_cap_(h->fps, 999));
        if (h->fps > 0 && level != FPSO_L_LINE) { int d = 10000 / h->fps; HUD_VAL_(r, 1, HC_TEXT, "ms", "%d.%d", hud_cap_(d / 10, 999), d % 10); } }
}
static inline int hud_rows(const hud_info *h, int level, hud_row *out) {   // the rows of a level, in MangoHud's order
    static const char *const THROTTLE[7] = {"none", "light", "moderate", "severe", "critical", "emergency", "shutdown"};
    int n = 0, full = level == FPSO_L_FULL, mid = full || level == FPSO_L_MEDIUM, line = level == FPSO_L_LINE; hud_row *r;
    // too hot is red: the chip from 80 C (phones throttle hard in the high 80s), the battery from 45 C (Android's warnings and charging limits)
    if (mid || line) {
        if (h->gpu >= 0 || hud_temp_(h->gpu_t) || (full && h->gpu_mhz > 0)) { r = hud_put_(&out[n++], "GPU", HC_GPU);
            if (h->gpu >= 0) HUD_VAL_(r, 0, HC_TEXT, "%", "%d", hud_cap_(h->gpu, 100));
            if (hud_temp_(h->gpu_t)) HUD_VAL_(r, 1, h->gpu_t >= 80 ? HC_BAD : HC_TEXT, HUD_DEG "C", "%d", h->gpu_t);
            if (full && h->gpu_mhz > 0) HUD_VAL_(r, 2, HC_TEXT, "MHz", "%d", hud_cap_(h->gpu_mhz, 9999)); }
        if (h->cpu >= 0 || hud_temp_(h->cpu_t) || (full && h->cpu_mhz > 0)) { r = hud_put_(&out[n++], "CPU", HC_CPU);
            if (h->cpu >= 0) HUD_VAL_(r, 0, HC_TEXT, "%", "%d", hud_cap_(h->cpu, 100));
            if (hud_temp_(h->cpu_t)) HUD_VAL_(r, 1, h->cpu_t >= 80 ? HC_BAD : HC_TEXT, HUD_DEG "C", "%d", h->cpu_t);
            if (full && h->cpu_mhz > 0) HUD_VAL_(r, 2, HC_TEXT, "MHz", "%d", hud_cap_(h->cpu_mhz, 9999)); }
        if (h->ram >= 0) { r = hud_put_(&out[n++], "RAM", HC_RAM); hud_gib_(r, 0, h->ram); if (full && h->swap > 0) hud_gib_(r, 1, h->swap); }
        if (full && h->pmem >= 0) { r = hud_put_(&out[n++], "PMEM", HC_RAM); hud_gib_(r, 0, h->pmem); }
    }
    if (level <= FPSO_L_COMPACT) hud_fps_(h, level, &out[n++]);   // the frame rate first where it is what the overlay is for, last otherwise, as in MangoHud
    if (level == FPSO_L_FPS) return n;
    n += hud_battery_(h, level, &out[n]);
    if (mid || line) hud_fps_(h, level, &out[n++]);
    if (full) {
        const int m[3] = {h->avg, h->low, h->low01}; static const char *const mn[3] = {"AVG", "1%", "0.1%"};
        for (int i = 0; i < 3; i++) if (m[i] >= 0) { r = hud_put_(&out[n++], mn[i], HC_FPS); HUD_VAL_(r, 0, HC_TEXT, "FPS", "%d", hud_cap_(m[i], 999)); }
        if (h->thread >= 0) { HUD_SMALL_(&out[n], "Busiest thread", "%d%%", hud_cap_(h->thread, 100)); n++; }
        if (h->mw >= 0 && h->fps > 0) { HUD_SMALL_(&out[n], "Energy per frame", "%d mJ", hud_cap_(h->mw / h->fps, 99999)); n++; }   // the draw over the frame rate
        if (h->w > 0) { if (h->scale > 0 && h->scale < 100) HUD_SMALL_(&out[n], "Resolution", "%dx%d, 3D %d%%", h->w, h->h, h->scale); else HUD_SMALL_(&out[n], "Resolution", "%dx%d", h->w, h->h); n++; }
        if (h->dw > 0) { if (h->hz > 0) HUD_SMALL_(&out[n], "Display", "%dx%d, %d Hz", h->dw, h->dh, h->hz); else HUD_SMALL_(&out[n], "Display", "%dx%d", h->dw, h->dh); n++; }
        if (h->driver[0]) { HUD_SMALL_(&out[n], "Driver", "%.28s", h->driver); n++; }
        if (h->throttle >= 0 && h->throttle < 7) { HUD_SMALL_(&out[n], "Throttling", "%s", THROTTLE[h->throttle]); if (h->throttle > 1) out[n].c = HC_BAD; n++; }
    }
    return n;
}
// ---- the layout ----
typedef struct { hud_inst *q; int n, cap; } hud_list;
static inline hud_inst *hud_add_(hud_list *l) { static hud_inst spill; return l->n < l->cap ? &l->q[l->n++] : &spill; }
static inline void hud_box_(hud_list *l, float x0, float y0, float x1, float y1, const uint8_t c[3], int a) { *hud_add_(l) = (hud_inst){x0, y0, x1, y1, 0, 0, 0, 0, {c[0], c[1], c[2], (uint8_t)a}, 0}; }
static inline int hud_ch_(char c) { int i = (int)(uint8_t)c - 32; return i >= 0 && i < HUD_NCH ? i : '?' - 32; }
static inline float hud_adv(float fs) { return fs * HUD_ADV256 / 256.0f / HUD_LINE; }   // a letter's width for a line fs pixels high
static inline float hud_len(const char *s, float fs) { return (float)strlen(s) * hud_adv(fs); }
static inline float hud_text_(hud_list *l, const char *s, float x, float y, float fs, const uint8_t c[3], float grow) {   // y: the line's top; returns where the text ends
    float k = fs / HUD_LINE, a = hud_adv(fs); y = roundf(y);
    for (; *s; s++, x += a) if (*s != ' ') {
        int id = hud_ch_(*s); float u = (float)(id % HUD_COLS * HUD_CW), v = (float)(id / HUD_COLS * HUD_CH), qx = roundf(x) - HUD_SPREAD * k, qy = y - HUD_SPREAD * k;
        *hud_add_(l) = (hud_inst){qx, qy, qx + HUD_CW * k, qy + HUD_CH * k, u, v, u + HUD_CW, v + HUD_CH, {c[0], c[1], c[2], 255}, -1 - grow};
    }
    return x;
}
typedef struct { float box[4], graph[4]; int graph_line; } hud_place;   // box: everything drawn lies in it (x0, y0, x1, y1); graph: the frame-time line's area, x0 = x1 without one
static inline float hud_unit_(hud_list *l, const hud_val *v, float x, float y, float fs, const uint8_t ink[3], const uint8_t black[3], int pass, float grow) {   // a small unit stands at the line's top, as in MangoHud
    return v->u[0] ? hud_text_(l, v->u, x + 1, y, v->big ? fs : fs * 0.55f, pass ? (v->big ? ink : HUD_RGB[HC_WHITE]) : black, v->big ? grow : grow * 0.7f) : x;
}
// The rows as quads for a window of W x H pixels; returns their number, 0 when there is nothing to show. The frame-time line (hud_graph) goes on top, as it changes with every frame
static inline int hud_build(const hud_info *h, int opts, float W, float H, hud_inst *q, int cap, hud_place *pl) {
    int level = fpso_level(opts), line = level == FPSO_L_LINE, only = level == FPSO_L_FPS, gr = line || level == FPSO_L_MEDIUM || level == FPSO_L_FULL, cols = level == FPSO_L_FULL ? 4 : 3, ol = fpso_outline(opts), pos = fpso_pos(opts);
    memset(pl, 0, sizeof *pl); if (level <= FPSO_OFF || level >= FPSO_LEVEL_N) return 0;
    hud_row rows[HUD_ROWS]; int nr = hud_rows(h, level, rows); const uint8_t *text = FPSO_RGB[fpso_colour(opts) < FPSO_COLOUR_N ? fpso_colour(opts) : 0], *black = HUD_RGB[HC_BLACK];
    static const uint8_t back[3] = {2, 2, 2}; static const float size[FPSO_SIZE_N] = {0.72f, 1, 1.25f, 1.6f};
    // MangoHud's letters are 24 pixels high; a handheld's 1080 rows are a few inches, so a normal line is 1/30 of the window's height. A size that does not fit the window goes down
    float fs = roundf(fmaxf(12, H / 30 * size[fpso_size(opts) & 3])), m = roundf(H * 0.009f), a, pad, lh, bw, bh, gh;
    for (;; fs -= 1) {
        a = hud_adv(fs); pad = roundf(fs * 0.25f); lh = roundf(fs * 0.96f);
        if (only) { bw = 2 * pad + 3 * a; bh = 2 * pad + lh; }
        else if (line) {   // label, values and units, a rule before the next
            bh = roundf(fs * 1.18f); bw = 2 * pad + 6 * fs;
            for (int i = 0; i < nr; i++) { bw += hud_len(rows[i].label, fs) + fs * 1.05f; for (int c = 0; c < rows[i].n; c++) if (rows[i].v[c].t[0]) bw += fmaxf(2 * a, hud_len(rows[i].v[c].t, fs)) + (rows[i].v[c].u[0] ? 1 + hud_len(rows[i].v[c].u, rows[i].v[c].big ? fs : fs * 0.55f) : 0) + fs * 0.35f; }
        } else {
            bw = 2 * pad + roundf((float)cols * 6.9f * a); bh = 2 * pad; for (int i = 0; i < nr; i++) bh += rows[i].small ? roundf(lh * 0.62f) : lh;
            if (gr) bh += roundf(fs * 0.7f) + roundf(fs * 1.5f);
        }
        if (fs <= 8 || (bw + 2 * m <= W && bh + 2 * m <= H)) break;
    }
    gh = roundf(line ? fs * 0.9f : fs * 1.5f);
    float x0 = pos & 1 ? W - m - bw : m, y0 = pos & 2 ? H - m - bh : m, tx; tx = x0 = roundf(x0); y0 = roundf(y0);
    if (line) { x0 = 0; y0 = pos & 2 ? H - bh : 0; }   // the bar goes from edge to edge
    float x1 = line ? W : roundf(x0 + bw), y1 = y0 + bh, grow = ol == FPSO_NONE ? 0 : fminf(fs * 0.08f, fmaxf(1, fs * (ol == FPSO_BOX || ol == FPSO_MEDIUM ? 0.05f : ol == FPSO_THIN ? 0.03f : 0.08f)));   // (small letters take 0.7 of it: their field reaches HUD_SPREAD / HUD_LINE * 0.55 of a line)
    pl->box[0] = fmaxf(0, x0 - pad); pl->box[1] = fmaxf(0, y0 - pad); pl->box[2] = fminf(W, x1 + pad); pl->box[3] = fminf(H, y1 + pad);
    hud_list l = {q, 0, cap};
    if (ol == FPSO_BOX) hud_box_(&l, x0, y0, x1, y1, back, 128);
    float gx = 0;
    for (int pass = grow > 0 ? 0 : 1; pass < 2; pass++) {   // the outlines under every letter
        float y = line ? y0 + roundf(fs * 0.09f) : y0 + pad, x = tx + pad, g = pass ? 0 : grow;
#define HUD_INK_(c) (!pass ? black : (c) == HC_TEXT ? text : HUD_RGB[c])
        if (only) { const hud_val *v = &rows[0].v[0]; hud_text_(&l, v->t, x + 3 * a - hud_len(v->t, fs), y, fs, HUD_INK_(v->c), g); continue; }
        for (int i = 0; i < nr; i++) {
            const hud_row *r = &rows[i];
            if (line) {
                x = hud_text_(&l, r->label, x, y, fs, HUD_INK_(r->c), g) + fs * 0.35f;
                for (int c = 0; c < r->n; c++) if (r->v[c].t[0]) { x += fmaxf(0, 2 * a - hud_len(r->v[c].t, fs)); x = hud_text_(&l, r->v[c].t, x, y, fs, HUD_INK_(r->v[c].c), g); x = hud_unit_(&l, &r->v[c], x, y, fs, HUD_INK_(r->v[c].c), black, pass, g) + fs * 0.35f; }
                if (pass) hud_box_(&l, roundf(x), y0 + roundf(fs * 0.2f), roundf(x) + fmaxf(1, roundf(fs / 18)), y1 - roundf(fs * 0.2f), HUD_RGB[HC_SEP], 255);
                x += fs * 0.35f; gx = x; continue;
            }
            if (r->small) {
                hud_text_(&l, r->label, x, y, fs * 0.55f, pass ? HUD_RGB[HC_WHITE] : black, g * 0.7f); hud_text_(&l, r->text, x1 - pad - hud_len(r->text, fs * 0.55f), y, fs * 0.55f, HUD_INK_(r->c), g * 0.7f); y += roundf(lh * 0.62f); continue; }
            hud_text_(&l, r->label, x, y, fs, HUD_INK_(r->c), g);
            for (int c = 0; c < r->n; c++) if (r->v[c].t[0]) {   // right-aligned in four letters: the figures stand under one another
                float ve = x + (float)(c + 1) * 6.9f * a + 4 * a; hud_text_(&l, r->v[c].t, ve - hud_len(r->v[c].t, fs), y, fs, HUD_INK_(r->v[c].c), g); hud_unit_(&l, &r->v[c], ve, y, fs, HUD_INK_(r->v[c].c), black, pass, g); }
            y += lh;
        }
        if (gr && !line) { char t[48]; float s = fs * 0.55f, gy = y + roundf(fs * 0.05f); hud_text_(&l, "Frametime", x, gy, s, HUD_INK_(HC_FPS), g * 0.7f);
            if (h->ft_min >= 0) { snprintf(t, sizeof t, "min: %d.%dms, max: %d.%dms", hud_cap_(h->ft_min / 10, 999), h->ft_min % 10, hud_cap_(h->ft_max / 10, 999), h->ft_max % 10); hud_text_(&l, t, x1 - pad - hud_len(t, s), gy, s, pass ? HUD_RGB[HC_WHITE] : black, g * 0.7f); } }
#undef HUD_INK_
    }
    if (gr) {
        pl->graph[0] = roundf(line ? gx : x0 + pad); pl->graph[2] = roundf(line ? gx + 6 * fs : x1 - pad); pl->graph[3] = line ? y1 - roundf(fs * 0.1f) : y1 - pad; pl->graph[1] = pl->graph[3] - gh; pl->graph_line = (int)fmaxf(2, roundf(fs / 14));
    }
    return l.n;
}
// The frame-time line: ms[0..n) the intervals, newest first, drawn at the right end; the area is 0 to 50 ms high, as MangoHud's
static inline int hud_graph(const hud_place *pl, const float *ms, int n, hud_inst *q, int cap) {
    float x1 = pl->graph[2], y1 = pl->graph[3], h = y1 - pl->graph[1], t = (float)pl->graph_line, sw = (x1 - pl->graph[0]) / HUD_GRAPH_N, prev = 0; hud_list l = {q, 0, cap};
    if (x1 <= pl->graph[0]) return 0;
    if (n > HUD_GRAPH_N) n = HUD_GRAPH_N;
    for (int i = 0; i < n; i++) {
        float y = roundf(y1 - t - fminf(ms[i] / 50, 1) * (h - t)); if (!i) prev = y;
        hud_box_(&l, x1 - (float)(i + 1) * sw, fminf(y, prev), x1 - (float)i * sw, fmaxf(y, prev) + t, HUD_RGB[HC_GOOD], 255); prev = y;
    }
    return l.n;
}
static inline int hud_low_fps(const float *ms, int n, int part) {   // the frame rate of the slowest part-th of the last n frames (100: the 1 % low); -1 with fewer frames than that
    float top[16]; int k = n / part, c = 0; if (k < 1) return -1; if (k > 16) k = 16;
    for (int i = 0; i < n; i++) {
        if (c == k && ms[i] <= top[k - 1]) continue;
        int j = c < k ? c++ : k - 1; for (; j > 0 && top[j - 1] < ms[i]; j--) top[j] = top[j - 1];
        top[j] = ms[i];
    }
    float sum = 0; for (int i = 0; i < k; i++) sum += top[i];
    return sum > 0 ? (int)(1000.0f * (float)k / sum + 0.5f) : -1;
}
