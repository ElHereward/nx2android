# The barriers around compute work (gfx_vk_bar.h): every sequence of up to 8 commands, recorded through the rules, must order what the replay asked to be ordered
import shutil, subprocess, tempfile, unittest
from pathlib import Path

HEADER = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_bar.h'
MAIN = r'''
#include <stdio.h>
#include "gfx_vk_bar.h"
enum { D, O, B, W, N = 8 };   // a direct dispatch, other work, a barrier the game asked for, one of the replay's own around a dispatch (it does not order two dispatches)
static int ordered(const int *rec, int from, int to, int compute) {   // rec: what was recorded before each step
    for (int i = from; i <= to; i++) if (rec[i] == BAR_FULL || (compute && rec[i] == BAR_COMPUTE)) return 1;
    return 0;
}
int main(void) {
    long seqs = 0, full = 0, asked = 0;
    for (int n = 1; n <= N; n++) { long all = 1; for (int i = 0; i < n; i++) all *= 4;
        for (long c = 0; c < all; c++) {
            int s[N], rec[N]; long v = c; for (int i = 0; i < n; i++, v /= 4) s[i] = (int)(v % 4);
            bar_state b = {BAR_DIRTY, 0, 0};
            for (int i = 0; i < n; i++) { rec[i] = s[i] == B ? bar_ask(&b) : s[i] == W ? bar_ask_own(&b) : bar_before(&b, s[i] == D ? BAR_CMD_DISPATCH : BAR_CMD_OTHER, 0); full += rec[i] == BAR_FULL; asked += s[i] >= B; }
            for (int j = 0; j < n; j++) if (s[j] < B) { int bar = 0, own = 0;
                for (int i = j - 1; i >= -1; i--) {   // -1: earlier submissions
                    if (i >= 0 && s[i] >= B) { if (s[i] == B) bar = 1; own = 1; continue; }
                    if (!(i >= 0 && s[i] == D && s[j] == D ? bar : own)) continue;
                    if (!ordered(rec, i + 1, j, i >= 0 && s[i] == D && s[j] == D)) { printf("not ordered: length %d sequence %ld, %d before %d\n", n, c, i, j); return 1; }
                } }
            seqs++;
        } }
    bar_state b = {BAR_DIRTY, 0, 0}; int f = 0, k = 0;   // the replay's 100 small dispatches, each between two barriers of its own, and one of the game's after every sixth
    for (int i = 0; i < 100; i++) { int r[4] = {bar_ask_own(&b), bar_before(&b, BAR_CMD_DISPATCH, 0), bar_ask_own(&b), i % 6 == 5 ? bar_ask(&b) : BAR_NONE}; for (int j = 0; j < 4; j++) { f += r[j] == BAR_FULL; k += r[j] == BAR_COMPUTE; } }
    f += bar_before(&b, BAR_CMD_OTHER, 0) == BAR_FULL;
    printf("%ld %d %d %d\n", seqs, f, k, full <= asked); return 0;
}
'''


