"""The performance overlay's contents and layout (nxnative/dm/android/hud.h), run on the computer: the glyphs, the rows, the boxes, the frame-time line and the 1 % low."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from porter.upstream import android_profile

DM = Path(__file__).resolve().parents[1] / 'nxnative/dm'
FONT = DM / 'third_party/fusion-pixel-font/fusion-pixel-12px-proportional-zh_tw.nxpf'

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
static uint8_t *load(const char *p) { FILE *f = fopen(p, "rb"); assert(f); fseek(f, 0, SEEK_END); long n = ftell(f); rewind(f); uint8_t *b = malloc((size_t)n); assert(b && fread(b, 1, (size_t)n, f) == (size_t)n); fclose(f); return b; }
'''


class Hud(unittest.TestCase):
    def test_rows_layout_and_graph(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc: self.skipTest('a C compiler is needed for the overlay check')
        harness = STUBS + r'''
static int bx0, by0, bx1, by1, dots;
static void bound(void *u, int x, int y) { (void)u; if (x < bx0) bx0 = x; if (y < by0) by0 = y; if (x > bx1) bx1 = x; if (y > by1) by1 = y; dots++; }
static hud_row R[HUD_ROWS]; static hud_inst Q[HUD_MAX];
int main(int argc, char **argv) {
    assert(argc == 2); uint8_t *pack = load(argv[1]); hud_font f, g; uint8_t *px = malloc((size_t)HUD_AW * HUD_AH); assert(px);
    hud_atlas(pack, px, &f); hud_atlas(pack, NULL, &g); assert(!memcmp(&f, &g, sizeof f));
    // every glyph has a shape and fits its cell, the widest outline included
    for (int i = 1; i < HUD_NCH; i++) {
        char s[3] = {(char)(32 + i), 0, 0}; if (i == HUD_NCH - 1) { s[0] = (char)0xC2; s[1] = (char)0xB0; }
        bx0 = by0 = 99; bx1 = by1 = -99; dots = 0; pf_draw(pack, s, 0, 0, 1, bound, NULL); assert(dots && f.adv[i]);
        assert(bx0 >= 0 && HUD_ORG + bx1 + 3 < HUD_CW && HUD_BASE + by0 - 3 >= 0 && HUD_BASE + by1 + 3 < HUD_CH);
    }
    for (int i = '1'; i <= '9'; i++) assert(f.adv[i - 32] == f.adv['0' - 32]);
    // the default: the frame rate, the draw, the time left, and nothing else
    hud_info h = {.fps = 30, .low = 28, .ft = 333, .ft_max = 351, .cpu = 24, .gpu = 61, .soc = 58, .bat = 36, .bat_pct = 76, .mw = 3140, .min = 347, .driver = "TURNIP 27.0.0"};
    assert(hud_rows(&h, FPSO_DEFAULT, R) == 3 && !strcmp(R[0].label, "FPS") && !strcmp(R[0].val[0], "30") && !strcmp(R[1].label, "PWR") && !strcmp(R[1].val[0], "3.1") && !strcmp(R[1].unit[0], "W")
           && !strcmp(R[2].label, "TIME") && !strcmp(R[2].val[0], "5:47") && !R[2].hot[0]);
    int all = fpso_pack(FPSO_ALL, 0, 0, FPSO_BOX, FPSO_NORMAL, FPSO_TABLE); assert(hud_rows(&h, all, R) == HUD_ROWS);
    // hot readings, charging, and readings the device does not give
    h.soc = 80; h.bat = 45; h.min = 19; int n = hud_rows(&h, all, R), hot = 0; for (int i = 0; i < n; i++) hot += R[i].hot[0] + R[i].hot[1]; assert(hot == 3);
    h.mw = h.min = -2; hud_rows(&h, FPSO_DEFAULT, R); assert(!strcmp(R[1].val[0], "CHG") && !strcmp(R[2].val[0], "CHG"));
    hud_info none = {.fps = -1, .low = -1, .ft = -1, .cpu = -1, .gpu = -1, .soc = -1000, .bat = -1000, .bat_pct = -1, .mw = -1, .min = -1};
    assert(hud_rows(&none, all, R) == 3 && !strcmp(R[0].val[0], "--")); assert(hud_rows(&none, FPSO_DEFAULT, R) == 1);
    // every option in every window: the quads stay in the window and in the box, which is all the pass touches, and the list is not cut off
    static const float win[][2] = {{1920, 1080}, {1240, 1080}, {3168, 1440}, {1280, 720}, {854, 480}}; hud_place p; hud_info big = {.fps = 999, .low = 999, .ft = 9999, .ft_max = 9999, .cpu = 100, .gpu = 100, .soc = 100, .bat = 60, .bat_pct = 100, .mw = 99900, .min = 5999, .driver = "TURNIP 27.0.0"};
    static const int rows[] = {FPSO_ROWS_DEFAULT, FPSO_ALL, FPSO_GRAPH, FPSO_DRV, FPSO_FPS | FPSO_GRAPH};
    for (unsigned w = 0; w < sizeof win / sizeof *win; w++) for (unsigned r = 0; r < sizeof rows / sizeof *rows; r++)
        for (int pos = 0; pos < 4; pos++) for (int ol = 0; ol < FPSO_OUTLINE_N; ol++) for (int z = 0; z < FPSO_SIZE_N; z++) for (int y = 0; y < FPSO_LAYOUT_N; y++) {
            int m = hud_build(&f, &big, fpso_pack(rows[r], pos, 0, ol, z, y), win[w][0], win[w][1], Q, HUD_MAX, &p); assert(m > 0 && m < HUD_MAX);
            for (int i = 0; i < m; i++) if (Q[i].r >= 0) assert(Q[i].x0 >= p.box[0] && Q[i].y0 >= p.box[1] && Q[i].x1 <= p.box[2] && Q[i].y1 <= p.box[3]);
                else { int k = (int)(Q[i].x1 - Q[i].x0) / HUD_CW;   // a letter: its ink, not its empty cell
                    for (int ty = 0; ty < HUD_CH; ty++) for (int tx = 0; tx < HUD_CW; tx++) if (px[((int)Q[i].v0 + ty) * HUD_AW + (int)Q[i].u0 + tx])
                        assert(Q[i].x0 + (float)(tx * k) >= p.box[0] && Q[i].x0 + (float)((tx + 1) * k) <= p.box[2] && Q[i].y0 + (float)(ty * k) >= p.box[1] && Q[i].y0 + (float)((ty + 1) * k) <= p.box[3]); }
            assert(p.box[0] >= 0 && p.box[1] >= 0 && p.box[2] <= win[w][0] && p.box[3] <= win[w][1]);
            assert((p.graph[2] > p.graph[0]) == ((rows[r] & FPSO_GRAPH) != 0));
        }
    assert(hud_build(&f, &h, fpso_pack(0, 0, 0, 0, 0, 0), 1920, 1080, Q, HUD_MAX, &p) == 0);
    // the frame-time line: a target rule and a piece a frame, all in its area; a late frame is red, a frame in time green
    float ms[HUD_GRAPH_N]; for (int i = 0; i < HUD_GRAPH_N; i++) ms[i] = i == 5 ? 90 : i == 9 ? 45 : 33.3f;
    hud_build(&f, &h, fpso_pack(FPSO_GRAPH, 0, 0, FPSO_BOX, 1, 0), 1920, 1080, Q, HUD_MAX, &p); n = hud_graph(&p, ms, HUD_GRAPH_N, 33.333f, Q, HUD_GRAPH_N + 1); assert(n == HUD_GRAPH_N + 1);
    for (int i = 0; i < n; i++) assert(Q[i].x0 >= p.graph[0] && Q[i].x1 <= p.graph[2] && Q[i].y0 >= p.graph[1] && Q[i].y1 <= p.graph[3] && Q[i].y1 > Q[i].y0);
    assert(Q[1].rgba[1] == 235 && Q[6].rgba[0] == 255 && Q[6].rgba[1] == 84 && Q[10].rgba[1] == 200);
    // the 1 % low: the slowest hundredth, wherever it is in the list
    static float l[1000]; for (int i = 0; i < 1000; i++) l[i] = 20; assert(hud_low_fps(l, 1000) == 50 && hud_low_fps(l, 99) == -1);
    for (int i = 0; i < 10; i++) l[i * 97] = 100; assert(hud_low_fps(l, 1000) == 10); l[0] = 20; assert(hud_low_fps(l, 1000) == 11);
    free(px); free(pack); return 0;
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
