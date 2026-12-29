"""DM_VK_PROGRAM_PREP and DM_VK_PROGRAM_AHEAD: the program list porter writes, the panel's progress, which several threads report, and the queue of programs built as the game sets them."""
from pathlib import Path
from types import SimpleNamespace
import shutil, struct, subprocess, sys, tempfile, unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
import csrc  # noqa: E402
from porter import pipeline  # noqa: E402

CLS = next(c for c in vars(pipeline).values() if isinstance(c, type) and 'programs_file' in vars(c))
A = ROOT / 'nxnative/dm/android'


def run_c(test, code):
    cc = shutil.which('cc') or shutil.which('clang')
    if not cc: test.skipTest('a C compiler is needed')
    with tempfile.TemporaryDirectory() as t:
        src, exe = Path(t) / 'a.c', Path(t) / 'a'; src.write_text(code, encoding='utf-8')
        subprocess.run([cc, '-std=gnu11', '-O1', '-Wno-unused-function', '-I', str(ROOT / 'nxnative/dm/gfx/nvn'), '-I', str(ROOT / 'nxnative/dm/gfx'), str(src), '-lpthread', '-o', str(exe)], check=True)
        subprocess.run([str(exe)], check=True, timeout=30)


class ProgramPrep(unittest.TestCase):
    def files(self, d, env, drawn=None):
        (d / 'shader_pairs.tsv').write_text('# kind: evidence\n00000000000000ff\t0000000000000002\n0000000000000001\t0000000000000003\n0000000000000001\t0000000000000003\n', encoding='utf-8')
        if drawn is not None: (d / 'shader_drawn.tsv').write_text(drawn, encoding='utf-8')
        return CLS.programs_file(SimpleNamespace(ap=SimpleNamespace(env=env), g=SimpleNamespace(dir=d, table=lambda n: d / n), aw=d))

    def test_off_without_the_profile_key(self):
        with tempfile.TemporaryDirectory() as t: self.assertEqual(self.files(Path(t), ['DM_VK_ASYNC_PIPE=0']), {})

    def test_list_is_what_the_host_reads(self):
        with tempfile.TemporaryDirectory() as t: b = self.files(Path(t), ['DM_VK_PROGRAM_PREP=1'])['vk_programs.bin'].read_bytes()
        self.assertIn(f'#define PROGRAMS_MAGIC {struct.unpack("<I", b[:4])[0]:#x}u', (A / 'gfx_vk_exec_program_prep.inc').read_text(encoding='utf-8'))
        self.assertEqual(struct.unpack('<I10Q', b[4:]), (2, 1, 3, 0, 0, 0, 0xff, 2, 0, 0, 0))

    def test_drawn_pairs_go_first(self):   # also one without a pixel shader
        with tempfile.TemporaryDirectory() as t: b = self.files(Path(t), ['DM_VK_PROGRAM_PREP=1'], '# x\n0000000000000007\t0000000000000000\n0000000000000007\t0000000000000008\t40\t0\t1d8\n')['vk_programs.bin'].read_bytes()
        self.assertEqual(struct.unpack('<I10Q', b[4:]), (2, 7, 0, 0, 0, 0, 7, 8, 0x40, 0, 0x1d8))

    def test_late_progress_does_not_hold_the_game_again(self):
        front = (A / 'front_android.c').read_text(encoding='utf-8')
        run_c(self, '#include <assert.h>\n#include <stdatomic.h>\n#define LOG(...) ((void)0)\nstatic void hold_sync(void) {}\nstatic void dm_overlay_redraw(void) {}\n'
              'static _Atomic int g_prep, g_prep_bg;\nstatic int prep_held(void) { return atomic_load(&g_prep) && !atomic_load(&g_prep_bg); }\n'
              + csrc.between(front, 'void dm_prep_progress(int permille)', 'static void shake_sensor(int on);')
              + 'int main(void) { assert(dm_prep_shown() == -1); dm_prep_progress(0); assert(dm_prep_shown() == 0); dm_prep_progress(500); dm_prep_progress(400); assert(dm_prep_shown() == 500);\n'
                'dm_prep_progress(-1); dm_prep_progress(999); assert(dm_prep_shown() == -1 && dm_prep_background());\n'
                'dm_prep_progress(0); prep_later(); assert(dm_prep_shown() == -1 && dm_prep_background()); return 0; }\n')

    def test_programs_built_as_they_are_set(self):   # each pair once, whichever thread; a draw that meets one in work waits; one never set goes on at once
        inc = (A / 'gfx_vk_exec_program_prep.inc').read_text(encoding='utf-8')
        run_c(self, r'''
#define _GNU_SOURCE
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/resource.h>
#include "nvn_hmap.h"
#define VKLOG(...) ((void)0)
#define pthread_setname_np(...) ((void)0)
#define setpriority(...) ((void)0)
static uint64_t tick(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static uint64_t key64(const uint8_t k[8]) { uint64_t v = 0; for (int i = 0; i < 8; i++) v = v << 8 | k[i]; return v; }
static struct { void *pcache; } V = {(void *)1}; typedef struct { uint64_t key[3]; } pkey;
void (*g_nvn_on_program)(const uint8_t (*)[8], int);
int vk_shader_stage(uint64_t key) { return key >= 3000 ? -1 : key >= 2000 ? 1 : key >= 1000 ? 0 : 2; }
static _Atomic int built[1000], started, hold, masked;
static void program_build(uint64_t vs, uint64_t fs, uint32_t flip, const uint64_t um[2], uint64_t sm, int fdz) { assert(!um == (vs != 1020) && !sm && !fdz && fs == vs + 1000 && !flip); if (um) { assert(um[0] == 3 && um[1] == 8); masked++; } started++; while (hold) usleep(500); built[vs - 1000]++; }
''' + inc[inc.index('enum { PA_QUEUED = 1'):] + r'''
static void set(uint64_t a, uint64_t b, int n) { uint8_t k[6][8] = {0}; for (int i = 0; i < 8; i++) { k[0][i] = a >> (56 - 8 * i); k[1][i] = b >> (56 - 8 * i); } g_nvn_on_program(k, n); }
int main(void) {
    vk_program_ahead_init(); assert(!g_nvn_on_program); setenv("DM_VK_PROGRAM_AHEAD", "1", 1); vk_program_ahead_init(); assert(g_nvn_on_program);
    set(1000, 2000, 2); set(1000, 2000, 2); set(2001, 1001, 2); set(5, 2002, 2); set(3000, 2003, 2); set(1004, 2004, 1); assert(g_pa_n == 2);
    pkey t = {{1001, 2001, 0}}; program_ahead_take(&t); assert(g_pa_taken == 1);              // still queued: the replay thread's
    pkey u = {{1500, 2500, 0}}; program_ahead_take(&u); assert(!g_pa_waits);                  // never set
    uint64_t rows[2][5] = {{1020, 2020, 3, 8, 0}, {1021, 2021, 0, 0, 0}}; pa_masks(rows[0], 2, 5);   // a pair with integer views in the list is built with them
    hold = 1; program_ahead_start(); while (!started) usleep(500);
    pthread_t r; pkey w = {{1000, 2000, 0}}; pthread_create(&r, NULL, (void *(*)(void *))program_ahead_take, &w); while (!g_pa_waits) usleep(500);
    hold = 0; pthread_join(r, NULL); assert(built[0] == 1);
    for (int i = 10; i < 1000; i++) set(1000 + i, 2000 + i, 2);
    for (int i = 0; i < 2000; i++) { pthread_mutex_lock(&g_pa_mu); uint64_t n = g_pa_built; pthread_mutex_unlock(&g_pa_mu); if (n == 991) break; usleep(1000); }
    assert(built[0] == 1 && !built[1]); for (int i = 10; i < 1000; i++) assert(built[i] == 1);
    assert(masked == 1);
    return 0;
}
''')


if __name__ == '__main__': unittest.main()
