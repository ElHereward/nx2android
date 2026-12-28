"""Every timed guest sleep really sleeps: SleepThread(20000) came back at once (hle_thread.c dm_guest_sleep_ns)."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'nxnative/dm/host/hle_thread.c').read_text(encoding='utf-8')
HEAD = r'''
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <time.h>
typedef struct { _Atomic int sleeping; } thr_t;
static pthread_key_t g_keythr; static _Atomic int64_t g_bg_nap_ns; static _Atomic int g_sleep_once;
static int dm_thread_in_background(void) { return 0; }
static uint64_t now_ns(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec; }
static uint64_t guest_ns(void) { return now_ns(); }
static int dm_detclock_enabled(void) { return 0; }
static int bg_nap(int64_t ns) { (void)ns; return 0; }
'''
TAIL = r'''
int main(void) {
    static const int64_t t[] = {20000, 20001, 40000, 99999, 100000, 1000000};
    pthread_key_create(&g_keythr, NULL);
    for (unsigned i = 0; i < sizeof t / sizeof *t; i++) for (int k = 0; k < 20; k++) {
        uint64_t t0 = now_ns(); dm_guest_sleep_ns(t[i]); uint64_t d = now_ns() - t0;
        assert(d + 20000 >= (uint64_t)t[i] && d >= 15000);   /* sleep_precise may end up to 20 us early; none may return at once */
    }
    g_sleep_once = 1;   /* DM_SLEEP_ONCE: one call, never short */
    for (int k = 0; k < 20; k++) { uint64_t t0 = now_ns(); dm_guest_sleep_ns(1000000); assert(now_ns() - t0 >= 1000000); }
    return 0;
}
'''


def function(name):
    start = SOURCE.index(name)
    end = SOURCE.index('{', start) + 1
    depth = 1
    while depth:
        depth += (SOURCE[end] == '{') - (SOURCE[end] == '}')
        end += 1
    return SOURCE[start:end] + '\n'


class ShortSleep(unittest.TestCase):
    def test_no_sleep_returns_at_once(self):
        cc = shutil.which('cc')
        if not cc or os.name == 'nt':
            self.skipTest('needs a POSIX C compiler')
        code = function('static void sleep_precise(uint64_t dl) {') + function('void dm_guest_sleep_ns(int64_t ns) {')
        with tempfile.TemporaryDirectory() as td:
            src, exe = Path(td) / 't.c', Path(td) / 't'
            src.write_text(HEAD + code + TAIL, encoding='utf-8')
            subprocess.run([cc, '-std=gnu11', '-O1', str(src), '-o', str(exe), '-lpthread'], check=True)
            subprocess.run([str(exe)], check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
