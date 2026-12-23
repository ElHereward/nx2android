"""porter devices --details and porter logs (porter/devlogs.py), without a device."""
import contextlib, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from porter import cli, devlogs
from porter.adb import AdbError
from porter.upstream import BuildError

GETPROP = '[ro.product.model]: [Some Handheld]\n[ro.product.cpu.abilist]: [arm64-v8a,armeabi-v7a]\n[ro.build.version.release]: [13]\n[other]: []\n'
CRASHES = ('--------- beginning of crash\n'
           '12-23 10:00:00.000  500  500 F DEBUG   : pid: 1, tid: 2, name: main  >>> org.nx2a.game <<<\n'
           '12-23 10:00:00.001  500  500 F DEBUG   : #00 pc 0001  libdmhost.so\n'
           '12-23 10:00:01.000  600  600 F DEBUG   : pid: 9, tid: 9, name: x  >>> org.nx2a.gametwo <<<\n')


class FakeAdb:
    def __init__(self, files=(), crashes=''): self.files, self.crashes, self.pulled = files, crashes, []
    def shell(self, script, **kw):
        if script == 'getprop': return GETPROP
        if script.startswith('logcat'): return self.crashes
        return ''.join(f + '\n' for f in self.files)
    def gpu(self): return 'Some GPU'
    def free_bytes(self): return 5
    def run(self, verb, src, dst): self.pulled.append(src); Path(dst).write_text('x')


class DevLogs(unittest.TestCase):
    def test_details(self):
        d = devlogs.details(FakeAdb())
        self.assertEqual((d['model'], d['android'], d['abis'], d['gpu'], d['free'], d['soc']), ('Some Handheld', '13', ['arm64-v8a', 'armeabi-v7a'], 'Some GPU', 5, ''))

    def test_only_the_apps_own_crashes(self):
        out = devlogs.app_crashes(CRASHES, 'org.nx2a.game')
        self.assertIn('libdmhost.so', out); self.assertNotIn('gametwo', out)

    def test_fetch_takes_the_known_text_files(self):
        with tempfile.TemporaryDirectory() as t, contextlib.redirect_stdout(io.StringIO()):
            adb = FakeAdb(('log.txt', 'saves/result.txt', 'shaders.dmsv'), CRASHES)
            self.assertEqual(devlogs.fetch(adb, 'org.nx2a.game', Path(t) / 'a'), ['log.txt', 'saves-result.txt', 'crash.txt'])
            self.assertEqual(sorted(p.name for p in (Path(t) / 'a').iterdir()), ['crash.txt', 'log.txt', 'saves-result.txt'])
            self.assertTrue(all('/org.nx2a.game/files/' in p for p in adb.pulled))

    def test_no_logs_is_an_error_and_makes_no_folder(self):
        with tempfile.TemporaryDirectory() as t:
            with self.assertRaisesRegex(BuildError, 'no logs'): devlogs.fetch(FakeAdb(), 'org.nx2a.game', Path(t) / 'a')
            self.assertFalse((Path(t) / 'a').exists())

    def test_devices_details_json(self):   # a device that goes away while it is asked stays in the list with the reason
        rows = [('A', 'device', 'model:X'), ('B', 'unauthorized', ''), ('C', 'device', '')]
        def details(adb):
            if adb.serial == 'C': raise AdbError('gone')
            return {'model': 'X', 'abis': ['arm64-v8a'], 'free': None}
        out = io.StringIO()
        with mock.patch('porter.toolchain.find_adb', return_value='adb'), mock.patch('porter.adb.Adb.devices', return_value=rows), mock.patch.object(devlogs, 'details', details), contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(['devices', '--json', '--details']), 0)
        a, b, c = json.loads(out.getvalue())
        self.assertEqual((a['details']['model'], 'details' in b, c['error']), ('X', False, 'gone'))


if __name__ == '__main__': unittest.main()
