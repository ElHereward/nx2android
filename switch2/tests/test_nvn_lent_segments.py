"""When a command memory segment the host lends is given back (hle_nvn.c hostseg_take, hostseg_written).

Outdoors in Pokémon Pokopia the app ended at the 1 GB cap, 80 s after one recording had gone on in a lent
segment: the next recording, begun but still empty, counted as being in that segment, so the memory the
game then added counted as overlapping it, and it got a new segment, as did every recording after it. An
empty recording overlaps nothing now (rec_overlaps). Beside it the rule for giving back: a segment is
free when another recording writes over the bytes its own recording has in the game's memory, or tries to
(the rule of seedds/nxnative 0d1037875 and 0e409ed8a), not when the game merely grants memory there.
"""
from pathlib import Path
import re, shutil, subprocess, tempfile, unittest
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402
ROOT = Path(__file__).resolve().parents[1]
NVN = ROOT / 'nxnative/dm/gfx/nvn'

CODE = r'''
#define _GNU_SOURCE
#include <assert.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#define LOG(...) ((void)0)
#define NVN(name, ret, ...) static ret name(__VA_ARGS__)
#define CB(c) ((cmd_t *)(c))
#define NVN_COMMAND_BUFFER_MEMORY_EVENT_OUT_OF_COMMAND_MEMORY 0
#define NVN_COMMAND_BUFFER_MEMORY_EVENT_OUT_OF_CONTROL_MEMORY 1
static void die(const char *f, ...) { fprintf(stderr, "die: %s\n", f); abort(); }
typedef void NVNcommandBuffer; typedef void NVNmemoryPool; typedef void NVNdevice; typedef uint64_t NVNcommandHandle;
typedef void (*PFNNVNCOMMANDBUFFERMEMORYCALLBACKPROC)(NVNcommandBuffer *, int, size_t, void *);
typedef struct { uint8_t *mem; } pool_t; typedef struct { uint32_t op, size; } op_hdr;
static struct { uint64_t hostseg, waste, grants, grant_bytes, grant_min, grant_max, cbs, bytes, recs; } g_cs;
static pthread_mutex_t g_cs_mu = PTHREAD_MUTEX_INITIALIZER; static int cs_on(void) { return 0; }
static uint64_t g_frame; uint64_t dm_nvn_frame_count(void) { return g_frame; }
static void put_hdr(uint8_t *p, uint32_t op, uint32_t size) { op_hdr h = {op, size}; memcpy(p, &h, sizeof h); }
static uint8_t *align8(uint8_t *p) { return (uint8_t *)(((uintptr_t)p + 7) & ~(uintptr_t)7); }
OBJ
SRC
static _Alignas(4096) uint8_t ring[1 << 20]; static pool_t pool = { ring }; static uint8_t ctl[4096];
static cmd_t a, b, x;
static void add(cmd_t *c, long off, size_t n) { nvnCommandBufferAddCommandMemory(c, &pool, off, n); }
static void begin(cmd_t *c) { nvnCommandBufferAddControlMemory(c, ctl, sizeof ctl); nvnCommandBufferBeginRecording(c); }
static void records(cmd_t *c, int n, uint32_t size) { while (n--) cmd_alloc(c, size); }
static uint8_t *lent(const cmd_t *c) { for (int i = 0; i < g_nhostseg; i++) if (c->end == g_hostseg[i].mem + g_hostseg[i].n) return g_hostseg[i].mem; return NULL; }
static int busy(const uint8_t *m) { for (int i = 0; i < g_nhostseg; i++) if (g_hostseg[i].mem == m) return g_hostseg[i].busy; return -1; }
int main(void) {
    // Pokopia begins a recording and then adds its memory. Once, in frame 0, memory added in the middle of a recording begins inside it: that recording goes on in a lent segment ...
    for (g_frame = 0; g_frame < 6000; g_frame++) {
        begin(&a); add(&a, 0, sizeof ring); records(&a, 10, 64);
        if (!g_frame) { add(&a, 0x27c, sizeof ring - 0x27c); assert(lent(&a)); uint8_t *own = lent(&a); records(&a, 5000, 64); assert(lent(&a) != own && busy(own) == 1); }   // its own next one does not take the first
        else assert(!lent(&a));   // ... and the ones after it are in the game's memory again
        nvnCommandBufferEndRecording(&a);
    }
    // the same in every frame: the segments come back
    for (; g_frame < 9000; g_frame++) { begin(&a); add(&a, 0, sizeof ring); records(&a, 10, 64); add(&a, 0x27c, sizeof ring - 0x27c); records(&a, 5000, 64); assert(lent(&a)); nvnCommandBufferEndRecording(&a); }
    assert(g_nhostseg <= 4);
    // A grant is not a write: b's grant reaches over a's bytes, b writes beside them, and a's segment stays a's
    add(&a, 0x20000, 64); begin(&a); records(&a, 40, 24); nvnCommandBufferEndRecording(&a); uint8_t *sa = lent(&a); assert(sa && busy(sa) == 1);
    add(&b, 0x1fe00, 1024); begin(&b); records(&b, 1, 24); nvnCommandBufferEndRecording(&b); assert(busy(sa) == 1);
    add(&x, 0x40000, 64); begin(&x); records(&x, 40, 24); nvnCommandBufferEndRecording(&x); assert(lent(&x) && lent(&x) != sa);
    // a recorded again in place: its old segment is free, and the next overflow takes it
    add(&a, 0x20000, 64); begin(&a); records(&a, 1, 24); nvnCommandBufferEndRecording(&a); assert(busy(sa) == 0);
    // a first record larger than the block it is given (1 KB blocks, 1,400 bytes): the next recording there frees the last one's segment
    int n = g_nhostseg;
    for (int i = 0; i < 3000; i++) { add(&a, 0x60000, 1024); begin(&a); records(&a, 2, 1400); nvnCommandBufferEndRecording(&a); }
    assert(g_nhostseg <= n + 1);
    int held = 0; for (int i = 0; i < g_nhostseg; i++) held += g_hostseg[i].busy; assert(held == g_hostseg_held);
    return 0;
}
'''


class LentSegments(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'C compiler required')
    @unittest.skipUnless(host_cc.posix(), 'a POSIX host C compiler is required')
    def test_segments_come_back(self):
        obj = (NVN / 'nvn_obj.h').read_text(encoding='utf-8'); src = (NVN / 'hle_nvn.c').read_text(encoding='utf-8')
        ctl = '\n'.join(l for l in obj.splitlines() if l.startswith(('enum { CTL_CHUNK', '#define CTL_', 'static inline uint64_t ctl_e(')))
        end = obj.index('} cmd_t;'); cmd = obj[obj.rindex('typedef struct {', 0, end):end] + '} cmd_t;\n'
        body = src[src.index('static void ctl_chunk_close(cmd_t *o);'):src.index('NVN(nvnCommandBufferIsRecording')]
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / 't.c'; exe = Path(d) / 't'
            c.write_text(CODE.replace('OBJ', ctl + '\n' + cmd).replace('SRC', body), encoding='utf-8')
            p = subprocess.run(['cc', '-std=gnu11', '-O1', '-g', '-w', str(c), '-o', str(exe), '-lpthread'], capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 0, p.stderr)
            p = subprocess.run([str(exe)], capture_output=True, text=True, timeout=30); self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == '__main__':
    unittest.main()
