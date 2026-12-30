// Android port: what the app draws over the game and takes touches for: the menu button, the pause menu, the text entry's keyboard and the performance overlay's options, shared by
// the touch handling (front_android.c) and the drawing (gfx_vk_present.c). There is no on-screen gamepad: a controller plays, and every touch that is not on the menu button is the
// game's own touch screen
#pragma once
#include <math.h>
#include <stdlib.h>
#include "dm_input.h"
// The overlay's UI language (implemented in front_android.c: DM_UI_LANG=zh|en, else device locale).
int dm_ui_zh(void);
#define TR(en, zh) (dm_ui_zh() ? (zh) : (en))
int dm_overlay_dpi(void);   // the display's density, 0 = unknown
// Display (the pause menu's Game tab, settings.txt display=; issue #750): how the game's picture takes the window:
// Fit, the default, shows all of it at its aspect with black bars; Fill covers the area at its aspect and cuts what runs past; Stretch covers the area, the picture
// pulled to the area's shape. The aspect is the frame's own, or DM_PRESENT_ASPECT's when a mod makes the game draw a wider scene into its 16:9 frame (porter --aspect)
enum { OV_FIT, OV_FILL, OV_STRETCH, OV_DISPLAY_N };
int dm_overlay_display(void);   // front_android.c: OV_FIT, OV_FILL or OV_STRETCH
// The picture's place for a source rectangle cw x ch at aspect ar (0: cw / ch) in an aw x ah area: pic the whole picture (x, y, w, h; Fill's runs past the area),
// dst its part inside the area, src the part of the source rectangle (from its top left, as shown) that dst shows. Fit's sizes truncate as the present pass always did
static inline void ov_fit(int mode, double ar, int cw, int ch, int aw, int ah, int pic[4], int dst[4], int src[4]) {
    if (cw < 1) cw = 1;
    if (ch < 1) ch = 1;
    double pw = ar > 0 ? ch * ar : cw, sx, sy;   // pw: the picture's width at the frame's height
    if (mode == OV_STRETCH) { sx = (double)aw / cw; sy = (double)ah / ch; }
    else { double s = mode == OV_FILL ? fmax(aw / pw, (double)ah / ch) : fmin(aw / pw, (double)ah / ch); sx = ar > 0 ? s * pw / cw : s; sy = s; }   // (s itself without an aspect: no rounding moves Fit)
    int fw = (int)(cw * sx), fh = (int)(ch * sy);
    if (fw < 1) fw = 1;
    if (fh < 1) fh = 1;
    int fx = (aw - fw) / 2, fy = (ah - fh) / 2;
    int x0 = fx < 0 ? 0 : fx, y0 = fy < 0 ? 0 : fy, x1 = fx + fw > aw ? aw : fx + fw, y1 = fy + fh > ah ? ah : fy + fh;
    int s0 = (int)lround((double)(x0 - fx) * cw / fw), s1 = (int)lround((double)(x1 - fx) * cw / fw);
    int t0 = (int)lround((double)(y0 - fy) * ch / fh), t1 = (int)lround((double)(y1 - fy) * ch / fh);
    if (s0 > cw - 1) s0 = cw - 1;
    if (t0 > ch - 1) t0 = ch - 1;
    if (s1 <= s0) s1 = s0 + 1;
    if (t1 <= t0) t1 = t0 + 1;
    pic[0] = fx; pic[1] = fy; pic[2] = fw; pic[3] = fh;
    dst[0] = x0; dst[1] = y0; dst[2] = x1 > x0 ? x1 - x0 : 1; dst[3] = y1 > y0 ? y1 - y0 : 1;
    src[0] = s0; src[1] = t0; src[2] = s1 - s0; src[3] = t1 - t0;
}
// ---- the menu button (env.txt DM_MENU_BUTTON=0 leaves it out): pauses the game and opens the menu. At the top middle, or where the player dragged it ----
#define OV_PHONE_ASPECT 1.9f   // a window at least this wide for its height is a phone's (20:9 is 2.2, a 16:10 tablet 1.6): its button is larger, for the smaller screen
#define OV_MENU_ALPHA 0.70f
#define OV_FLASH_NS 180000000ll   // the pressed button's flash fades to its held glow in this time
#define OV_DRAG_SLOP 0.02f   // a press that moves this far (of the window's height) drags the button instead of opening the menu
#define OV_REACH_MIN 0.045f  // the button takes touches at least this far from its centre (of the window's height)
#define OV_SCALE_MAX 1.45f
float dm_overlay_scale(void);   // front_android.c: 1, or more (to OV_SCALE_MAX) on a small screen, where the window's height would make the button and the menu too small to hit
int dm_menu_btn_place(float *x, float *y);   // front_android.c: 1 and the button's centre as fractions of the window when the player moved it (settings.txt menu_x=, menu_y=)
int64_t dm_menu_btn_pressed(void);           // front_android.c: CLOCK_MONOTONIC ns of the press, 0 = not held
static inline int ov_phone(float W, float H) { return H > 0 && W / H >= OV_PHONE_ASPECT; }
static inline void ov_menu_btn(float W, float H, float b[4]) {   // its centre x, y and half its width and height, in window pixels
    int phone = ov_phone(W, H); float s = dm_overlay_scale(), x, y;
    b[2] = (phone ? 0.1553f : 0.1f) * H * s / 2; b[3] = (phone ? 0.0874f : 0.0579f) * H * s / 2;
    if (dm_menu_btn_place(&x, &y)) { b[0] = x * W; b[1] = y * H; } else { b[0] = W / 2; b[1] = (phone ? 0.0485f : 0.0368f) * H * s; }
}
static inline float ov_drag_pos(float p, float half, float extent) { float lo = fminf(half, extent / 2); return fminf(fmaxf(p, lo), extent - lo); }   // a dragged centre on one axis, the button kept whole on the screen
// the signed distance from (dx, dy), an offset from a rounded box's centre, to its edge (negative inside); hw, hh: half its width and height, rad: its corners
static inline float ov_box_sdf(float dx, float dy, float hw, float hh, float rad) {
    float qx = fabsf(dx) - hw + rad, qy = fabsf(dy) - hh + rad, px = qx > 0 ? qx : 0, py = qy > 0 ? qy : 0;
    return sqrtf(px * px + py * py) + fminf(fmaxf(qx, qy), 0) - rad;
}
static inline float ov_pill_sdf(const float b[4], float dx, float dy) { return ov_box_sdf(dx, dy, b[2], b[3], fminf(b[2], b[3])); }
static inline int ov_menu_btn_hit(float x, float y, float W, float H) {   // whether a touch at (x, y) is the button's: on it, or a little beside it
    float b[4]; ov_menu_btn(W, H, b); float m = fminf(b[2], b[3]);
    return ov_pill_sdf(b, x - b[0], y - b[1]) < fmaxf(m * 0.25f, OV_REACH_MIN * H * dm_overlay_scale() - m);
}

