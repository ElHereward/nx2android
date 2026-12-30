"""Check the menu button's and the pause menu's geometry without a device."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


DM = Path(__file__).resolve().parents[1] / 'nxnative/dm'


class OverlayLayout(unittest.TestCase):
    def test_menu_button_and_menu(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc:
            self.skipTest('a C compiler is needed for the layout geometry check')
        harness = r'''
#include <assert.h>
#include <string.h>
#include "overlay_layout.h"
static int audio_available, menu_btn_available = 1, mode_available = 1, rate_available, ui_zh;
int dm_ui_zh(void) { return ui_zh; }
static int extra_available;
int dm_menu_external_size_available(void) { return extra_available; }
int dm_menu_audio_available(void) { return audio_available; }
int dm_menu_mode_available(void) { return mode_available; }
int dm_menu_rate_available(void) { return rate_available; }
static int res_available;
int dm_menu_res_available(void) { return res_available; }
static int zfg_available = 0;
int dm_menu_zfg_available(void) { return zfg_available; }
int dm_menu_btn_available(void) { return menu_btn_available; }
static float scale = 1; float dm_overlay_scale(void) { return scale; }
int dm_external_active(void) { return 0; }
int dm_overlay_dpi(void) { return 0; }
static int moved; int dm_menu_btn_place(float *x, float *y) { *x = 0.25f; *y = 0.5f; return moved; }
int main(void) {
    // the menu button: at the top middle, larger on a phone, whole on the window at every scale, its touches on it and a little beside it
    const float wins[][2] = {{1920, 1080}, {2400, 1080}, {1280, 800}, {1968, 2184}};
    for (int w = 0; w < 4; w++) for (scale = 1; scale < 1.5f; scale += 0.45f) {
        float W = wins[w][0], H = wins[w][1], b[4]; moved = 0; ov_menu_btn(W, H, b);
        assert(b[0] == W / 2 && b[0] - b[2] >= 0 && b[1] - b[3] >= 0 && b[1] + b[3] < H * 0.16f);
        assert(ov_menu_btn_hit(b[0], b[1], W, H) && ov_menu_btn_hit(b[0] + b[2], b[1], W, H) && !ov_menu_btn_hit(W / 2, H / 2, W, H) && !ov_menu_btn_hit(b[0] + b[2] * 2, b[1], W, H));
        moved = 1; ov_menu_btn(W, H, b); assert(b[0] == W * 0.25f && b[1] == H * 0.5f && ov_menu_btn_hit(b[0], b[1], W, H)); moved = 0;
    }
    scale = 1; assert(ov_phone(2400, 1080) && !ov_phone(1920, 1080) && !ov_phone(0, 0));
    assert(ov_drag_pos(126, 30, 1000) == 126 && ov_drag_pos(-100, 65, 1000) == 65 && ov_drag_pos(1100, 65, 1000) == 935 && ov_drag_pos(1100, 600, 1013) == 506.5f);

    // Thirteen logical rows a tab (five visible, scrolling), each tab one subject: Pad, Game, Power, Saves, FPS
    assert(ov_menu_item(OVM_T_PAD, OVM_ROWS - 1) == OVM_RESUME);
    const int pad[4] = {OVM_MENU_BTN, OVM_RUMBLE, OVM_PAD, -1}, saves[4] = {OVM_EXPORT, OVM_IMPORT, OVM_DELETE, OVM_SYNC};
    for (int r = 0; r < 4; r++) assert(ov_menu_item(OVM_T_PAD, r + 1) == pad[r]);
    for (int r = 0; r < 4; r++) assert(ov_menu_item(OVM_T_SAVES, r + 1) == saves[r]);
    menu_btn_available = 0;
    assert(ov_menu_item(OVM_T_PAD, 1) == -1);
    menu_btn_available = 1;
    // Game: what the game, the device or the profile does not offer has no row
    assert(ov_menu_item(OVM_T_GAME, 2) == OVM_MODE && ov_menu_item(OVM_T_GAME, 4) == OVM_SR && ov_menu_item(OVM_T_GAME, 5) == OVM_SHARP && ov_menu_item(OVM_T_GAME, 6) == -1 && ov_menu_item(OVM_T_GAME, 7) == OVM_DISPLAY && ov_menu_body_count(OVM_T_GAME) == 4);
    mode_available = 0;   // a profile that pins the operation mode (DM_OPMODE_LOCK)
    assert(ov_menu_item(OVM_T_GAME, 2) == -1 && ov_menu_body_count(OVM_T_GAME) == 3);
    mode_available = 1;
    rate_available = 1;   // a profile that offers 30 and 60 fps (DM_FPS_CHOICE)
    assert(ov_menu_item(OVM_T_GAME, 1) == OVM_RATE && ov_menu_body_count(OVM_T_GAME) == 5);
    // a game that draws through NVN: the 3D resolution, and the Power tab's Skip unused buffers; the other two switches are for every game
    assert(ov_menu_item(OVM_T_GAME, 3) == -1 && ov_menu_item(OVM_T_POWER, 1) == OVM_PW_OUTPUT && ov_menu_item(OVM_T_POWER, 2) == -1 && ov_menu_item(OVM_T_POWER, 3) == OVM_PW_WAITS && ov_menu_item(OVM_T_POWER, 6) == OVM_PW_TEX && ov_menu_body_count(OVM_T_POWER) == 5);
    res_available = 1;
    assert(ov_menu_item(OVM_T_GAME, 3) == OVM_RES && ov_menu_body_count(OVM_T_GAME) == 6 && ov_menu_item(OVM_T_POWER, 2) == -1 && ov_menu_body_count(OVM_T_POWER) == 5);   // (DM_VK_DISCARD is not in this core)
    zfg_available = 1;   // a device that can draw Zero FG's pictures
    assert(ov_menu_item(OVM_T_GAME, 6) == OVM_ZFG && ov_menu_body_count(OVM_T_GAME) == 7);
    zfg_available = 0;
    assert(ov_menu_item(OVM_T_GAME, 9) == -1);
    audio_available = 1;
    assert(ov_menu_item(OVM_T_GAME, 9) == OVM_AUDIO);
    ui_zh = 0;
    assert(!strcmp(OVM_TAB_NAMES[OVM_T_PAD], "Pad") && !strcmp(OVM_TAB_NAMES[OVM_T_GAME], "Game") && !strcmp(OVM_TAB_NAMES[OVM_T_POWER], "Power") && !strcmp(OVM_TAB_NAMES[OVM_T_SAVES], "Saves"));
    assert(!strcmp(FPSO_POS_NAMES[0], "Top left") && !strcmp(FPSO_SIZE_NAMES[3], "Extra large"));
    assert(!strcmp(TR("Resume", "继续游戏"), "Resume"));
    ui_zh = 1;
    assert(!strcmp(OVM_TAB_NAMES[OVM_T_PAD], "手柄") && !strcmp(OVM_TAB_NAMES[OVM_T_GAME], "游戏") && !strcmp(OVM_TAB_NAMES[OVM_T_POWER], "省电") && !strcmp(OVM_TAB_NAMES[OVM_T_FPS], "计数"));
    assert(!strcmp(FPSO_POS_NAMES[0], "左上") && !strcmp(FPSO_SIZE_NAMES[3], "特大"));
    assert(!strcmp(TR("Resume", "继续游戏"), "继续游戏"));
    ui_zh = 0;
    extra_available = 1;
    assert(ov_menu_item(OVM_T_GAME, 8) == OVM_EXTERNAL_SIZE && OVM_VIEW_ROWS == 7);
    float panel[4], hit[4]; ov_menu_rect(1280, 720, panel);
    int offset = ov_menu_scroll_limit(1);
    assert(ov_menu_scroll_rowrect(panel, 1, offset, 8, hit));
    assert(ov_menu_scroll_row_at(hit[0]+hit[2]/2, hit[1]+hit[3]/2, 1280, 720, 1, offset) == 8);
    extra_available = 0;
    const float screens[][2] = {{915, 412}, {1216, 760}, {2400, 1080}, {1080, 2400}};
    for (unsigned s = 0; s < sizeof screens / sizeof screens[0]; s++) {
        float W = screens[s][0], H = screens[s][1], p[4];
        ov_menu_rect(W, H, p);
        for (int row = 0; row < OVM_VIEW_ROWS; row++) {
            float r[4]; ov_menu_rowrect(p, row, r);
            assert(ov_menu_row_at(r[0] + r[2] / 2, r[1] + r[3] / 2, W, H) == row);
        }
    }
    return 0;
}
'''
        with tempfile.TemporaryDirectory(prefix='nx2a_overlay_') as tmp:
            tmp = Path(tmp)
            c, exe = tmp / 'check.c', tmp / 'check'
            c.write_text(harness, encoding='utf-8')
            result = subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', f'-I{tmp}',
                                     f'-I{DM / "android"}', f'-I{DM / "host"}', str(c), '-lm', '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
