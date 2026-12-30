# The texture budget past its default (gfx_vk_budget.c budget_room): as far as the device's free memory goes, with a reserve left to it
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

SRC = (Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_budget.c').read_text(encoding='utf-8')
MAIN = r"""
#define MB(x) ((uint64_t)(x) << 20)
#define CHECK(c) do { if (!(c)) { printf("line %d: %s\n", __LINE__, #c); return 1; } } while (0)
int main(void) {
    CHECK(budget_room(MB(2048), MB(2048), 0) == MB(2048));                             // free memory unknown: the default
    CHECK(budget_room(MB(2048), MB(2048), RESERVE_MB << 10) == MB(2048));               // nothing past the reserve
    CHECK(budget_room(MB(2048), MB(2048), (RESERVE_MB + 500) << 10) == MB(2548));       // what is free past it
    CHECK(budget_room(MB(2048), MB(2500), (RESERVE_MB - 100) << 10) == MB(2500));       // memory ran low: no further, older ones go for new ones
    CHECK(budget_room(MB(2048), MB(1000), (RESERVE_MB + 100) << 10) == MB(2048));       // never under the default
    uint64_t most = budget_room(MB(2048), MB(2900), 8000u << 10); CHECK(most <= MB(6144) && most > MB(6143));
    puts("ok"); return 0;
}
"""


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class VkImageBudget(unittest.TestCase):
    def test_it_grows_with_free_memory(self):
        consts = re.search(r'^enum \{ KEEP = .*?\};', SRC, re.M)[0]
        fn = re.search(r'^static uint64_t budget_room\(.*?^\}', SRC, re.M | re.S)[0]
        with tempfile.TemporaryDirectory() as d:
            c = Path(d, 't.c'); c.write_text('#include <stdint.h>\n#include <stdio.h>\n' + consts + '\n' + fn + MAIN, encoding='utf-8'); exe = Path(d, 't')
            r = subprocess.run(['cc', '-O1', '-Wall', '-Werror', str(c), '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            r = subprocess.run([str(exe)], capture_output=True, text=True); self.assertEqual((r.returncode, r.stdout), (0, 'ok\n'))


if __name__ == '__main__': unittest.main()
