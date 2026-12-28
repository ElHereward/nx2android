"""dm/android/compat/sha256.c against hashlib: the C rounds and, on an arm64 machine, the CPU's SHA-256 instructions"""
import hashlib, os, shutil, subprocess, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; COMPAT = ROOT / 'nxnative/dm/android/compat'
MAIN = '#include "sha256.c"\n#include <stdio.h>\n#include <stdlib.h>\nint main(int n, char **a) { static unsigned char b[1 << 20]; size_t k = fread(b, 1, sizeof b, stdin); CC_SHA256_CTX c; unsigned char m[32];\n' \
    '    size_t step = (size_t)atoi(a[1]); CC_SHA256_Init(&c); for (size_t i = 0; i < k; i += step) CC_SHA256_Update(&c, b + i, (CC_LONG)(k - i < step ? k - i : step)); CC_SHA256_Final(m, &c);\n' \
    '    for (int i = 0; i < 32; i++) printf("%02x", m[i]); return 0; }\n'

@unittest.skipUnless(shutil.which('cc') and os.name != 'nt', 'needs a C compiler')
class Sha256(unittest.TestCase):
    def test_every_length_and_step_as_hashlib(self):
        with tempfile.TemporaryDirectory() as t:
            src = Path(t) / 'm.c'; src.write_text(MAIN)
            for name, flags in (('best', []), ('c', ['-U__aarch64__'])):
                exe = Path(t) / name; subprocess.run(['cc', '-O2', f'-I{COMPAT}', f'-I{COMPAT / "include"}', *flags, str(src), '-o', str(exe)], check=True, capture_output=True)
                for n in (0, 1, 55, 56, 63, 64, 65, 119, 128, 1000, 70001):
                    data = bytes((i * 37 + n) & 255 for i in range(n))
                    for step in (1 << 20, 77):
                        got = subprocess.run([str(exe), str(step)], input=data, capture_output=True, check=True).stdout.decode()
                        self.assertEqual(got, hashlib.sha256(data).hexdigest(), (name, n, step))

if __name__ == '__main__': unittest.main()
