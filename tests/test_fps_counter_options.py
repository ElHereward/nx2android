"""The performance overlay's options: the menu table (five tabs), the settings.txt keys and the packed state."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from porter.upstream import android_profile


ROOT = Path(__file__).resolve().parents[1]
DM = ROOT / 'nxnative/dm'


class FpsCounterOptions(unittest.TestCase):
    def test_menu_table_settings_and_state(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc:
            self.skipTest('a C compiler is needed for the counter options check')
        front = (DM / 'android/front_android.c').read_text(encoding='utf-8')
        opts = front[front.index('// FPS_OPTS_BEGIN'):front.index('// FPS_OPTS_END')]
        harness = r'''
#include <assert.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "overlay_layout.h"
static _Atomic int g_fps_opts = FPSO_DEFAULT, g_fps_ver;
int dm_ui_zh(void) { return 0; }
int dm_menu_external_size_available(void) { return 0; }
int dm_menu_audio_available(void) { return 1; }
int dm_menu_mode_available(void) { return 1; }
int dm_menu_rate_available(void) { return 0; }
int dm_menu_res_available(void) { return 0; }
int dm_menu_btn_available(void) { return 1; }
float dm_overlay_scale(void) { return 1; }
int dm_overlay_off(int l, int c) { (void)l; (void)c; return 0; }
int dm_overlay_custom(int l, int c, float *x, float *y, float *s) { (void)l; (void)c; (void)x; (void)y; *s = 1; return 0; }
''' + opts + r'''
static int parse(const char *line) { return fps_opt_parse(line); }
int main(int argc, char **argv) {
    assert(argc == 2);   // a scratch file in the test's own folder (tmpfile() on MinGW with msvcrt makes it in the drive's root)
    // five tabs; the FPS tab: the level first, then how often it changes and how it looks
    assert(OVM_TABS == 5 && OVM_PER_TAB == 13 && OVM_ROWS == 15 && OVM_ROWS - 1 + 1 < 16);   // (the highlighted row + 1 has four bits)
    assert(ov_menu_item(0, 0) == OVM_TAB && ov_menu_item(OVM_T_FPS, OVM_ROWS - 1) == OVM_RESUME && ov_menu_item(OVM_TABS, 1) == -1);
    const int fps[7] = {OVM_FPS, OVM_UPDATE, OVM_POS, OVM_SIZE, OVM_COLOUR, OVM_OUTLINE, -1};
    for (int r = 0; r < 7; r++) assert(ov_menu_item(OVM_T_FPS, r + 1) == fps[r]);
    assert(ov_menu_scroll_limit(OVM_T_FPS) == 1);   // (six rows, five in sight)
    for (int t = 0; t < OVM_TABS; t++) assert(ov_menu_tab_of(ov_menu_tab_bits(t) | 0x70000000 | 7 << 24 | 0xf0) == t);   // the tab's bits, among others
    // every item but Resume and the tabs' row is in exactly one tab
    for (int it = 0; it < OVM_RESUME; it++) { int n = 0; for (int t = 0; t < OVM_TABS; t++) for (int r = 0; r < OVM_PER_TAB; r++) n += OVM_TAB_ITEMS[t][r] == it; assert(n == 1); }
    assert(!strcmp(OVM_TAB_NAMES[OVM_T_FPS], "FPS") && !strcmp(FPSO_LEVEL_NAMES[FPSO_OFF], "Off") && !strcmp(FPSO_LEVEL_NAMES[FPSO_L_FULL], "Full"));
    float p[4] = {0, 0, 1000, 700};
    for (int t = 0; t < OVM_TABS; t++) { float r[4]; ov_menu_rowrect(p, 0, r); assert(ov_menu_tab_at(r[0] + (t + 0.5f) * r[2] / OVM_TABS, p) == t); }
    // off by default; fps=1 alone, as every file and profile from before the levels has it, is the compact one, whichever key comes first
    assert(fpso_level(atomic_load(&g_fps_opts)) == FPSO_OFF);
#define NOW atomic_load(&g_fps_opts)
    assert(parse("fps=1\n") && fpso_level(NOW) == FPSO_L_COMPACT && fpso_pos(NOW) == FPSO_TL && fpso_colour(NOW) == FPSO_WHITE && fpso_outline(NOW) == FPSO_BOX && fpso_size(NOW) == FPSO_NORMAL);
    assert(!parse("fps_rows=247\n") && !parse("fps_layout=1\n") && !parse("fps_target=60\n") && !parse("opacity=60\n") && fpso_level(NOW) == FPSO_L_COMPACT);
    for (int v = 1; v < FPSO_LEVEL_N; v++) { char k[32]; snprintf(k, sizeof k, "fps_level=%d\n", v); assert(parse(k) && fpso_level(NOW) == v); }
    assert(parse("fps=0\n") && fpso_level(NOW) == FPSO_OFF && parse("fps_level=4\n") && fpso_level(NOW) == FPSO_OFF && parse("fps=1\n") && fpso_level(NOW) == FPSO_L_MEDIUM);
    assert(parse("fps_level=0\n") && fpso_level(NOW) == FPSO_L_COMPACT && parse("fps_level=6\n") && fpso_level(NOW) == FPSO_L_COMPACT);
    assert(parse("fps_pos=3\n") && parse("fps_colour=4\n") && parse("fps_outline=4\n") && parse("fps_size=0\n") && NOW == fpso_pack(FPSO_L_COMPACT, 3, 4, 4, 0));
    assert(parse("fps_pos=4\n") && parse("fps_colour=-1\n") && parse("fps_outline=5\n") && parse("fps_size=9\n") && NOW == fpso_pack(FPSO_L_COMPACT, FPSO_TL, FPSO_WHITE, FPSO_BOX, FPSO_NORMAL));
    // save, then load again; Off keeps the level chosen
    // how often it changes: 500 ms unless set, only the menu's steps, and the other keys leave it alone
    assert(fpso_upd(FPSO_DEFAULT) == FPSO_UPD_DEF && FPSO_UPD_MS[FPSO_UPD_DEF] == 500 && FPSO_UPD_MS[fpso_upd(NOW)] == 500);
    for (int i = 0; i < FPSO_UPD_N; i++) { char k[32]; snprintf(k, sizeof k, "fps_update=%d\n", FPSO_UPD_MS[i]); assert(parse(k) && fpso_upd(NOW) == i && fpso_size(NOW) == FPSO_NORMAL && fpso_level(NOW) == FPSO_L_COMPACT && (!i || FPSO_UPD_MS[i] > FPSO_UPD_MS[i - 1])); }
    assert(parse("fps_size=2\n") && FPSO_UPD_MS[fpso_upd(NOW)] == 10000 && parse("fps_update=77\n") && FPSO_UPD_MS[fpso_upd(NOW)] == 500);
    const int want = fpso_with_upd(fpso_pack(FPSO_L_FULL, 2, 3, 2, 3), 6); assert(parse("fps_level=5\n")); atomic_store(&g_fps_opts, want);
    FILE *f = fopen(argv[1], "w+b"); assert(f); fps_opt_write(f); long n = ftell(f); rewind(f);
    char *buf = calloc((size_t)n + 1, 1); assert(buf && fread(buf, 1, (size_t)n, f) == (size_t)n); fclose(f);
    assert(strstr(buf, "fps=1\nfps_level=5\nfps_pos=2\nfps_colour=3\nfps_outline=2\nfps_size=3\nfps_update=5000\n"));
    atomic_store(&g_fps_opts, FPSO_DEFAULT); g_fps_on = 0; g_fps_level = FPSO_L_COMPACT;
    for (char *l = strtok(buf, "\n"); l; l = strtok(NULL, "\n")) { char line[64]; snprintf(line, sizeof line, "%s\n", l); assert(parse(line)); }
    assert(NOW == want);
    // the menu: each press is the next value, left the one before, and round
    assert(fps_opt_press(OVM_FPS, 1) && fpso_level(NOW) == FPSO_OFF && !g_fps_on && g_fps_level == FPSO_L_FULL && atomic_load(&g_fps_ver) == 1);
    assert(fps_opt_press(OVM_FPS, -1) && fpso_level(NOW) == FPSO_L_FULL && g_fps_on);
    const int item[6] = {OVM_FPS, OVM_POS, OVM_COLOUR, OVM_OUTLINE, OVM_SIZE, OVM_UPDATE}, count[6] = {FPSO_LEVEL_N, FPSO_POS_N, FPSO_COLOUR_N, FPSO_OUTLINE_N, FPSO_SIZE_N, FPSO_UPD_N};
    for (int k = 0; k < 6; k++) for (int by = -1; by < 2; by += 2) { for (int i = 0; i < count[k]; i++) assert(fps_opt_press(item[k], by) && (i == count[k] - 1) == (NOW == want)); }
    assert(!fps_opt_press(OVM_MODE, 1));   // the other items are not the overlay's
    free(buf);
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='nx2a_fpsopts_') as tmp:
            tmp = Path(tmp)
            c, exe = tmp / 'check.c', tmp / 'check'
            c.write_text(harness, encoding='utf-8')
            result = subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', f'-I{tmp}', f'-I{DM / "android"}', f'-I{DM / "host"}',
                                     str(c), '-lm', '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe), str(tmp / 'settings.txt')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_driver_name(self):
        core = (DM / 'android/gfx_vk_core.c').read_text(encoding='utf-8')
        self.assertIn('d >> 22, d >> 12 & 0x3ff, d & 0xfff', core)   # the version is decoded as the GPU log line does (the row: tests/test_hud.py)

    def test_profile_settings(self):
        for k, v in (('fps_level', '5'), ('fps_pos', '3'), ('fps_colour', '4'), ('fps_outline', '0'), ('fps_size', '2'), ('fps_update', '1'), ('fps_update', '10000')):
            self.assertIn(v, android_profile.SETTINGS[k])
        for k, v in (('fps_level', '0'), ('fps_level', '6'), ('fps_pos', '4'), ('fps_update', '77')):
            self.assertNotIn(v, android_profile.SETTINGS[k])


if __name__ == '__main__':
    unittest.main()
