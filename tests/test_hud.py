"""The performance overlay's contents and layout (nxnative/dm/android/hud.h), run on the computer: the letters, the levels, the boxes, the frame-time line and the lows."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from porter.upstream import android_profile

DM = Path(__file__).resolve().parents[1] / 'nxnative/dm'
FONT = DM / 'android/hud_font.bin'

STUBS = r'''
#include <assert.h>
#include <stdlib.h>
#include "hud.h"
int dm_ui_zh(void) { return 0; }
int dm_menu_external_size_available(void) { return 0; }
int dm_menu_audio_available(void) { return 0; }
int dm_menu_mode_available(void) { return 1; }
int dm_menu_rate_available(void) { return 0; }
int dm_menu_res_available(void) { return 0; }
int dm_menu_btn_available(void) { return 1; }
float dm_overlay_scale(void) { return 1; }
int dm_overlay_custom(int l, int c, float *x, float *y, float *s) { (void)l; (void)c; (void)x; (void)y; *s = 1; return 0; }
static size_t loaded;
static uint8_t *load(const char *p) { FILE *f = fopen(p, "rb"); assert(f); fseek(f, 0, SEEK_END); long n = ftell(f); rewind(f); uint8_t *b = malloc((size_t)n); assert(b && fread(b, 1, (size_t)n, f) == (size_t)n); fclose(f); loaded = (size_t)n; return b; }
'''


class Hud(unittest.TestCase):
    def test_rows_layout_and_graph(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc: self.skipTest('a C compiler is needed for the overlay check')
        harness = STUBS + r'''
static hud_row R[HUD_ROWS]; static hud_inst Q[HUD_MAX];
static int has(int n, const char *label) { for (int i = 0; i < n; i++) if (!strcmp(R[i].label, label)) return i; return -1; }
static int opt(int level) { return fpso_pack(level, FPSO_TL, FPSO_WHITE, FPSO_BOX, FPSO_NORMAL); }
int main(int argc, char **argv) {
    assert(argc == 2); uint8_t *bin = load(argv[1]), *px = bin + HUD_HEAD; assert(hud_font_ok(bin, loaded) && !hud_font_ok(bin, loaded - 1));
    // every letter has a shape, and its field ends inside its cell (the next cell's does not show at its edge)
    for (int i = 1; i < HUD_NCH; i++) {
        int in = 0; for (int y = 0; y < HUD_CH; y++) for (int x = 0; x < HUD_CW; x++) { int v = px[(i / HUD_COLS * HUD_CH + y) * HUD_AW + i % HUD_COLS * HUD_CW + x]; in += v > 128; if (!x || !y || x == HUD_CW - 1 || y == HUD_CH - 1) assert(v < 40); }
        assert(in > 5);
    }
    // the levels: each shows what the one before does and more (the line: the medium one's values in a row)
    const hud_info h = {.fps = 30, .target = 30, .avg = 30, .low = 28, .low01 = 24, .ft_min = 327, .ft_max = 410, .cpu = 24, .gpu = 61, .thread = 72, .gpu_t = 58, .cpu_t = 55, .bat_t = 36, .gpu_mhz = 401, .cpu_mhz = 1785, .ram = 7987, .swap = 410, .pmem = 3994,
                        .bat_pct = 76, .mw = 4210, .min = 347, .w = 1920, .h = 1080, .scale = 75, .dw = 1920, .dh = 1080, .hz = 60, .throttle = 0, .driver = "TURNIP 27.0.0"};
    assert(hud_rows(&h, FPSO_L_FPS, R) == 1 && !strcmp(R[0].v[0].t, "30") && R[0].v[0].c == HC_GOOD);
    assert(hud_rows(&h, FPSO_L_COMPACT, R) == 3 && !strcmp(R[0].label, "FPS") && !strcmp(R[0].v[1].t, "33.3") && !strcmp(R[1].label, "BATT") && !strcmp(R[1].v[0].t, "76") && !strcmp(R[1].v[1].t, "4.2") && !strcmp(R[1].v[1].u, "W")
           && !strcmp(R[2].label, "Remaining Time") && !strcmp(R[2].text, "05:47") && R[2].small);
    int n = hud_rows(&h, FPSO_L_LINE, R); assert(n == 5 && !strcmp(R[has(n, "BATT")].v[2].t, "5:47") && has(n, "Remaining Time") < 0 && has(n, "FPS") == 4);
    n = hud_rows(&h, FPSO_L_MEDIUM, R); assert(n == 6 && !strcmp(R[0].label, "GPU") && !strcmp(R[0].v[1].t, "58") && R[0].n == 2 && !strcmp(R[has(n, "RAM")].v[0].t, "7.7") && has(n, "FPS") == 5 && has(n, "AVG") < 0);
    n = hud_rows(&h, FPSO_L_FULL, R); assert(n <= HUD_ROWS && !strcmp(R[0].v[2].t, "401") && !strcmp(R[has(n, "CPU")].v[2].t, "1785") && !strcmp(R[has(n, "0.1%")].v[0].t, "24") && !strcmp(R[has(n, "Energy per frame")].text, "140 mJ")
           && !strcmp(R[has(n, "Resolution")].text, "1920x1080, 3D 75%") && !strcmp(R[has(n, "Display")].text, "1920x1080, 60 Hz") && !strcmp(R[has(n, "Throttling")].text, "none") && !strcmp(R[has(n, "Busiest thread")].text, "72%"));
    // the frame rate's colour goes by the rate the game is held to
    hud_info x = h; x.fps = 28; hud_rows(&x, FPSO_L_FPS, R); assert(R[0].v[0].c == HC_MID); x.fps = 23; hud_rows(&x, FPSO_L_FPS, R); assert(R[0].v[0].c == HC_BAD); x.target = 60; x.fps = 58; hud_rows(&x, FPSO_L_FPS, R); assert(R[0].v[0].c == HC_GOOD);
    // hot readings, a nearly empty battery, charging, and readings the device does not give
    x = h; x.gpu_t = 80; x.bat_t = 45; x.min = 19; n = hud_rows(&x, FPSO_L_FULL, R); assert(R[0].v[1].c == HC_BAD && R[has(n, "BATT")].v[1].c == HC_BAD && R[has(n, "Remaining Time")].c == HC_BAD);
    x.mw = x.min = -2; n = hud_rows(&x, FPSO_L_COMPACT, R); assert(n == 2 && !strcmp(R[1].v[1].t, "CHG"));
    const hud_info none = {.fps = -1, .avg = -1, .low = -1, .low01 = -1, .ft_min = -1, .ft_max = -1, .cpu = -1, .gpu = -1, .thread = -1, .gpu_t = -1000, .cpu_t = -1000, .bat_t = -1000, .gpu_mhz = -1, .cpu_mhz = -1, .ram = -1, .swap = -1, .pmem = -1, .bat_pct = -1, .mw = -1, .min = -1, .throttle = -1};
    for (int l = FPSO_L_FPS; l < FPSO_LEVEL_N; l++) assert(hud_rows(&none, l, R) == 1 && !strcmp(R[0].v[0].t, "--"));
    // every option in every window: the quads stay in the window and in the box, which is all the pass touches, and the list is not cut off
    static const float win[][2] = {{1920, 1080}, {1240, 1080}, {3168, 1440}, {1280, 720}, {854, 480}, {1080, 1920}}; hud_place p;
    const hud_info big = {.fps = 999, .target = 60, .avg = 999, .low = 999, .low01 = 999, .ft_min = 9999, .ft_max = 19999, .cpu = 100, .gpu = 100, .thread = 100, .gpu_t = 100, .cpu_t = 100, .bat_t = 60, .gpu_mhz = 9999, .cpu_mhz = 9999, .ram = 24000, .swap = 24000, .pmem = 24000,
                          .bat_pct = 100, .mw = 99900, .min = 5999, .w = 3840, .h = 2160, .scale = 60, .dw = 3168, .dh = 1440, .hz = 165, .throttle = 5, .driver = "TURNIP 27.0.0 and a long name of a driver"};
    for (unsigned w = 0; w < sizeof win / sizeof *win; w++) for (int l = FPSO_L_FPS; l < FPSO_LEVEL_N; l++)
        for (int pos = 0; pos < 4; pos++) for (int ol = 0; ol < FPSO_OUTLINE_N; ol++) for (int z = 0; z < FPSO_SIZE_N; z++) {
            int m = hud_build(&big, fpso_pack(l, pos, 0, ol, z), win[w][0], win[w][1], Q, HUD_MAX, &p); assert(m > 0 && m < HUD_MAX);
            assert(p.box[0] >= 0 && p.box[1] >= 0 && p.box[2] <= win[w][0] && p.box[3] <= win[w][1]);
            for (int i = 0; i < m; i++) { float in = Q[i].r >= 0 ? 0 : (HUD_SPREAD) * (Q[i].x1 - Q[i].x0) / HUD_CW + Q[i].r + 1;   // a letter: its line, grown by the outline
                assert(Q[i].x0 + in >= p.box[0] - 1 && Q[i].y0 + in >= p.box[1] - 1 && Q[i].x1 - in <= p.box[2] + 2 && Q[i].y1 - in <= p.box[3] + 1); if (Q[i].r < 0) assert(-1 - Q[i].r <= HUD_SPREAD * (Q[i].x1 - Q[i].x0) / HUD_CW + 0.01f); }
            assert((p.graph[2] > p.graph[0]) == (l >= FPSO_L_LINE) && p.graph[0] >= 0 && p.graph[2] <= win[w][0]);
        }
    assert(hud_build(&h, opt(FPSO_OFF), 1920, 1080, Q, HUD_MAX, &p) == 0);
    // the frame-time line: a piece a frame, all in its area; a longer frame stands higher
    float ms[HUD_GRAPH_N]; for (int i = 0; i < HUD_GRAPH_N; i++) ms[i] = i == 5 ? 90 : 33.3f;
    hud_build(&h, opt(FPSO_L_MEDIUM), 1920, 1080, Q, HUD_MAX, &p); n = hud_graph(&p, ms, HUD_GRAPH_N, Q, HUD_GRAPH_N); assert(n == HUD_GRAPH_N);
    for (int i = 0; i < n; i++) assert(Q[i].x0 >= p.graph[0] - 0.01f && Q[i].x1 <= p.graph[2] && Q[i].y0 >= p.graph[1] && Q[i].y1 <= p.graph[3] && Q[i].y1 > Q[i].y0);
    assert(Q[5].y0 < Q[3].y0);
    // the 1 % and 0.1 % lows: the slowest hundredth and thousandth, wherever they are in the list
    static float l[1000]; for (int i = 0; i < 1000; i++) l[i] = 20; assert(hud_low_fps(l, 1000, 100) == 50 && hud_low_fps(l, 99, 100) == -1 && hud_low_fps(l, 999, 1000) == -1);
    for (int i = 0; i < 10; i++) l[i * 97] = 100; assert(hud_low_fps(l, 1000, 100) == 10 && hud_low_fps(l, 1000, 1000) == 10); l[0] = 20; assert(hud_low_fps(l, 1000, 100) == 11);
    free(bin); return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='nx2a_hud_') as tmp:
            tmp = Path(tmp); (tmp / 'android_profile.h').write_text(android_profile.header(None), encoding='utf-8')
            c, exe = tmp / 'check.c', tmp / 'check'; c.write_text(harness, encoding='utf-8')
            r = subprocess.run([cc, '-std=gnu11', '-O1', '-Wall', '-Wextra', '-Werror', f'-I{tmp}', f'-I{DM / "android"}', f'-I{DM / "host"}', str(c), '-lm', '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            r = subprocess.run([str(exe), str(FONT)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_one_draw_and_no_idle_wait(self):
        hud = (DM / 'android/gfx_vk_hud.inc').read_text(encoding='utf-8')
        self.assertEqual(hud.count('vkCmdDraw('), 1)
        self.assertNotIn('vkDeviceWaitIdle(', hud)


if __name__ == '__main__':
    unittest.main()