// ---- the performance overlay's options (settings.txt fps, fps_level, fps_pos, fps_colour, fps_outline, fps_size, fps_update), packed in one int for the backend (dm_fps_opts) ----
enum { FPSO_OFF, FPSO_L_FPS, FPSO_L_COMPACT, FPSO_L_LINE, FPSO_L_MEDIUM, FPSO_L_FULL, FPSO_LEVEL_N };   // fps_level: how much it shows (hud.h hud_rows), as MangoHud's presets; FPSO_OFF is fps=0, which keeps the level chosen
static const char *const FPSO_LEVEL_NAMES_EN[FPSO_LEVEL_N] = {"Off", "FPS only", "Compact", "One line", "Medium", "Full"};
static const char *const FPSO_LEVEL_NAMES_ZH[FPSO_LEVEL_N] = {"关", "仅帧率", "精简", "单行", "中等", "全部"};
#define FPSO_LEVEL_NAMES (dm_ui_zh() ? FPSO_LEVEL_NAMES_ZH : FPSO_LEVEL_NAMES_EN)
enum { FPSO_TL, FPSO_TR, FPSO_BL, FPSO_BR, FPSO_POS_N };   // fps_pos: the corner (top left, top right, bottom left, bottom right)
enum { FPSO_WHITE, FPSO_YELLOW, FPSO_GREEN, FPSO_CYAN, FPSO_MAGENTA, FPSO_COLOUR_N };   // fps_colour: the values (one too hot stays red, the frame rate goes by how the game holds its rate)
enum { FPSO_BOX, FPSO_NONE, FPSO_THIN, FPSO_MEDIUM, FPSO_THICK, FPSO_OUTLINE_N };   // fps_outline: MangoHud's look, a dark block and a black outline round each letter; nothing; the outline alone, thin to thick
enum { FPSO_SMALL, FPSO_NORMAL, FPSO_LARGE, FPSO_XL, FPSO_SIZE_N };   // fps_size: 0.72, 1, 1.25 and 1.6 of a line of 1/30 of the window's height (hud.h hud_build)
static const char *const FPSO_POS_NAMES_EN[FPSO_POS_N] = {"Top left", "Top right", "Bottom left", "Bottom right"};
static const char *const FPSO_POS_NAMES_ZH[FPSO_POS_N] = {"左上", "右上", "左下", "右下"};
#define FPSO_POS_NAMES (dm_ui_zh() ? FPSO_POS_NAMES_ZH : FPSO_POS_NAMES_EN)
static const char *const FPSO_COLOUR_NAMES_EN[FPSO_COLOUR_N] = {"White", "Yellow", "Green", "Cyan", "Magenta"};
static const char *const FPSO_COLOUR_NAMES_ZH[FPSO_COLOUR_N] = {"白色", "黄色", "绿色", "青色", "洋红"};
#define FPSO_COLOUR_NAMES (dm_ui_zh() ? FPSO_COLOUR_NAMES_ZH : FPSO_COLOUR_NAMES_EN)
static const char *const FPSO_OUTLINE_NAMES_EN[FPSO_OUTLINE_N] = {"Box", "None", "Thin", "Medium", "Thick"};
static const char *const FPSO_OUTLINE_NAMES_ZH[FPSO_OUTLINE_N] = {"黑底", "无", "细边", "中边", "粗边"};
#define FPSO_OUTLINE_NAMES (dm_ui_zh() ? FPSO_OUTLINE_NAMES_ZH : FPSO_OUTLINE_NAMES_EN)
static const char *const FPSO_SIZE_NAMES_EN[FPSO_SIZE_N] = {"Small", "Normal", "Large", "Extra large"};
static const char *const FPSO_SIZE_NAMES_ZH[FPSO_SIZE_N] = {"小", "标准", "大", "特大"};
#define FPSO_SIZE_NAMES (dm_ui_zh() ? FPSO_SIZE_NAMES_ZH : FPSO_SIZE_NAMES_EN)
// fps_update: how often the figures change, in ms. The frame rate, the frame times and the loads are taken over that span; 1 ms is each picture shown, as nothing can change in between.
// The battery's draw is a mean over it, of 2 s at least; what Android and the kernel are asked for (draw, temperatures, memory, clocks) is read every 0.5 to 2 s (front_android.c temp_watch)
enum { FPSO_UPD_N = 8, FPSO_UPD_DEF = 3 };
static const int FPSO_UPD_MS[FPSO_UPD_N] = {1, 100, 250, 500, 1000, 2000, 5000, 10000};
static const char *const FPSO_UPD_NAMES[FPSO_UPD_N] = {"1 ms", "100 ms", "250 ms", "500 ms", "1 s", "2 s", "5 s", "10 s"};
static const uint8_t FPSO_RGB[FPSO_COLOUR_N][3] = {{255, 255, 255}, {255, 220, 0}, {64, 255, 96}, {0, 230, 255}, {255, 64, 255}};
// (packed: the level in bits 0..2, the corner 8..9, the colour 10..12, the outline 13..15, the size 16..17, the update interval 18..20 as steps from the default, so that a pack without one has the default)
#define FPSO_PACK(level, pos, colour, outline, size) ((level) | (pos) << 8 | (colour) << 10 | (outline) << 13 | (size) << 16)
#define FPSO_DEFAULT FPSO_PACK(FPSO_OFF, FPSO_TL, FPSO_WHITE, FPSO_BOX, FPSO_NORMAL)
static inline int fpso_level(int o) { return o & 7; }
static inline int fpso_pos(int o) { return o >> 8 & 3; }
static inline int fpso_colour(int o) { return o >> 10 & 7; }
static inline int fpso_outline(int o) { return o >> 13 & 7; }
static inline int fpso_size(int o) { return o >> 16 & 3; }
static inline int fpso_upd(int o) { return ((o >> 18 & 7) + FPSO_UPD_DEF) % FPSO_UPD_N; }
static inline int fpso_with_upd(int o, int u) { return (o & ~(7 << 18)) | ((u - FPSO_UPD_DEF + FPSO_UPD_N) % FPSO_UPD_N) << 18; }
static inline int fpso_pack(int level, int pos, int colour, int outline, int size) { return FPSO_PACK(level, pos, colour, outline, size); }
// ---- the pause menu: a panel in the middle of the window: a row of tabs, the open tab's rows, and Resume. Everything is placed in a panel rectangle p
// (x, y, width, height: the window's for touches, the raster's for drawing), so the touches and the drawing agree ----
enum { OVM_RUMBLE, OVM_FPS, OVM_SR, OVM_SHARP, OVM_MODE, OVM_EXPORT, OVM_IMPORT, OVM_PAD, OVM_MENU_BTN, OVM_AUDIO,
       OVM_POS, OVM_COLOUR, OVM_OUTLINE, OVM_SIZE, OVM_UPDATE, OVM_EXTERNAL_SIZE, OVM_DISPLAY, OVM_RATE, OVM_RES, OVM_PW_OUTPUT, OVM_PW_BUFFERS, OVM_PW_WAITS, OVM_PW_CORES, OVM_PW_PIPES, OVM_PW_TEX, OVM_DELETE, OVM_SYNC, OVM_ZFG, OVM_RESUME, OVM_TAB, OVM_N };   // OVM_TAB: the tabs' row;
            // OVM_DISPLAY: Fit, Fill or Stretch (ov_fit above);
            // OVM_FPS: how much the performance overlay shows, off included; OVM_POS .. OVM_UPDATE: its corner, colour, outline, size and how often it changes, one value on with each press (fpso_step below);
            // OVM_MODE: handheld (performance) or docked (resolution); OVM_EXPORT, OVM_IMPORT, OVM_DELETE: the save manager (saves_android.c); OVM_SYNC: its sync folder (save_sync_android.c);
            // OVM_SR: Super resolution (the present pass upscales the game's picture into a larger window); OVM_SHARP: its Sharpness slider (0 to 100 percent by 25);
            // OVM_ZFG: Zero FG, a generated picture between two of the game's (gfx_vk_zfg.inc);
            // OVM_RATE: 30 or 60 fps, where the profile offers both (DM_FPS_CHOICE; hle_fpslock.c takes it at the next present);
            // OVM_RES: the 3D resolution, the share of the game's own size its scene is drawn at (DM_VK_RES_SCALE; gfx_vk_exec_res_scale.inc takes it at the next submission);
            // OVM_PW_*: the Power tab's switches (front_android.c POWER: DM_VK_PRESENT_DRAW, DM_VK_DISCARD, DM_SVC_SPIN, DM_GUEST_CPUS, DM_VK_ASYNC_PIPE, DM_VK_TEX_SOFT), each on when it saves;
            // OVM_PW_TEX counts from the next start of the game;
            // OVM_PAD: a controller's face buttons by their position or by their label (front_android.c pad_labels);
            // OVM_MENU_BTN: the on-screen menu button shown or auto-hidden in play (front_android.c dm_menu_btn_autohide)
