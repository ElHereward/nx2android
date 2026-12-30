"""The quick "no" of vk_gpu_pending (gfx_vk_core.c gw_maybe) never denies a write the list still holds.

The real functions, fed with random writes and submissions: whatever the plain search through the list says, vk_gpu_pending says too.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

PRE = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static uint64_t g_fence, done; static uint64_t vk_fence_done(void) { return done; }
static void sub_gpu_wrote(uint64_t a, uint64_t n) { (void)a; (void)n; }
typedef struct { uint64_t lo, hi, fence; } gpuw_t; enum { GW_MAX = 1024 };
static gpuw_t g_gw[GW_MAX]; static int g_ngw;
"""
POST = r"""
static int plain(uint64_t a, uint64_t n) { for (int i = 0; i < g_ngw; i++) if (g_gw[i].fence > done && g_gw[i].lo < a + n && a < g_gw[i].hi) return 1; return 0; }
static uint64_t rnd(uint64_t n) { return ((uint64_t)rand() << 31 | (uint64_t)rand()) % n; }
int main(void) {
    long yes = 0, no = 0, quick = 0; srand(7);
    for (int round = 0; round < 60000; round++) {
        uint64_t base = 0x7400000000ull, span = 512ull << 20;
        if (rnd(3)) { static const uint64_t top[] = {64, 4096, 65536, 1 << 20, 64ull << 20}; vk_gpu_wrote(base + rnd(span), 1 + rnd(top[rnd(5) % (round % 50 ? 4 : 5)])); }
        if (!rnd(40)) g_fence++;
        if (!rnd(60)) { uint64_t d = g_fence > 2 ? g_fence - rnd(3) : 0; if (d > done) done = d; }   // (a completed submission stays completed)
        for (int q = 0; q < 4; q++) {
            uint64_t a, n = 1 + rnd(q ? 65536 : 4ull << 20);
            if (g_ngw && rnd(2)) { gpuw_t *w = &g_gw[rnd((uint64_t)g_ngw)]; a = (rnd(2) ? w->lo : w->hi) - rnd(2) * n + rnd(3) - 1; } else a = base + rnd(span);
            int p = plain(a, n); assert(vk_gpu_pending(a, n) == p); if (p) yes++; else { no++; quick += !gw_maybe(a, n, done); }
        }
    }
    printf("%ld %ld %ld\n", yes, no, quick); assert(yes > 10000 && no > 10000 && quick * 4 > no);
    return 0;
}
"""


@unittest.skipUnless(shutil.which('cc'), 'host C compiler required')
class GpuPending(unittest.TestCase):
    def test_same_answer_as_the_list(self):
        s = (ROOT / 'nxnative/dm/android/gfx_vk_core.c').read_text(encoding='utf-8')
        a = s.index('enum { GW_BLOCKS'); b = s.index('// what a GPU read of [a, a + n) sees', a)
        with tempfile.TemporaryDirectory() as d:
            c, x = Path(d) / 't.c', Path(d) / 't'
            c.write_text(PRE + s[a:b] + POST, encoding='utf-8')
            r = subprocess.run(['cc', '-O1', '-g', *(['-fsanitize=address,undefined'] if host_cc.sanitizers() else []), str(c), '-o', str(x)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(x)], capture_output=True, text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr); print(r.stdout.strip())


if __name__ == '__main__':
    unittest.main()
