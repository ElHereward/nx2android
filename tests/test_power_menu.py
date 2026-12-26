"""The pause menu's Power tab: its switches set live DM_ settings, start from the profile's values and keep only what the player chose."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from porter.upstream import android_profile

ROOT = Path(__file__).resolve().parents[1]
DM = ROOT / 'nxnative/dm'


class PowerMenu(unittest.TestCase):
    def test_switches(self):
        cc = shutil.which('cc') or shutil.which('clang')
        if not cc:
            self.skipTest('a C compiler is needed for the Power tab check')
        front = (DM / 'android/front_android.c').read_text(encoding='utf-8')
        code = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "overlay_layout.h"
#ifdef _WIN32
#define setenv(n, v, o) _putenv_s(n, v)
#endif
''' + front[front.index('// POWER_BEGIN'):front.index('// POWER_END')] + r'''
static int is(const char *n, const char *v) { const char *e = getenv(n); return e && !strcmp(e, v); }
int main(int argc, char **argv) {
    assert(argc == 3);
    int waits = OVM_PW_WAITS - OVM_PW_OUTPUT, out = 0, buf = OVM_PW_BUFFERS - OVM_PW_OUTPUT;
    if (!strcmp(argv[1], "plain")) {   // nothing set: all off, and nothing changed until the player chooses
        power_init(); assert(!power_on(out) && !power_on(buf) && !power_on(waits) && !getenv("DM_SVC_SPIN"));
        FILE *f = fopen(argv[2], "w+b"); assert(f); power_write(f); assert(ftell(f) == 0); fclose(f);
        for (int k = 0; k < POWER_N; k++) { power_set(k, 1); assert(power_on(k)); }
        assert(is("DM_VK_PRESENT_DRAW", "1") && is("DM_VK_DISCARD", "1") && is("DM_SVC_SPIN", "2"));
        power_set(waits, 0); assert(!power_on(waits) && is("DM_SVC_SPIN", "1"));
        f = fopen(argv[2], "w+b"); assert(f); power_write(f); fclose(f);
        power_set(out, 0); power_set(buf, 0); power_set(waits, 1);   // changed, then the file again
        f = fopen(argv[2], "rb"); assert(f); char line[64]; int n = 0; while (fgets(line, sizeof line, f)) n += power_parse(line); fclose(f);
        assert(n == 3 && power_on(out) && power_on(buf) && !power_on(waits));
        assert(!power_parse("fps=1\n") && !power_parse("power_outputs=1\n"));
    } else {   // a profile with DM_SVC_SPIN=0: shown as on, and on again gives its 0 back
        power_init(); assert(power_on(waits));
        power_set(waits, 0); assert(is("DM_SVC_SPIN", "1")); power_set(waits, 1); assert(is("DM_SVC_SPIN", "0") && power_on(waits));
    }
    return 0;
}
'''
        env = {k: v for k, v in os.environ.items() if k not in ('DM_VK_PRESENT_DRAW', 'DM_VK_DISCARD', 'DM_SVC_SPIN')}
        with tempfile.TemporaryDirectory(prefix='nx2a_power_') as tmp:
            tmp = Path(tmp)
            (tmp / 'android_profile.h').write_text(android_profile.header(None), encoding='utf-8')
            c, exe = tmp / 'check.c', tmp / 'check'
            c.write_text(code, encoding='utf-8')
            r = subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', f'-I{tmp}', f'-I{DM / "android"}', f'-I{DM / "host"}', str(c), '-lm', '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for mode, extra in (('plain', {}), ('profile', {'DM_SVC_SPIN': '0'})):
                r = subprocess.run([str(exe), mode, str(tmp / 'settings.txt')], capture_output=True, text=True, env={**env, **extra})
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_profile_settings(self):
        for k in ('power_output', 'power_buffers', 'power_waits'):
            self.assertEqual(android_profile.SETTINGS[k], ('0', '1'))


if __name__ == '__main__':
    unittest.main()