enum { OVM_T_PAD, OVM_T_GAME, OVM_T_POWER, OVM_T_SAVES, OVM_T_FPS, OVM_TABS };   // the tabs, by what a player looks for (at most 8: three bits of dm_menu_state)
#define OVM_PER_TAB 13   // (a tab's logical row capacity; the panel keeps OVM_VISIBLE body rows and scrolls; at most 13: the highlighted row + 1 has four bits of dm_menu_state)
static const int OVM_TAB_ITEMS[OVM_TABS][OVM_PER_TAB] = {
    [OVM_T_PAD]   = {OVM_MENU_BTN, OVM_RUMBLE, OVM_PAD, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1},
    [OVM_T_GAME]  = {OVM_RATE, OVM_MODE, OVM_RES, OVM_SR, OVM_SHARP, OVM_ZFG, OVM_DISPLAY, OVM_EXTERNAL_SIZE, OVM_AUDIO, -1, -1, -1, -1},
    [OVM_T_POWER] = {OVM_PW_OUTPUT, OVM_PW_BUFFERS, OVM_PW_WAITS, OVM_PW_CORES, OVM_PW_PIPES, OVM_PW_TEX, -1, -1, -1, -1, -1, -1, -1},
    [OVM_T_SAVES] = {OVM_EXPORT, OVM_IMPORT, OVM_DELETE, OVM_SYNC, -1, -1, -1, -1, -1, -1, -1, -1, -1},
    [OVM_T_FPS]   = {OVM_FPS, OVM_UPDATE, OVM_POS, OVM_SIZE, OVM_COLOUR, OVM_OUTLINE, -1, -1, -1, -1, -1, -1, -1}};
