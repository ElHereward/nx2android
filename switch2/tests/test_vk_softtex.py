# Soft textures (gfx_vk_softtex.h, DM_VK_TEX_SOFT): which textures leave out their finest levels, and a view's levels on such an image
import shutil, subprocess, tempfile, unittest
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_softtex.h'
MAIN = r"""
#include <stdio.h>
#include "gfx_vk_softtex.h"
#define CHECK(c) do { if (!(c)) { printf("line %d: %s\n", __LINE__, #c); return 1; } } while (0)
static int view(uint32_t left, uint32_t lv, uint32_t n, uint32_t lv2, uint32_t n2) { soft_view(left, &lv, &n); return lv == lv2 && n == n2; }
int main(void) {
    const soft_tex ok = {.packaged = 1, .compressed = 1, .is_2d = 1, .samples = 1, .levels = 11, .w = 1024, .h = 1024}; soft_tex t = ok;
    CHECK(soft_levels(&t, 1) == 1 && soft_levels(&t, 2) == 2 && soft_levels(&t, 9) == SOFT_MAX && !soft_levels(&t, 0) && !soft_levels(&t, -1));
    t.levels = 4; CHECK(soft_levels(&t, 3) == 2); t.levels = 3; CHECK(soft_levels(&t, 3) == 1); t.levels = 2; CHECK(!soft_levels(&t, 1));   // two levels stay
    t = ok; t.w = 512; t.h = 256; CHECK(soft_levels(&t, 1) == 1); t.h = 255; CHECK(!soft_levels(&t, 1)); t.w = 256; t.h = 256; CHECK(!soft_levels(&t, 1));
    t = ok; t.packaged = 0; CHECK(!soft_levels(&t, 1)); t = ok; t.compressed = 0; CHECK(!soft_levels(&t, 1)); t = ok; t.is_2d = 0; CHECK(!soft_levels(&t, 1));
    t = ok; t.linear = 1; CHECK(!soft_levels(&t, 1)); t = ok; t.sparse = 1; CHECK(!soft_levels(&t, 1)); t = ok; t.samples = 4; CHECK(!soft_levels(&t, 1));
    CHECK(view(1, 0, 11, 0, 10) && view(1, 0, 1, 0, 1) && view(1, 1, 10, 0, 10) && view(2, 1, 4, 0, 3) && view(2, 5, 3, 3, 3) && view(3, 0, 2, 0, 1));
    puts("ok"); return 0;
}
"""


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class VkSoftTextures(unittest.TestCase):
    def test_candidates_and_views(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d, 't.c'); c.write_text(MAIN); exe = Path(d, 't')
            r = subprocess.run(['cc', '-O1', '-Wall', '-Werror', '-I', str(HEADER.parent), str(c), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(exe)], capture_output=True, text=True); self.assertEqual((r.returncode, r.stdout), (0, 'ok\n'))


if __name__ == '__main__': unittest.main()
