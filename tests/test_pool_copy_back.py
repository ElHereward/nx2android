"""A dropped pool's pages go back on anonymous memory with their contents (gfx_vk_core.c copy_back), also when the move over them fails, and leave the buffer's pages alone."""
from pathlib import Path
import subprocess
import tempfile
import unittest

import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402
import csrc  # noqa: E402


class PoolCopyBack(unittest.TestCase):
    @unittest.skipUnless(host_cc.posix(), 'a POSIX host C compiler is required (<sys/mman.h>, mkstemp)')
    def test_contents_kept(self):
        core = csrc.read('nxnative/dm/android/gfx_vk_core.c')
        harness = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#ifndef MREMAP_FIXED
#define MREMAP_MAYMOVE 1
#define MREMAP_FIXED 2
#endif
static int fail_move, moves;
static void *test_mremap(void *from, size_t n, size_t m, int flags, void *to) {   // (macOS has none: mapped and copied)
    assert(n == m && flags == (MREMAP_MAYMOVE | MREMAP_FIXED));
    if (fail_move) { munmap(to, n); return MAP_FAILED; }   // the kernel may have unmapped the target already
    moves++;
#ifdef __linux__
    return mremap(from, n, n, flags, to);
#else
    if (mmap(to, n, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED, -1, 0) != to) return MAP_FAILED;
    memcpy(to, from, n); munmap(from, n); return to;
#endif
}
#define mremap test_mremap
static uint64_t gone;   // a page the game has unmapped: never read
int64_t dm_alias_unmapped(uint64_t a, size_t n) { return gone && gone < a + n && a < gone + (uint64_t)sysconf(_SC_PAGESIZE); }   // (the whole host page: 16 KB on a Mac)
FUNCTIONS
int main(void) {
    size_t pg = (size_t)sysconf(_SC_PAGESIZE), n = 8 * pg;
    for (int k = 0; k < 4; k++) {   // bit 0: the move fails; bit 1: a page is unmapped
        char path[] = "/tmp/nx2a-pool-XXXXXX"; int fd = mkstemp(path); assert(fd >= 0 && !unlink(path) && !ftruncate(fd, (off_t)n));
        uint8_t *mem = mmap(NULL, n, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0), *file = mmap(NULL, n, PROT_READ, MAP_SHARED, fd, 0);
        assert(mem != MAP_FAILED && file != MAP_FAILED);
        for (size_t i = 0; i < n; i++) mem[i] = (uint8_t)(i * 7 + i / pg + 1);
        fail_move = k & 1; gone = k & 2 ? (uint64_t)(uintptr_t)mem + 3 * pg : 0; moves = 0;
        if (gone) assert(!mprotect(mem + 3 * pg, pg, PROT_NONE));
        copy_back(mem, n);
        assert(moves == !fail_move);
        for (size_t i = 0; i < n; i++) assert(mem[i] == (gone && i / pg == 3 ? 0 : (uint8_t)(i * 7 + i / pg + 1)));
        memset(mem, 0xee, n);   // writable, and no longer the buffer's pages
        for (size_t i = 0; i < n; i++) assert(file[i] == (uint8_t)(i * 7 + i / pg + 1));
        munmap(mem, n); munmap(file, n); close(fd);
    }
    return 0;
}
'''.replace('FUNCTIONS', csrc.function(core, 'static void copy_guest(') + csrc.function(core, 'static void copy_back('))
        with tempfile.TemporaryDirectory(prefix='nx2a-pool-') as tmp:
            c, exe = Path(tmp) / 'check.c', Path(tmp) / 'check'
            c.write_text(harness, encoding='utf-8')
            subprocess.run(['cc', '-std=gnu11', '-Wall', '-Wextra', '-Werror', str(c), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True, timeout=30)


if __name__ == '__main__':
    unittest.main()
