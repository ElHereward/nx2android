"""Threads that ask for the add-on content while the first query still reads DM_AOC_DIR get the whole list (hle_misc.c aoc_load)."""
from pathlib import Path
import os
import re
import shutil
import subprocess
import tempfile
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'nxnative/dm/host/hle_misc.c').read_text(encoding='utf-8')
HEAD = r'''
#include <assert.h>
#include <dirent.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#define LOG(...) ((void)0)
static struct dirent *slow_readdir(DIR *d);
#define readdir slow_readdir
'''
TAIL = r'''
#undef readdir
static pthread_t late[4]; static int got[4]; static _Atomic int scans;
static void *ask(void *p) { aoc_load(); *(int *)p = g_naoc; return NULL; }
static struct dirent *slow_readdir(DIR *d) {   /* the others ask before the first entry is read */
    if (!scans++) { for (int i = 0; i < 4; i++) assert(!pthread_create(&late[i], NULL, ask, &got[i])); usleep(100000); }
    return readdir(d);
}
int main(void) {
    aoc_load(); assert(g_naoc == 3);
    for (int i = 0; i < 4; i++) { pthread_join(late[i], NULL); assert(got[i] == 3); }
    assert(g_naoc == 3 && g_aoc[0] == 1 && g_aoc[1] == 2 && g_aoc[2] == 10);
    return 0;
}
'''


class AocListOnce(unittest.TestCase):
    def test_threads_during_the_scan(self):
        cc = shutil.which('cc')
        if not cc or os.name == 'nt':
            self.skipTest('needs a POSIX C compiler')
        code = SOURCE[re.search(r'^enum \{ AOC_MAX', SOURCE, re.M).start():SOURCE.index('// On the big host stack: the first query lists DM_AOC_DIR')]
        with tempfile.TemporaryDirectory() as td:
            for name in ('1', '2', '10', '2.img', 'notes'):
                (Path(td) / 'aoc' / name).mkdir(parents=True)
            src, exe = Path(td) / 't.c', Path(td) / 't'
            src.write_text(HEAD + code + TAIL, encoding='utf-8')
            subprocess.run([cc, '-std=gnu11', '-O1', str(src), '-o', str(exe), '-lpthread'], check=True)
            env = {k: v for k, v in os.environ.items() if k != 'DM_AOC_OWNED'}
            subprocess.run([str(exe)], check=True, env={**env, 'DM_AOC_DIR': str(Path(td) / 'aoc')}, timeout=30)


if __name__ == '__main__':
    unittest.main()
