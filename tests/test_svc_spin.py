"""DM_SVC_SPIN: 0 never, 1 (and unset) always, 2 only while the picture is held above 30 fps."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

SOURCE = (Path(__file__).resolve().parents[1] / 'nxnative/dm/host/hle_thread.c').read_text(encoding='utf-8')


class SvcSpin(unittest.TestCase):
    def test_the_choice(self):
        cc = shutil.which('cc')
        if not cc:
            self.skipTest('needs a C compiler')
        func = re.search(r'static int spin_wanted\(.*', SOURCE)[0]
        with tempfile.TemporaryDirectory() as td:
            src, exe = Path(td) / 't.c', Path(td) / 't.exe'
            src.write_text('#include <assert.h>\n#include <stdlib.h>\n' + func + '''
int main(void) {
    assert(spin_wanted(0, 0) && spin_wanted("", 33.3) && spin_wanted("1", 33.3) && !spin_wanted("0", 16.7));
    assert(spin_wanted("2", 16.7) && spin_wanted("2", 25.0) && !spin_wanted("2", 33.3) && !spin_wanted("2", 50.0));
    assert(spin_wanted("2", 0));   /* before the first present: loading, not held */
    return 0;
}
''', encoding='utf-8')
            subprocess.run([cc, '-std=gnu11', '-Wall', '-Werror', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == '__main__':
    unittest.main()