# Barriers that wait for a dispatch that needs them (bar_indep): random dispatches over a few small buffers. Two with a barrier of the game's between them that share memory one of them
# writes, or one of whose memory is not known, must have a recorded barrier between them; so must any dispatch and other work
SPANS = r'''
#include <stdio.h>
#include <stdlib.h>
#include "gfx_vk_bar.h"
enum { N = 40, D = 0, O = 1, B = 2 };
static unsigned long long x = 88172645463325252ull; static unsigned rnd(unsigned n) { x ^= x << 13; x ^= x >> 7; x ^= x << 17; return (unsigned)(x % n); }
static int clash(const bar_use *p, const bar_use *q) {
    if (!p->known || !q->known) return 1;
    for (int i = 0; i < p->nw + p->nr; i++) for (int j = 0; j < q->nw + q->nr; j++) { if (i >= p->nw && j >= q->nw) continue;
        bar_span a = i < p->nw ? p->w[i] : p->r[i - p->nw], b = j < q->nw ? q->w[j] : q->r[j - q->nw]; for (uint64_t k = a.a; k < a.e; k++) if (k >= b.a && k < b.e) return 1; }
    return 0;
}
int main(void) {
    static bar_epoch ep; static bar_use u[N]; long skipped = 0, comp = 0;
    for (int run = 0; run < 60000; run++) {
        int s[N], rec[N]; bar_state b = {BAR_DIRTY, 0, 0}; ep.known = 0; unsigned mem = 8 + rnd(400);
        for (int i = 0; i < N; i++) {
            unsigned k = rnd(20); s[i] = k < 11 ? D : k < 19 ? B : O; int r;
            if (s[i] == D) {
                u[i] = (bar_use){.known = 1}; for (unsigned m = 1 + rnd(3); m--;) bar_use_add(&u[i], rnd(2), 1 + rnd(mem), 1 + rnd(4)); if (!rnd(30)) bar_use_add(&u[i], 1, 5, 0);
                int own = bar_ask_own(&b); if (own != BAR_NONE) bar_epoch_reset(&ep);
                int p = b.pending; r = bar_before(&b, BAR_CMD_DISPATCH, p && bar_indep(&ep, &u[i])); if (r != BAR_NONE) bar_epoch_reset(&ep); else if (p) skipped++;
                bar_epoch_add(&ep, &u[i]); comp += r == BAR_COMPUTE; if (own == BAR_FULL) r = own;
                int after = bar_ask_own(&b); if (after != BAR_NONE) return 2;
            } else { r = s[i] == B ? bar_ask(&b) : bar_before(&b, BAR_CMD_OTHER, 0); if (r != BAR_NONE) bar_epoch_reset(&ep); }
            rec[i] = r;
        }
        for (int j = 0; j < N; j++) if (s[j] != B) { int game = 0, full = 0, any = 0;
            for (int i = j; i > 0; i--) { full |= rec[i] == BAR_FULL; any |= rec[i] != BAR_NONE; int p = i - 1; if (s[p] == B) { game = 1; continue; }
                if (s[p] == D && s[j] == D) { if (game && !any && clash(&u[p], &u[j])) { printf("run %d: %d and %d share memory\n", run, p, j); return 1; } }
                else if ((s[p] == D || s[j] == D) && !full) { printf("run %d: %d and %d not ordered\n", run, p, j); return 1; } } }
    }
    bar_state b = {BAR_DIRTY, 0, 0}; int c = 0;   // 256 dispatches of memory of their own, the game's barrier after each: one starts the list anew when it is full
    for (int i = 0; i < 256; i++) { bar_use v = {.known = 1}; bar_use_add(&v, 1, 0x1000 + 512ull * (unsigned)i, 0x60); bar_use_add(&v, 0, 16, 64);
        if (bar_ask_own(&b)) bar_epoch_reset(&ep); int r = bar_before(&b, BAR_CMD_DISPATCH, b.pending && bar_indep(&ep, &v)); if (r) bar_epoch_reset(&ep); c += r == BAR_COMPUTE; bar_epoch_add(&ep, &v); bar_ask_own(&b); bar_ask(&b); }
    printf("%d %d %d\n", skipped > 1000, comp > 1000, c); return 0;
}
'''


class Barriers(unittest.TestCase):
    def test_every_sequence_keeps_its_order(self):
        self.assertEqual(self.run_c(MAIN), ['87380', '2', '16', '1'])   # 216 full barriers without the rules

    def test_a_barrier_waits_for_shared_memory(self):
        self.assertEqual(self.run_c(SPANS), ['1', '1', '1'])

    def run_c(self, main):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc: raise unittest.SkipTest('a C compiler is needed')
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / 'main.c').write_text(main)
            r = subprocess.run([cc, '-O1', '-Wall', '-Werror', '-fsanitize=undefined', f'-I{HEADER.parent}', str(Path(t) / 'main.c'), '-o', str(Path(t) / 't')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(Path(t) / 't')], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout)
            return r.stdout.split()


if __name__ == '__main__': unittest.main()
