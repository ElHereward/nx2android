"""The counter's watts (front_android.c pwr_read, pwr_mean): a reading that cannot be right is none; the mean over the update interval, so a step in the draw is shown whole once the interval has passed. Both engines."""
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
READ = r"""
#include <math.h>
#include <stdint.h>
#include <stdio.h>
%s
#define R(ua, uah, mv, s) printf("%%.0f/%%d ", pwr_read(&g, ua, uah, mv, 1 + (s) * 1000000000ll), g.stuck)
int main(void) {
    { pwr_gauge g = {0}; R(-8545, 4033723, 3833, 0); R(-8545, 4033723, 3833, 59); R(-8545, 4033723, 3833, 60); R(-750755, 4033700, 3830, 62); R(-8545, 4033700, 3831, 64); }   // the Odin 3's stuck gauge, then it works again
    { pwr_gauge g = {0}; R(900, 4000, 3800, 0); R(900, 4000, 3800, 30); R(905, 4000, 3800, 61); R(905, 4000, 3799, 120); }   // a phone that gives mA
    { pwr_gauge g = {0}; R(0, 4000, 3800, 0); R(0, 4000, 3800, 90); R(INT64_MIN, INT64_MIN, 3800, 91); R(500000, 4000, -1, 92); }   // full at the cable; not readable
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

    def test_reading_that_cannot_be_right_is_none(self):
        for engine in ('nxnative', 'switch2/nxnative'):
            with self.subTest(engine=engine), tempfile.TemporaryDirectory() as t:
                src = (ROOT / engine / 'dm/android/front_android.c').read_text(encoding='utf-8')
                code = re.search(r'typedef struct [^\n]*pwr_gauge;\n.*?\n}\n', src, re.S).group(0)
                c, exe = Path(t) / 'a.c', Path(t) / 'a'
                c.write_text(READ % code, encoding='utf-8')
                subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', str(c), '-o', str(exe), '-lm'], check=True)
                out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout.split()
                self.assertEqual(out, ['-1/0', '-1/0', '-1/1', '750755/0', '8545/0', '900000/0', '900000/0', '905000/0', '905000/0', '-1/0', '-1/0', '-1/0', '-1/0'])


if __name__ == '__main__': unittest.main()
