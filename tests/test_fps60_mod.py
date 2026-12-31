"""60 fps by a speed mod: porter/fps60_mod.py turns a mod's patches into the data pack's fps60/ folder, and nxnative/dm/host/hle_fps60_mod.c uses it when the player
chose 60 fps, whole or not at all. The module, the mod and the files are synthetic, not game content."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'tests')); sys.path.insert(0, str(REPO))
from porter import datapack, fps60_mod   # noqa: E402

BID = 'ab' * 16
NOP, RET, MOV_X18 = bytes.fromhex('1f2003d5'), bytes.fromhex('c0035fd6'), bytes.fromhex('f20301aa')   # nop, ret, mov x18, x1


def sha(b): return hashlib.sha256(b).hexdigest()
def ips(records, magic=b'IPS32', width=4, end=b'EEOF'): return magic + b''.join(o.to_bytes(width, 'big') + len(d).to_bytes(2, 'big') + d for o, d in records) + end


class Port(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.t = Path(t.name)
        self.patched = self.t / 'mods'; self.patched.mkdir()
        (self.patched / 'main.patched.bin').write_bytes(NOP * 8 + bytes(range(32)))   # 0x20 bytes of code, then data
        (self.patched / 'main.fixups.tsv').write_text(f'# PATCH_OFF\t0x1000\n# TEXT_END\t0x20\n# BUILD_ID\t{BID}\n', encoding='utf-8')
        (self.patched / 'main.sites.tsv').write_text('0x8\tx18\n0x10\tW\t0x18\n', encoding='utf-8')
        self.own = b'0123456789'

    def mod(self, code, extra=''):
        ow, raw = ips([(2, b'XY')], b'PATCH', 3, b'EOF'), b'table'
        files = {'m.ips': code, 'p.ips': ow, 'a b.bin': raw}
        p = self.t / 'fps60_mod.tsv'
        p.write_text(f'# a mod\ncredit\tsomeone, CC\nurl\thttps://example.invalid/r/\nmain\t{BID}\tm.ips\t{sha(code)}\nromfs\tB/t.bin\ta b.bin\t{sha(raw)}\n'
                     f'romfs_ips\tP/s.pack\tp.ips\t{sha(ow)}\t{sha(b"0123456789")}\t{sha(b"01XY456789")}\nenv\tDM_VK_CB_DRAWS=128\n{extra}', encoding='utf-8')
        def get(url): self.assertTrue(url.startswith('https://example.invalid/r/')); return files[url[len('https://example.invalid/r/'):].replace('%20', ' ')]
        return fps60_mod.Mod(p), get

    def build(self, code, extra='', get=None):
        m, g = self.mod(code, extra)
        return fps60_mod.build(m, self.patched, lambda n: self.own, self.t / 'out', self.t / 'cache', get or g)

    def test_folder(self):
        self.assertEqual(self.build(ips([(0x124, b'\xaa\xbb'), (0x100, RET), (0x104, RET)])), 3)   # offsets count the NSO header
        out = self.t / 'out'
        self.assertEqual((out / 'main.tsv').read_text(), '# ROWS 3\n0x0\t1f2003d5\tc0035fd6\n0x4\t1f2003d5\tc0035fd6\n0x24\t0405\taabb\n')
        self.assertEqual((out / 'romfs/P/s.pack').read_bytes(), b'01XY456789'); self.assertEqual((out / 'romfs/B/t.bin').read_bytes(), b'table')
        self.assertEqual((out / 'env.txt').read_text(), 'DM_VK_CB_DRAWS=128\n')
        def gone(url): raise OSError('no network')
        shutil.rmtree(out); self.assertEqual(self.build(ips([(0x124, b'\xaa\xbb'), (0x100, RET), (0x104, RET)]), get=gone), 3)   # a second port takes the files it has

    def test_refused(self):
        ok = ips([(0x100, RET)])
        for code, what in ((ips([(0x108, RET)]), 'rewriter replaced'), (ips([(0x114, RET)]), 'rewriter replaced'), (ips([(0x100, MOV_X18)]), 'have to rewrite'),
                           (ips([(0x102, RET)]), 'whole instruction'), (ips([(0x13f, b'ab')]), 'outside main'), (ips([(0x100, RET), (0x100, NOP)]), 'two patches')):
            with self.subTest(what), self.assertRaisesRegex(fps60_mod.Unusable, what): self.build(code)
        with self.assertRaisesRegex(fps60_mod.Unusable, 'not the file'): self.build(ok, get=lambda url: b'other')
        self.own = b'another version'
        with self.assertRaisesRegex(fps60_mod.Unusable, 'own file'): self.build(ok)
        self.own = b'0123456789'; f = self.patched / 'main.fixups.tsv'; f.write_text(f.read_text().replace(BID, 'cd' * 16), encoding='utf-8')
        with self.assertRaisesRegex(fps60_mod.Unusable, 'no patch for main build'): self.build(ok)
        self.assertFalse((self.t / 'out').exists())   # nothing half made
        with self.assertRaises(ValueError): self.mod(ok, 'env\tDM_NO_SUCH_SWITCH=1\n')

    def test_profiles_and_pack(self):
        for p in (REPO / 'nxnative/dm/games').glob('*/' + fps60_mod.FILE): self.assertTrue(fps60_mod.of(p.parent.name).url.startswith('https://'))   # every profile's reads
        self.assertIsNone(fps60_mod.of('0100000000000000')); self.assertIn(fps60_mod.FOLDER, datapack.OWNED)
        self.assertEqual(fps60_mod.env('/f'), ['DM_FPS_CHOICE=1', 'DM_FPS_TARGET=30', 'DM_FPS60_MOD=/f/fps60'])


    def test_installed_app(self):   # porter host: the mod for an app ported before its profile had one, from the device's own files
        from unittest import mock
        from porter import host
        m, get = self.mod(ips([(0x100, RET)])); dev = {f'/f/mods/{p.name}': p.read_bytes() for p in self.patched.iterdir()} | {'/sd/rom/P/s.pack': self.own}
        class Adb:
            env, pushed = 'A=1\nDM_ROMFS=/sd/rom\n', {}
            def read_text(self, p): return self.env
            def shell(self, *a, **k): return ''
            def run(self, _, src, dst, **k): Path(dst).write_bytes(dev[src])
            def push_file(self, f, dst): self.pushed[dst] = Path(f).read_bytes()
        def add(adb):
            with tempfile.TemporaryDirectory() as t, mock.patch.object(fps60_mod, 'of', return_value=m), mock.patch.object(fps60_mod, 'download', get), \
                 mock.patch.object(fps60_mod.build, '__defaults__', (get,)): return host.add_fps60(adb, 'p', '0' * 16, '/f', Path(t))
        a = Adb(); self.assertTrue(add(a))
        self.assertEqual(set(a.pushed), {'/f/env.txt', '/f/fps60/main.tsv', '/f/fps60/env.txt', '/f/fps60/romfs/P/s.pack', '/f/fps60/romfs/B/t.bin'})
        self.assertEqual(a.pushed['/f/env.txt'].decode(), 'A=1\nDM_ROMFS=/sd/rom\nDM_FPS_CHOICE=1\nDM_FPS_TARGET=30\nDM_FPS60_MOD=/f/fps60\n')
        a = Adb(); a.pushed = {}; a.env = 'DM_FPS60_MOD=/f/fps60\n'; self.assertFalse(add(a)); self.assertEqual(a.pushed, {})   # there already
        a.env = 'DM_ROMFS_ZSTD=1\n'; self.assertFalse(add(a)); self.assertEqual(a.pushed, {})


HARNESS = r'''
#include "hle_fps60_mod.c"
#include <assert.h>
int main(int argc, char **argv) {
    uint8_t img[64], was[64]; for (int i = 0; i < 64; i++) img[i] = was[i] = (uint8_t)i;
    (void)argc; setenv("DM_ROMFS_OVERLAY", "/player", 1);
    dm_fps60_mod_load(img, sizeof img); assert(!memcmp(img, was, 64));                     // no mod in the pack
    setenv("DM_FPS60_MOD", argv[1], 1); setenv("DM_FPS_TARGET", "30", 1);
    dm_fps60_mod_load(img, sizeof img); assert(!memcmp(img, was, 64) && !dm_fps60_mod_active() && !getenv("DM_PRESENT_INTERVAL"));   // 30: untouched
    setenv("DM_FPS_TARGET", "60", 1); dm_fps60_mod_load(img, sizeof img);
    if (argv[2][0] == '0') { assert(!memcmp(img, was, 64) && !dm_fps60_mod_active() && !getenv("DM_PRESENT_INTERVAL") && !getenv("DM_X") && !strcmp(getenv("DM_ROMFS_OVERLAY"), "/player")); return 0; }
    assert(dm_fps60_mod_active() && img[4] == 0xaa && img[5] == 0xbb && img[63] == 0xcc && img[6] == 6);
    char ov[600]; snprintf(ov, sizeof ov, "%s/romfs:/player", argv[1]); assert(!strcmp(getenv("DM_ROMFS_OVERLAY"), ov));
    assert(!strcmp(getenv("DM_PRESENT_INTERVAL"), "display") && !strcmp(getenv("DM_ADAPTIVE_FPS"), "0") && !strcmp(getenv("DM_X"), "a=b"));
    return 0;
}
'''


@unittest.skipIf(sys.platform == 'win32' or not (shutil.which('cc') or shutil.which('clang')), 'needs a C compiler and setenv')
class Host(unittest.TestCase):
    def test_all_or_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); (t / 'h.c').write_text(HARNESS, encoding='utf-8'); exe = t / 'h'
            subprocess.run([shutil.which('cc') or 'clang', '-Wall', '-Werror', '-fsanitize=address,undefined', f'-I{REPO / "nxnative/dm/host"}', str(t / 'h.c'), '-o', str(exe)], check=True)
            good = '# ROWS 2\n0x4\t0405\taabb\n0x3f\t3f\tcc\n'
            for i, (rows, romfs, used) in enumerate(((good, 1, 1), (good, 0, 0), (good.replace('ROWS 2', 'ROWS 3'), 1, 0), (good.replace('\t3f\t', '\t3e\t'), 1, 0),
                                                     (good.replace('0x3f\t3f\tcc', '0x3f\t3f40\tccdd'), 1, 0), (good.replace('cc', 'c'), 1, 0), (None, 1, 0), ('', 1, 0))):
                with self.subTest(i):
                    d = t / f'm{i}'; d.mkdir()
                    if romfs: (d / 'romfs').mkdir()
                    if rows is not None: (d / 'main.tsv').write_text(rows, encoding='utf-8')
                    (d / 'env.txt').write_text('# x\nDM_X=a=b\n', encoding='utf-8')
                    r = subprocess.run([str(exe), str(d), str(used)], capture_output=True, text=True)
                    self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual('[RED]' in r.stderr, not used)


if __name__ == '__main__': unittest.main()