static const char *const OVM_TAB_NAMES_EN[OVM_TABS] = {"Pad", "Game", "Power", "Saves", "FPS"};   // (short: five share the panel's width)
static const char *const OVM_TAB_NAMES_ZH[OVM_TABS] = {"手柄", "游戏", "省电", "存档", "计数"};
#define OVM_TAB_NAMES (dm_ui_zh() ? OVM_TAB_NAMES_ZH : OVM_TAB_NAMES_EN)
#define OVM_ROWS (OVM_PER_TAB + 2)   // logical row capacity: tabs, body actions, Resume
#define OVM_VISIBLE 5              // fixed-size body viewport; extra items scroll instead of shrinking all text
#define OVM_VIEW_ROWS (OVM_VISIBLE + 2)
#define OVM_SCROLL_UNITS 1024      // fixed-point rows for continuous dragging, with no row snapping
int dm_menu_scroll_position(void);
static inline float ov_menu_scroll_rows(int position) { return (float)position / OVM_SCROLL_UNITS; }
static inline uint64_t ov_menu_raster_key(int state, int position) { return state < 0 ? UINT64_MAX : (uint64_t)(uint32_t)state << 32 | (uint32_t)position; }
static inline int fpso_step(int o, int item, int by) {   // the options after a press on a menu item: its next value (by 1) or the one before (by -1), and round
    int v = fpso_level(o), p = fpso_pos(o), c = fpso_colour(o), l = fpso_outline(o), z = fpso_size(o), u = fpso_upd(o);
    switch (item) {
    case OVM_FPS: v = (v + by + FPSO_LEVEL_N) % FPSO_LEVEL_N; break;
    case OVM_POS: p = (p + by + FPSO_POS_N) % FPSO_POS_N; break;
    case OVM_COLOUR: c = (c + by + FPSO_COLOUR_N) % FPSO_COLOUR_N; break;
    case OVM_OUTLINE: l = (l + by + FPSO_OUTLINE_N) % FPSO_OUTLINE_N; break;
    case OVM_SIZE: z = (z + by + FPSO_SIZE_N) % FPSO_SIZE_N; break;
    case OVM_UPDATE: u = (u + by + FPSO_UPD_N) % FPSO_UPD_N; break;
    default: break;
    }
    return fpso_with_upd(fpso_pack(v, p, c, l, z), u);
}
int dm_menu_external_size_available(void);
int dm_menu_audio_available(void);
int dm_menu_btn_available(void);
int dm_menu_mode_available(void);   // (front_android.c: 0 when the profile pins the operation mode, DM_OPMODE_LOCK)
int dm_menu_rate_available(void);   // (front_android.c: 1 when the profile offers 30 and 60 fps, DM_FPS_CHOICE)
int dm_menu_res_available(void);    // (front_android.c: 1 when the game draws through NVN, which the 3D resolution and the Power tab's Skip unused buffers need)
int dm_menu_zfg_available(void);    // (gfx_vk_zfg.inc: 1 when the device can draw Zero FG's pictures)
#define OV_RES_N 8
static const int OV_RES_PCT[OV_RES_N] = {100, 85, 75, 67, 60, 50, 45, 40};   // the 3D resolution's steps, percent (settings.txt render_scale=); 67 of a 1080p game is 720p
static inline int ov_menu_item(int tab, int row) {
    int item = row == 0 ? OVM_TAB : row == OVM_ROWS - 1 ? OVM_RESUME : row > 0 && row < OVM_ROWS - 1 && tab >= 0 && tab < OVM_TABS ? OVM_TAB_ITEMS[tab][row - 1] : -1;
    if (item == OVM_EXTERNAL_SIZE && !dm_menu_external_size_available()) return -1;
    if (item == OVM_AUDIO && !dm_menu_audio_available()) return -1;
    if (item == OVM_MENU_BTN && !dm_menu_btn_available()) return -1;
    if (item == OVM_MODE && !dm_menu_mode_available()) return -1;
    if (item == OVM_RATE && !dm_menu_rate_available()) return -1;
    if (item == OVM_RES && !dm_menu_res_available()) return -1;
    if (item == OVM_ZFG && !dm_menu_zfg_available()) return -1;
    if (item == OVM_PW_BUFFERS) return -1;   // (DM_VK_DISCARD: not in this core)
    return item;
}
#define OV_MENU_ROW 0.115f   // row height, of the window's height
#define OV_MENU_W 0.95f      // panel width, of the window's height
#define OV_MENU_PAD 0.03f
// what the menu shows (-1 = closed): bit 1 rumble is on, bit 2 docked, bit 3 the frame rate shown, bits 4..7 the highlighted row + 1
// (0 = none), bits 8, 19 and 27 the open tab's three bits (ov_menu_tab_bits),
// bits 13..15 the sharpness in 25 percent steps, bit 23 the super resolution is on, bits 20..22 the last export's outcome (OVX_*), bits 24..26 a count of
// exports (its name changes with each), bit 28 the face buttons by label, bits 29..30 a count of the counter options' changes (dm_fps_opts: the panel shows
// them); bit 31 is never set (a negative state reads as "no menu", which is how a closed one is named). Bit 16: the text entry's panel instead (its edit
// count below); bit 18: the save picker (OVS_ST)
#define OVT_ST 0x10000   // the mode bits of dm_menu_state, one each: OVT_ST the text entry, OVS_ST the save picker (tests/test_menu_bits.py)
static inline int ov_menu_tab_bits(int tab) { return (tab & 1) << 8 | (tab >> 1 & 1) << 19 | (tab >> 2 & 1) << 27; }
static inline int ov_menu_tab_of(int st) { return (st >> 8 & 1) | (st >> 19 & 1) << 1 | (st >> 27 & 1) << 2; }
int dm_menu_state(void);
enum { OVX_IDLE, OVX_BUSY, OVX_DONE, OVX_NOSAVE, OVX_FAILED };   // Export save: the button; under way; the outcome's note; the game has not saved yet; failed
int dm_save_note(char *out, int cap);   // front_android.c: the outcome (OVX_*) and the last export's note, or why it failed
static inline float ov_menu_scale(void) { float s = dm_overlay_scale(), fit = 0.92f / (OVM_VIEW_ROWS * OV_MENU_ROW + 2 * OV_MENU_PAD); return s < fit ? s : fit; }
static inline void ov_menu_rect(float W, float H, float r[4]) {   // x, y, width, height in window pixels
    float s = ov_menu_scale(), pw = OV_MENU_W * H * s, ph = (OVM_VIEW_ROWS * OV_MENU_ROW + 2 * OV_MENU_PAD) * H * s;
    if (pw > W * 0.96f) pw = W * 0.96f;
    r[0] = (W - pw) / 2; r[1] = (H - ph) / 2; r[2] = pw; r[3] = ph;
}
static inline void ov_menu_rowrect(const float p[4], float slot, float r[4]) {
    float u = p[3] / (OVM_VIEW_ROWS * OV_MENU_ROW + 2 * OV_MENU_PAD);
    r[0] = p[0] + OV_MENU_PAD * u; r[1] = p[1] + (OV_MENU_PAD + slot * OV_MENU_ROW) * u; r[2] = p[2] - 2 * OV_MENU_PAD * u; r[3] = OV_MENU_ROW * u;
}
static inline int ov_menu_row_at(float x, float y, float W, float H) {   // the row under (x, y): 0..OVM_VIEW_ROWS-1, -1 the panel elsewhere, -2 outside it
    float r[4]; ov_menu_rect(W, H, r);
    if (x < r[0] || x >= r[0] + r[2] || y < r[1] || y >= r[1] + r[3]) return -2;
    float q[4]; ov_menu_rowrect(r, 0, q); int i = (int)floorf((y - q[1]) / q[3]);
    return i >= 0 && i < OVM_VIEW_ROWS ? i : -1;
}
static inline int ov_menu_body_count(int tab) {
    int n = 0; for (int row = 1; row < OVM_ROWS - 1; row++) n += ov_menu_item(tab, row) >= 0; return n;
}
static inline int ov_menu_scroll_limit(int tab) { int n = ov_menu_body_count(tab) - OVM_VISIBLE; return n > 0 ? n : 0; }
static inline int ov_menu_body_row(int tab, int index) {
    int n = 0; for (int row = 1; row < OVM_ROWS - 1; row++) if (ov_menu_item(tab, row) >= 0 && n++ == index) return row;
    return -1;
}
static inline int ov_menu_body_index(int tab, int row) {
    int n = 0; for (int r = 1; r < OVM_ROWS - 1; r++) if (ov_menu_item(tab, r) >= 0) { if (r == row) return n; n++; }
    return -1;
}
static inline float ov_menu_scroll_slot(int tab, float offset, int row) {
    return row == 0 ? 0 : row == OVM_ROWS - 1 ? OVM_VIEW_ROWS - 1 : 1 + ov_menu_body_index(tab, row) - offset;
}
static inline int ov_menu_scroll_rowrect(const float p[4], int tab, float offset, int row, float r[4]) {
    if (ov_menu_item(tab, row) < 0) return 0;
    float slot = ov_menu_scroll_slot(tab, offset, row); ov_menu_rowrect(p, slot, r);
    return row == 0 || row == OVM_ROWS - 1 || (slot + 1 > 1 && slot < OVM_VIEW_ROWS - 1);
}
static inline int ov_menu_scroll_row_at(float x, float y, float W, float H, int tab, float offset) {
    float p[4], r[4]; ov_menu_rect(W, H, p);
    if (x < p[0] || x >= p[0] + p[2] || y < p[1] || y >= p[1] + p[3]) return -2;
    ov_menu_rowrect(p, 0, r); float slot = (y - r[1]) / r[3];
    if (slot < 0 || slot >= OVM_VIEW_ROWS) return -1;
    if (slot < 1) return 0;
    if (slot >= OVM_VIEW_ROWS - 1) return OVM_ROWS - 1;
    return ov_menu_body_row(tab, (int)floorf(slot - 1 + offset));
}
static inline float ov_menu_scroll_reveal(int tab, float offset, int row) {
    int n = 0; for (int r = 1; r < OVM_ROWS - 1; r++) if (ov_menu_item(tab, r) >= 0) {
        if (r == row) { if (n < offset) offset = n; else if (n + 1 > offset + OVM_VISIBLE) offset = n - OVM_VISIBLE + 1; break; } n++;
    }
    int limit = ov_menu_scroll_limit(tab); return offset < 0 ? 0 : offset > limit ? limit : offset;
}
static inline int ov_menu_scroll_drag(int tab, int start, float delta_rows) {
    int value = start + (int)lroundf(delta_rows * OVM_SCROLL_UNITS), limit = ov_menu_scroll_limit(tab) * OVM_SCROLL_UNITS;
    return value < 0 ? 0 : value > limit ? limit : value;
}
static inline int ov_menu_tab_at(float x, const float p[4]) { float r[4]; ov_menu_rowrect(p, 0, r); int t = (int)((x - r[0]) / (r[2] / OVM_TABS)); return t < 0 ? 0 : t >= OVM_TABS ? OVM_TABS - 1 : t; }
// the Sharpness slider's track in its row (x, y of its left end's centre line, width): the right part of the row, room for the value after it
static inline void ov_menu_track(const float p[4], float row, float t[3]) { float r[4]; ov_menu_rowrect(p, row, r); t[0] = r[0] + r[2] * 0.40f; t[1] = r[1] + r[3] / 2; t[2] = r[2] * 0.44f; }
static inline int ov_menu_track_pct(float x, const float p[4], float row) {   // the percent of the track's width, 0..100, under a finger at x
    float t[3]; ov_menu_track(p, row, t); float f = (x - t[0]) / t[2]; f = f < 0 ? 0 : f > 1 ? 1 : f;
    return (int)lroundf(f * 100.0f);
}

