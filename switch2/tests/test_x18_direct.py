"""For Android the rewriter leaves the guest's x18 in the register (patch_nso.py X18_DIRECT); for Darwin, and with DM_X18=slot, every instruction that names it goes through slot K18.
The rewriter runs on a small synthetic module. No game files are needed."""
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / 'nxnative/dm/tools'
sys.path[:0] = [str(TOOLS), str(TOOLS / 'tests')]
from test_nso_match import image

LDAXR, STLXR = 0x885ffc00 | 1 << 5 | 18, 0x8800fc00 | 2 << 16 | 1 << 5 | 18   # w18 inside an exclusive window
CODE = [0x2a0803f2,                        # mov w18, w8
        0x4a120210,                        # eor w16, w16, w18
        0xd4000001 | 0x0b << 5,            # svc #0xb
        0xd53be040 | 18,                   # mrs x18, cntvct_el0
        LDAXR, STLXR, 0x35000000 | (-2 & 0x7ffff) << 5 | 2,   # cbnz w2, the load
        0xcb3263ff,                        # sub sp, sp, x18
        0xd65f03c0]


def rewrite(**env):
    raw = image({0x100: CODE}); raw[0x1100:0x111c] = raw[0x20:0x3c]
    struct.pack_into('<I', raw, 4, 0x1100); struct.pack_into('<ii', raw, 0x1110, 0x3000 - 0x1100, 0x300c + 8 - 0x1100)
    raw[0x10:0x14] = b'NRO0'; struct.pack_into('<I', raw, 0x18, len(raw)); struct.pack_into('<6I', raw, 0x20, 0, 0x1000, 0x1000, 0x2000, 0x3000, 0x1000); struct.pack_into('<I', raw, 0x38, 0)
    base = {k: v for k, v in os.environ.items() if k not in ('DM_X18', 'DM_TARGET')}
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / 'input.nro'; src.write_bytes(raw)
        run = subprocess.run([sys.executable, str(TOOLS / 'patch_nso.py'), str(src), tmp, 'nro0'], env=base | {'DM_GAME': '', 'DM_REWRITE_J': '1'} | env, capture_output=True, text=True)
        assert run.returncode == 0, run.stdout + run.stderr
        out = Path(tmp)
        rows = [tuple(l.split('\t')[:2]) for l in (out / 'nro0.sites.tsv').read_text().splitlines()]
        return struct.unpack_from(f'<{len(CODE)}I', (out / 'nro0.patched.bin').read_bytes(), 0x100), rows, (out / 'nro0.fixups.tsv').read_text()


class X18Direct(unittest.TestCase):
    def test_android_keeps_the_register(self):
        words, rows, fix = rewrite(DM_TARGET='android')
        self.assertEqual([k for _, k in rows], ['svc', 'cntvct', 'sp_align'])
        self.assertEqual([i for i, (a, b) in enumerate(zip(words, CODE)) if a != b], [2, 3, 7])   # only the gates and the stack step; the exclusive window runs in place
        self.assertIn('# X18_DIRECT\t0x1\n', fix)

    def test_the_slot_where_the_system_owns_it(self):
        for env in ({'DM_TARGET': 'apple'}, {'DM_TARGET': 'apple', 'DM_X18': 'direct'}, {'DM_TARGET': 'android', 'DM_X18': 'slot'}):
            with self.subTest(env):
                words, rows, fix = rewrite(**env)
                self.assertIn(('0x100', 'x18'), rows); self.assertIn(('0x104', 'x18'), rows); self.assertIn(('0x110', 'W'), rows); self.assertIn(('0x11c', 'x18'), rows)
                self.assertNotEqual(words[0], CODE[0]); self.assertNotIn('X18_DIRECT', fix)

    def test_an_unknown_setting_is_refused(self):
        with self.assertRaises(AssertionError): rewrite(DM_TARGET='android', DM_X18='maybe')


if __name__ == '__main__': unittest.main()
