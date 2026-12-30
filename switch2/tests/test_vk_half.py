# Dispatches left out of a present (gfx_vk_half.h, DM_VK_HALF_CS): never work that is asked for once, only what comes in every present over the same images
import shutil, subprocess, tempfile, unittest
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_half.h'
MAIN = r"""
#include <stdio.h>
#include "gfx_vk_half.h"
static half_slot t[HALF_SLOTS];
#define CHECK(c) do { if (!(c)) { printf("line %d: %s\n", __LINE__, #c); return 1; } } while (0)
int main(void) {
    uint64_t sky = half_mix(1, 2), p = 1000; int ran = 0;
    for (int i = 0; i < HALF_STREAK; i++) CHECK(!half_skip(t, sky, p++, 4));           // a new one runs in every present
    for (int i = 0; i < 400; i++) ran += !half_skip(t, sky, p++, 4);
    CHECK(ran == 100);                                                                  // then in every fourth
    for (int c = 0; c < 60; c++) for (int k = 0; k < 9; k++) {                          // one-time work beside it, whatever the present
        uint64_t cube = half_mix(half_mix(1, 100 + (uint64_t)c), (uint64_t)k); half_skip(t, sky, p, 4); CHECK(!half_skip(t, cube, p, 4)); if (k == 8) p++; }
    uint64_t slow = half_mix(1, 7);
    for (int i = 0; i < 20; i++) CHECK(!half_skip(t, slow, p + (uint64_t)i, 4));       // drawn over some presents: each of them
    p += 20 + 50; CHECK(!half_skip(t, slow, p, 4));                                     // and again when it is asked for later
    p += 100; for (int i = 0; i < HALF_STREAK; i++) CHECK(!half_skip(t, sky, p++, 4)); // after a pause the count begins anew
    for (int i = 0; i < 40; i++) CHECK(!half_skip(t, slow, p++, 1));
    for (uint64_t i = 0; i < 5000; i++) CHECK(!half_skip(t, half_mix(9, i), p, 4));    // more than the table holds: they run
    puts("ok"); return 0;
}
"""


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class VkHalf(unittest.TestCase):
    def test_one_time_work_always_runs(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d, 't.c'); c.write_text(MAIN); exe = Path(d, 't')
            r = subprocess.run(['cc', '-O1', '-Wall', '-Werror', '-I', str(HEADER.parent), str(c), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(exe)], capture_output=True, text=True); self.assertEqual((r.returncode, r.stdout), (0, 'ok\n'))


if __name__ == '__main__': unittest.main()
