"""Which game threads run first, and on which CPUs (dm/android/guest_sched.inc: DM_LEAD_NICE, DM_GUEST_CPUS, DM_LEAD_CPUS), with the system calls replaced by a table."""
from pathlib import Path
import shutil, subprocess, sys, tempfile, unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402
INC = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/guest_sched.inc'

CODE = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <sys/resource.h>
static int64_t g_t = 1; static int64_t perf_now(void) { return g_t; }
#define LOG(...) ((void)0)
#define CLOCK_BOOTTIME CLOCK_MONOTONIC
typedef uint32_t set_t; 
#define cpu_set_t set_t
#undef CPU_ZERO
#undef CPU_SET
#define CPU_ZERO(s) (*(s) = 0)
#define CPU_SET(c, s) (*(s) |= 1u << (c))
enum { N = 5 };   // 0 the main thread, 1 a worker on core 0 that spins, 2 a background thread on core 0, 3 a thread on core 1, 4 one with several cores
static struct { int core, prio, nice; uint32_t cpus; int64_t cpu; } T[N] = {{0, 44, -10, ~0u}, {0, 40, -10, ~0u}, {0, 50, 4, ~0u}, {1, 44, -10, ~0u}, {-1, 44, -10, ~0u}};
static int alive = N; static uint32_t self_cpus;
int dm_guest_threads(int *tid, int *core, int *prio, int cap) { for (int i = 0; i < alive; i++) { tid[i] = 100 + i; core[i] = T[i].core; prio[i] = T[i].prio; } (void)cap; return alive; }
#define getpriority(w, id) (T[(id) - 100].nice)
#define setpriority(w, id, n) (T[(id) - 100].nice = (n), 0)
#define sched_setaffinity(id, n, s) ((id) ? (T[(id) - 100].cpus = *(s)) : (self_cpus = *(s)), 0)
static int fake_clock(clockid_t c, struct timespec *t) { int i = (int)(~(unsigned)c >> 3) - 100; int64_t v = i >= 0 && i < N ? T[i].cpu : 0; t->tv_sec = v / 1000000000; t->tv_nsec = v % 1000000000; return 0; }
#define clock_gettime fake_clock
static const char *g_caps; static FILE *caps(const char *p) { int c = atoi(strstr(p, "/cpu/cpu") + 8); if (c >= (int)strlen(g_caps)) return NULL; FILE *f = tmpfile(); fputs(g_caps[c] == 'L' ? "280" : g_caps[c] == 'M' ? "855" : "1024", f); rewind(f); return f; }
#define fopen(p, m) caps(p)
#include "INC"
#undef clock_gettime
static void second(double busy1) { g_t += 1000000001; T[0].cpu += 300000000; T[1].cpu += (int64_t)(busy1 * 1e9); guest_sched(0); }
int main(int argc, char **argv) {
    (void)argc; g_caps = argv[1]; uint32_t fast = (uint32_t)strtoul(argv[2], NULL, 0);
    guest_sched(0); second(.9); for (int i = 0; i < N; i++) assert(T[i].nice == (i == 2 ? 4 : -10) && T[i].cpus == ~0u);   // nothing set: nothing touched
    setenv("DM_LEAD_NICE", "-14", 1); setenv("DM_GUEST_CPUS", "fast", 1); second(.9); second(.9);
    assert(T[0].nice == -14 && T[1].nice == -10 && T[2].nice == 4 && T[3].nice == -10 && T[4].nice == -10);   // the spinning one, the background one and other cores keep theirs
    for (int i = 0; i < N; i++) assert(T[i].cpus == (fast ? fast : ~0u));
    second(.2); assert(T[1].nice == -14); second(.55); assert(T[1].nice == -14); second(.7); assert(T[1].nice == -10);   // hysteresis
    T[0].nice = -10; second(.7); assert(T[0].nice == -14);   // the game set its priority anew
    setenv("DM_LEAD_CPUS", "0x80", 1); guest_sched(1); assert(T[0].cpus == 0x80 && T[3].cpus == (fast ? fast : ~0u));
    unsetenv("DM_LEAD_NICE"); unsetenv("DM_GUEST_CPUS"); unsetenv("DM_LEAD_CPUS"); alive = 4; guest_sched(1);
    assert(T[0].nice == -10 && T[0].cpus == ~0u && T[3].cpus == ~0u); second(.1); assert(T[0].nice == -10 && g_ngs == 4);
    return 0;
}
'''


@unittest.skipUnless(shutil.which('cc'), 'C compiler required')
@unittest.skipUnless(host_cc.posix(), 'a POSIX host C compiler is required')
class GuestSched(unittest.TestCase):
    def test_rule(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / 't.c'; exe = Path(d) / 't'; c.write_text(CODE.replace('INC', str(INC)), encoding='utf-8')
            p = subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-w', str(c), '-o', str(exe)], capture_output=True, text=True, timeout=60); self.assertEqual(p.returncode, 0, p.stderr)
            # 3 little + 4 middle + 1 fast (Snapdragon 8 Gen 2); all alike; only two fast ones: no limit, they would queue
            for caps, mask in (('LLLMMMMX', '0xf8'), ('XXXXXXXX', '0'), ('LLLLLLXX', '0')):
                with self.subTest(caps=caps): p = subprocess.run([str(exe), caps, mask], capture_output=True, text=True, timeout=20); self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == '__main__': unittest.main()
