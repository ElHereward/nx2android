"""The marks of discarded render targets (nvn_discard.h, DM_VK_DISCARD): which recordings get one, and when the replay trusts it."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

NVN = Path(__file__).resolve().parents[1] / 'nxnative/dm/gfx/nvn'
SOURCE = r'''
#include <assert.h>
#include <stddef.h>
#include <stdio.h>
#include "nvn_obj.h"
#include "nvn_discard.h"
static p_set_rt a, b;
static nvn_disc d;
static int run(const uint32_t *ops, int n) {   // SET_RT a, the records, SET_RT b: a's mask. 1000 + i: discard colour i, 2000: depth-stencil
    memset(&a, 0, sizeof a); nvn_disc_reset(&d); nvn_disc_set_rt(&d, &a);
    for (int i = 0; i < n; i++) { if (ops[i] >= 2000) nvn_disc_target(&d, DISC_DEPTH); else if (ops[i] >= 1000) nvn_disc_target(&d, 1u << (ops[i] - 1000)); else nvn_disc_op(&d, ops[i]); }
    nvn_disc_set_rt(&d, &b); return a.discard_c | a.discard_d << 8;
}
#define RUN(...) run((const uint32_t[]){__VA_ARGS__}, (int)(sizeof((const uint32_t[]){__VA_ARGS__}) / 4))
int main(void) {
    enum { C0 = 1000, C7 = 1007, DS = 2000 };
    assert(RUN(OP_CLEAR_COLOR, OP_DRAW, OP_BIND_STATE, OP_DRAW_IDX, DS) == DISC_DEPTH);
    assert(RUN(OP_DRAW, C0, C7, DS) == (DISC_DEPTH | 0x81));
    assert(RUN(OP_DRAW) == 0);
    assert(RUN(OP_DRAW, DS, OP_DRAW) == 0);            // drawn on after the discard
    assert(RUN(OP_DRAW, DS, OP_CLEAR_DS) == 0);
    assert(RUN(OP_DRAW, OP_BARRIER, OP_DRAW, DS) == 0);   // two passes: the second loads what the first stored
    assert(RUN(OP_BARRIER, OP_DRAW, DS, OP_BARRIER, OP_COPY_T2T) == DISC_DEPTH);   // before the first draw and after the discard: harmless
    assert(RUN(OP_DRAW, OP_CALL, DS) == 0 && RUN(OP_DRAW, DS, OP_CALL) == 0);   // another recording's draws are not known
    assert(RUN(OP_RENDER_COND, OP_DRAW, DS) == 0);
    memset(&a, 0, sizeof a); nvn_disc_reset(&d); nvn_disc_target(&d, 1); nvn_disc_set_rt(&d, &a); nvn_disc_set_rt(&d, &b); assert(!a.discard_c);   // a discard before any SET_RT
    nvn_disc_set_rt(&d, &a); nvn_disc_target(&d, 1); nvn_disc_reset(&d); assert(!a.discard_c);   // the recording ended: what follows is not known
    d.on = 1; nvn_disc_reset(&d); nvn_disc_set_rt(&d, &a); assert(d.on); d.on = 0;   // the switch holds for the whole recording
    static disc_hist h; uint64_t k = 5, same_slot = 5 + DISC_SLOTS;
    for (int i = 1; i < DISC_TRUST; i++) assert(!disc_hist_note(&h, k, 1) && !disc_hist_trusted(&h, k));
    assert(disc_hist_note(&h, k, 1) == 1 && disc_hist_trusted(&h, k) && !disc_hist_trusted(&h, same_slot));
    assert(!disc_hist_note(&h, k, 1));                 // said once
    disc_hist_note(&h, k, 0); assert(!disc_hist_trusted(&h, k));
    for (int i = 0; i < 2 * DISC_TRUST; i++) { disc_hist_note(&h, k, 1); disc_hist_note(&h, same_slot, 1); }
    assert(!disc_hist_trusted(&h, k) && !disc_hist_trusted(&h, same_slot));   // a refusal is for good, and keeps its slot
    tex_t t1, t2; memset(&t1, 0, sizeof t1); memset(&t2, 0, sizeof t2); t1.serial = 1; t2.serial = 2;
    memset(&a, 0, sizeof a); memset(&b, 0, sizeof b); a.n = b.n = 1; a.color[0] = &t1; b.color[0] = &t2; assert(disc_key(&a) != disc_key(&b));
    b = a; assert(disc_key(&a) == disc_key(&b)); b.discard_d = 1; assert(disc_key(&a) != disc_key(&b));
    puts("ok"); return 0;
}
'''


class NvnDiscard(unittest.TestCase):
    def test_marks_and_trust(self):
        cc = shutil.which('cc')
        if not cc:
            self.skipTest('needs a C compiler')
        with tempfile.TemporaryDirectory() as td:
            src, exe = Path(td) / 't.c', Path(td) / 't.exe'
            src.write_text(SOURCE, encoding='utf-8')
            built = subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-function', '-Wno-unused-parameter', '-I', str(NVN), '-I', str(NVN / 'include'),
                                    str(src), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stderr)
            ran = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual((ran.returncode, ran.stdout), (0, 'ok\n'), ran.stderr)


if __name__ == '__main__':
    unittest.main()
