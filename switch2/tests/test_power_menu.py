"""The Switch 2 engine's Power tab: its switches set DM_ settings, start from the profile's values and keep only what the player chose."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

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
    int cores = OVM_PW_CORES - OVM_PW_OUTPUT, pipes = OVM_PW_PIPES - OVM_PW_OUTPUT, tex = OVM_PW_TEX - OVM_PW_OUTPUT;
    if (!strcmp(argv[1], "plain")) {   // nothing set: off but for the pipelines, and nothing changed until the player chooses
        power_init(); for (int k = 0; k < POWER_N; k++) assert(power_on(k) == (k == pipes));
        FILE *f = fopen(argv[2], "w+b"); assert(f); power_write(f); assert(ftell(f) == 0); fclose(f);
        power_set(cores, 1); power_set(pipes, 0); power_set(tex, 1); assert(is("DM_GUEST_CPUS", "fast") && is("DM_VK_ASYNC_PIPE", "0") && is("DM_VK_TEX_SOFT", "1"));
        f = fopen(argv[2], "w+b"); assert(f); power_write(f); fclose(f);
        power_set(cores, 0); power_set(pipes, 1); power_set(tex, 0); assert(is("DM_GUEST_CPUS", "0") && is("DM_VK_ASYNC_PIPE", "1") && is("DM_VK_TEX_SOFT", "0"));
        f = fopen(argv[2], "rb"); assert(f); char line[64]; int n = 0; while (fgets(line, sizeof line, f)) n += power_parse(line); fclose(f);
        assert(n == 3 && power_on(cores) && !power_on(pipes) && power_on(tex) && !power_on(waits) && !power_on(out) && !power_on(buf));
    } else {   // a profile's own values: shown as on, and on again gives them back
        power_init(); assert(power_on(waits) && power_on(tex));
        power_set(waits, 0); power_set(waits, 1); power_set(tex, 0); power_set(tex, 1); assert(is("DM_SVC_SPIN", "0") && is("DM_VK_TEX_SOFT", "2"));
    }
    return 0;
}
'''
        env = {k: v for k, v in os.environ.items() if not k.startswith('DM_')}
        with tempfile.TemporaryDirectory(prefix='nx2a_power_') as tmp:
            tmp = Path(tmp)
            c, exe = tmp / 'check.c', tmp / 'check'
            c.write_text(code, encoding='utf-8')
            r = subprocess.run([cc, '-std=gnu11', '-Wall', '-Wextra', '-Werror', f'-I{tmp}', f'-I{DM / "android"}', f'-I{DM / "host"}', str(c), '-lm', '-o', str(exe)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            for mode, extra in (('plain', {}), ('profile', {'DM_SVC_SPIN': '0', 'DM_VK_TEX_SOFT': '2'})):
                r = subprocess.run([str(exe), mode, str(tmp / 'settings.txt')], capture_output=True, text=True, env={**env, **extra})
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == '__main__':
    unittest.main()
