"""The ARM32 to AArch64 translator (nxnative/dm/tools/arm32_xlate.c): t_arm32_xlate.c runs translated code on this computer's cpu and checks registers, flags and memory."""
import platform
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DM = Path(__file__).resolve().parents[1] / 'nxnative/dm'


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class Xlate(unittest.TestCase):
    def test_compiles_everywhere(self):
        """Plain C: the porter builds it with the player's compiler, or the bundle brings it built."""
        with tempfile.TemporaryDirectory() as t:
            subprocess.run(['cc', '-O1', '-w', f'-I{DM / "host"}', DM / 'tools/arm32_xlate.c', '-o', Path(t) / 'x'], check=True)

    @unittest.skipUnless(sys.platform == 'darwin' and platform.machine() == 'arm64', 'runs AArch64 code on an Apple computer')
    def test_translated_code(self):
        with tempfile.TemporaryDirectory() as t:
            x, e = Path(t) / 'x', Path(t) / 't'
            subprocess.run(['cc', '-O2', '-w', f'-I{DM / "host"}', DM / 'tools/arm32_xlate.c', '-o', x], check=True)
            subprocess.run(['cc', '-O1', '-w', f'-I{DM / "host"}', DM / 'host/tests/t_arm32_xlate.c', DM / 'host/arm32_entry.S', '-o', e], check=True)
            r = subprocess.run([e, x], capture_output=True, text=True, cwd=t)
            self.assertEqual(r.returncode, 0, (r.stdout + r.stderr)[-2000:])
            self.assertIn('ALL ARM32 TRANSLATOR HARDWARE TESTS PASSED', r.stdout)


if __name__ == '__main__':
    unittest.main()
