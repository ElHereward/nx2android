"""The counter's watts (front_android.c pwr_mean): the mean over the update interval, so a step in the draw is shown whole once the interval has passed. Both engines."""
import re, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAIN = r"""
#include <stdint.h>
#include <stdio.h>
%s
int main(void) {
    pwr_win p = {0}; double v = 0; long long t = 1, S = 1000000000ll;
    for (int i = 0; i < 40; i++) v = pwr_mean(&p, 4.0, t += 2 * S, 10 * S);
    printf("%%.3f", v);
    for (int i = 0; i < 5; i++) { v = pwr_mean(&p, 6.0, t += 2 * S, 10 * S); printf(" %%.3f", v); }
    printf(" %%.3f", pwr_mean(&p, 5.0, t += 2 * S, 1));   // (a span shorter than the samples' distance: the newest alone)
    p.n = p.at = 0; printf(" %%.3f\n", pwr_mean(&p, 3.0, t, 10 * S));
    return 0;
}
"""


@unittest.skipUnless(shutil.which('cc'), 'needs a C compiler')
class PowerMean(unittest.TestCase):
    def test_step_is_shown_after_the_interval(self):
        for engine in ('nxnative', 'switch2/nxnative'):
            with self.subTest(engine=engine), tempfile.TemporaryDirectory() as t:
                src = (ROOT / engine / 'dm/android/front_android.c').read_text(encoding='utf-8')
                code = re.search(r'#define PWR_N .*?\n}\n', src, re.S).group(0)
                c, exe = Path(t) / 'a.c', Path(t) / 'a'
                c.write_text(MAIN % code, encoding='utf-8')
                subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', str(c), '-o', str(exe)], check=True)
                out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.split()
                self.assertEqual(out, ['4.000', '4.400', '4.800', '5.200', '5.600', '6.000', '5.000', '3.000'])


if __name__ == '__main__': unittest.main()
