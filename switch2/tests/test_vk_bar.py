# The barriers around compute work (gfx_vk_bar.h): every sequence of up to 9 commands, recorded through the rules, must order what the replay asked to be ordered
import shutil, subprocess, tempfile, unittest
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_bar.h'
MAIN = r'''
#include <stdio.h>
#include "gfx_vk_bar.h"
enum { D, O, B, N = 9 };   // a direct dispatch, other work, a barrier asked for
static int ordered(const int *rec, int from, int to, int compute) {   // rec: what was recorded before each step
    for (int i = from; i <= to; i++) if (rec[i] == BAR_FULL || (compute && rec[i] == BAR_COMPUTE)) return 1;
    return 0;
}
int main(void) {
    long seqs = 0, full = 0, asked = 0;
    for (int n = 1; n <= N; n++) { long all = 1; for (int i = 0; i < n; i++) all *= 3;
        for (long c = 0; c < all; c++) {
            int s[N], rec[N]; long v = c; for (int i = 0; i < n; i++, v /= 3) s[i] = (int)(v % 3);
            bar_state b = {BAR_DIRTY, 0, 0};
            for (int i = 0; i < n; i++) { rec[i] = s[i] == B ? bar_ask(&b) : bar_before(&b, s[i] == D ? BAR_CMD_DISPATCH : BAR_CMD_OTHER); full += rec[i] == BAR_FULL; asked += s[i] == B; }
            for (int j = 0; j < n; j++) if (s[j] != B) { int bar = 0;
                for (int i = j - 1; i >= -1; i--) {   // -1: earlier submissions
                    if (i >= 0 && s[i] == B) { bar = 1; continue; }
                    if (!bar) continue;
                    if (!ordered(rec, i + 1, j, i >= 0 && s[i] == D && s[j] == D)) { printf("not ordered: length %d sequence %ld, %d before %d\n", n, c, i, j); return 1; }
                } }
            seqs++;
        } }
    bar_state b = {BAR_DIRTY, 0, 0}; int f = 0, k = 0;   // the replay's 100 small dispatches, each between two barriers of its own and followed by the game's
    for (int i = 0; i < 100; i++) { int r[4] = {bar_ask(&b), bar_before(&b, BAR_CMD_DISPATCH), bar_ask(&b), bar_ask(&b)}; for (int j = 0; j < 4; j++) { f += r[j] == BAR_FULL; k += r[j] == BAR_COMPUTE; } }
    f += bar_before(&b, BAR_CMD_OTHER) == BAR_FULL;
    printf("%ld %d %d %d\n", seqs, f, k, full <= asked); return 0;
}
'''


class Barriers(unittest.TestCase):
    def test_every_sequence_keeps_its_order(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc: raise unittest.SkipTest('a C compiler is needed')
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'main.c').write_text(MAIN)
            r = subprocess.run([cc, '-O1', '-Wall', '-Werror', '-fsanitize=undefined', f'-I{HEADER.parent}', str(Path(t) / 'main.c'), '-o', str(Path(t) / 't')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(Path(t) / 't')], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout)
            self.assertEqual(r.stdout.split(), ['29523', '2', '99', '1'])   # 300 full barriers before


if __name__ == '__main__': unittest.main()