// ---- the save panel (front_android.c, from the menu's Import save and Delete save): the pause menu's panel and rows, with what front_android.c puts in each row: the file chosen in
// Android's file picker and the confirmation, or why it is no save; the backups in saves/ newest first, OVM_VIEW_ROWS - 2 to a page (left and right page); then the
// note that the game closes. dm_menu_state: bit 18, bits 4..7 the highlighted row + 1, bits 20..27 the panel's edit count (a page, a confirmation) ----
#define OVS_ST 0x40000
enum { OVS_EMPTY, OVS_TITLE, OVS_ITEM, OVS_NOTE, OVS_BUTTON, OVS_BACK };   // a row: nothing; the title (left) and the page (right); a save (its name, its size);
typedef struct { int style; char left[80], right[40]; } ov_srow;            // a line of text; a button (the import); Back or Cancel, centred as Resume is
int dm_save_rows(ov_srow rows[OVM_VIEW_ROWS]);   // front_android.c: the picker's rows, 0 when it is not open
int dm_menu_btn_autohide(void);                  // front_android.c: 1 when the menu button auto-hides in play
float dm_menu_btn_fade(int64_t now);             // front_android.c: 0..1 visibility multiplier for the menu button in play

// ---- the text entry's keyboard (front_android.c front_text_input, drawn by gfx_vk_present.c ov_text_panel), in the pause menu's panel rectangle ----
// Four rows of ten character keys and a row of four wide ones; p is the panel's rectangle (x, y, width, height: the window's for touches, the raster's for drawing).
// The panel: the title (its top 13%), the text field (to 28%), the keys (to 90%), the key hints
#define OVK_N 44
static const char *const OVK_ROWS[4] = {"1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm-._"};
enum { OVK_SHIFT = 40, OVK_SPACE, OVK_DEL, OVK_OK };
static inline void ov_kb_key(int i, const float p[4], float r[4]) {   // key i's rectangle, a small gap inside its cell
    float pad = p[2] * 0.03f, w = p[2] - 2 * pad, top = p[1] + p[3] * 0.30f, kh = p[3] * 0.60f / 5;
    if (i < 40) { float kw = w / 10; r[0] = p[0] + pad + (i % 10) * kw; r[1] = top + (i / 10) * kh; r[2] = kw; r[3] = kh; }
    else { static const float x0[4] = {0, 0.2f, 0.65f, 0.8f}, ww[4] = {0.2f, 0.45f, 0.15f, 0.2f}; r[0] = p[0] + pad + x0[i - 40] * w; r[1] = top + 4 * kh; r[2] = ww[i - 40] * w; r[3] = kh; }
    float g = kh * 0.06f; r[0] += g; r[1] += g; r[2] -= 2 * g; r[3] -= 2 * g;
}
static inline int ov_kb_at(float x, float y, const float p[4]) {   // the key under (x, y), -1 none
    for (int i = 0; i < OVK_N; i++) { float r[4]; ov_kb_key(i, p, r); if (x >= r[0] && x < r[0] + r[2] && y >= r[1] && y < r[1] + r[3]) return i; }
    return -1;
}
static inline int ov_kb_char(int i, int shift) {   // a character key's character (0 for the wide keys)
    if (i < 0 || i >= 40) return 0;
    int c = OVK_ROWS[i / 10][i % 10]; return shift && c >= 'a' && c <= 'z' ? c - 32 : c;
}
static inline int ov_kb_move(int i, int dx, int dy) {   // the d-pad's move from key i (rows wrap; the wide row maps to the columns above it)
    if (i < 0) return 0;
    static const int wide_col[4] = {0, 4, 7, 9};   // the column each wide key sits under
    int col = i < 40 ? i % 10 : wide_col[i - 40], row = i < 40 ? i / 10 : 4;
    if (dy) { row = (row + dy + 5) % 5; if (row == 4) return col < 2 ? OVK_SHIFT : col < 6 ? OVK_SPACE : col < 8 ? OVK_DEL : OVK_OK; return row * 10 + col; }
    if (row == 4) return 40 + (i - 40 + dx + 4) % 4;
    return row * 10 + (col + dx + 10) % 10;
}
