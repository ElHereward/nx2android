"""The Mac app's backend (gui/mac/) with a stand-in for porter: no network, no device, no game files."""
import io, json, os, signal, stat, sys, tempfile, threading, time, unittest, zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from gui.mac import artwork, backend, jobs, options, porter_cli
from gui.mac.backend import Backend, RequestError, serve
from gui.mac.jobs import Job, Runner, Step, error_of, reason_of
from gui.mac.library import AddError, is_switch2
from gui.mac.porter_cli import PorterError

HERE = Path(__file__).resolve().parent.parent
TID = '0100000000AB0000'
KEY = 'a1' * 8 + 'b2' * 8

# Stands in for `python -m porter`: a port that writes an APK and a data pack, an install, one that fails and one that waits for a signal
PORTER = r'''
import json, os, signal, sys, time
from pathlib import Path
a = sys.argv[1:]
def ev(**k): print(json.dumps(k), flush=True)
if a[0] == 'port':
    out = Path(a[a.index('-o') + 1])
    ev(ev='stage', k=1, n=2, name='host', step='NDK')
    if 'Broken' in str(out):
        ev(ev='say', msg='[RED] a note that is not the end'); ev(ev='stage_end', k=1, name='host', ok=False, elapsed=1); ev(ev='say', msg='[RED] no prod.keys: give -k'); sys.exit(1)
    if 'Slow' in str(out):
        try: time.sleep(60)
        except KeyboardInterrupt: ev(ev='say', msg='[RED] interrupted'); sys.exit(130)
    ev(ev='progress', k=1, name='host', step='NDK', done=1, total=4, frac=0.25, unit='files')
    ev(ev='stage_end', k=1, name='host', ok=True, summary='built', elapsed=1.5)
    d = out / 'Game-data'; d.mkdir(exist_ok=True); (out / 'Game.apk').write_bytes(b'apk')
    (d / 'nx2a-data.json').write_text(json.dumps(dict(name='Game', package='org.nx2a.game', version='v0', display='1.0', language='de', bytes=5, made=str(time.time()))))
    ev(ev='result', apk=str(out / 'Game.apk'), data=str(d))
print('arguments', json.dumps(a), flush=True)
print('said %s in %s' % (os.environ['TEST_KEY'], Path.home()), flush=True)
'''


def wait(runner, seconds=20):
    end = time.monotonic() + seconds
    while runner.running and time.monotonic() < end: time.sleep(0.01)
    return runner.job


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_mac_'); self.addCleanup(t.cleanup); self.tmp = Path(t.name).resolve()
        self.games = self.tmp / 'games'; self.games.mkdir()
        (self.tmp / 'porter.py').write_text(PORTER); (self.tmp / 'prod.keys').write_text(f'master_key_00 = {KEY}\n')
        env = {'NX2A_HOME': str(self.tmp / 'home'), 'TEST_KEY': KEY}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(Step, 'command', lambda s: [sys.executable, str(self.tmp / 'porter.py'), *map(str, s.args() if callable(s.args) else s.args)]),
                  mock.patch.object(backend, 'describe_computer', lambda rows=None: 'this computer')):
            p.start(); self.addCleanup(p.stop)
        os.environ.pop('NX2A_LOCAL', None)
        self.addCleanup(signal.signal, signal.SIGINT, signal.signal(signal.SIGINT, signal.default_int_handler))   # as main() does: tests in the background of a shell inherit an ignored one
        from porter import config
        config.save({'keys': str(self.tmp / 'prod.keys')})
        self.asked = []; self.b = Backend(self.games, self.tmp / 'home/mac-app'); self.addCleanup(self.b.close)
        self.b.ask = self.ask; self.b.library.inspect = lambda d: self.ask('inspect', d, '--json')
        self.devices = [{'serial': 'S1', 'state': 'device', 'info': 'model:Some_Handheld'}]; self.abis = ['arm64-v8a']

    def ask(self, *a, timeout=0):   # porter's answers: a dump's name says what it is ("base", "update", "dlc", and the title ID's last letters)
        a = list(map(str, a)); self.asked.append(a)
        if a[0] == 'inspect':
            names = sorted(p.name for p in Path(a[1]).iterdir() if p.is_file()); ids = {n.split('_')[0] for n in names}
            if len(ids) > 1: raise PorterError('more than one game in the folder, keep one game per folder')
            if not any('base' in n for n in names): raise PorterError('no base game NSP found in x')
            return dict(title_id=ids.pop(), name='Game: One', base=next(n for n in names if 'base' in n), updates=[{'version': 'v1', 'file': n} for n in names if 'update' in n],
                        dlc=[{'title_id': 'x', 'file': n} for n in names if 'dlc' in n], android={'status': 'playable', 'tested': '', 'package': 'org.nx2a.game'}, versions=['v0'],
                        pack='v1' if any('update' in n for n in names) else 'v0', supported=True, reason='', registered={}, experimental=False, compressed=[])
        if a[0] == 'devices': return [{**d, 'details': {'model': 'Some Handheld', 'abis': self.abis}} for d in self.devices] if '--details' in a else self.devices
        if a[:2] == ['saves', 'apps']: return ['org.nx2a.game']
        if a[0] == 'doctor': return [{'name': 'prod.keys', 'ok': True, 'detail': '', 'required': True, 'fix': ''}]
        if a[0] == 'logs': (Path(a[1]) / 'log.txt').write_text(f'{Path.home()} {KEY}'); (Path(a[1]) / 'shaders.dmsv').write_text('x'); return {}
        raise AssertionError(a)

    def game(self, name='Game', files=('A_base.nsp',)):
        d = self.games / name; d.mkdir()
        for f in files: (d / f).write_bytes(b'dump')
        return d

    def state(self, until=lambda s: True):   # the background answers come one after the other
        end = time.monotonic() + 10
        while time.monotonic() < end:
            s = self.b.do_state()
            if all(g['state'] != 'reading' for g in s['games']) and until(s): return s
            time.sleep(0.01)
        self.fail('the state never came')

    def entry(self, name='Game', **kw): return next(g for g in self.state(**kw)['games'] if g['name'] == name)


class Progress(unittest.TestCase):
    def test_events(self):
        j = Job('G', [Step('port', [])]); say = lambda **k: j.read(json.dumps(k))
        say(ev='stage', k=1, n=3, name='extract v0', step='a'); say(ev='progress', name='extract v0', step='b', done=5, total=10, frac=0.5, unit='B')
        d = j.as_dict(); self.assertEqual((d['stages'][0]['step'], d['stages'][0]['state'], d['progress']['frac']), ('b', 'running', 0.5))
        say(ev='stage_end', k=1, name='extract v0', ok=True, summary='9 files', elapsed=2)
        d = j.as_dict(); self.assertEqual((d['stages'][0]['state'], d['stages'][0]['seconds'], d['progress']), ('done', 2, {}))
        say(ev='result', apk='x'); self.assertEqual(j.steps[0].result['apk'], 'x')
        for odd in ('{broken', '[1]', '{"ev": null}', 'text'): self.assertEqual(j.read(odd), [odd])

    def test_errors(self):
        self.assertEqual(error_of(['[RED] early note', 'x', '[12:00:00] [RED] the end', 'Traceback (most recent call last):', '  File "a"', 'KeyError: 6']), 'the end')
        self.assertEqual(error_of(['Traceback (most recent call last):', '  File "a"', 'KeyError: 6']), 'KeyError: 6')
        self.assertEqual(error_of([]), '')
        for text, reason in (('org.nx2a.x is installed with another signing key (another build)', 'signature'), ('no device connected', 'device'), ('the device has 1.0 GB free; the game needs 3.0 GB more', 'device_storage'),
                             ('not enough disk space on /: the port needs', 'storage'), ('no prod.keys: give -k / --keys', 'keys'), ('adb not found: install', 'tools'), ('something', None)):
            self.assertEqual(reason_of(text), reason, text)


class Options(unittest.TestCase):
    CFG = {'language': 'de', 'vulkan_driver': '/d', 'menu_button': 'off', 'settings': 'overlay=0 rumble=0 labels=1'}

    def test_no_choice_leaves_everything_to_porter(self): self.assertEqual(options.port_args({}, self.CFG), [])

    def test_defaults_are_the_configured_ones(self):
        d = options.defaults(self.CFG); self.assertEqual((d['language'], d['driver'], d['menuButton'], d['labels'], d['rumble'], 'fps' in d), ('de', '/d', False, True, False, False))

    def test_one_pause_setting_keeps_the_configured_others(self):
        self.assertEqual(options.port_args({'rumble': True}, self.CFG), ['--settings', 'overlay=0 rumble=1 labels=1'])

    def test_overlay_level(self):
        self.assertEqual(options.port_args({'fps': True, 'fps_level': 4}, self.CFG), ['--settings', 'overlay=0 rumble=0 labels=1 fps=1 fps_level=4'])
        self.assertEqual(options.defaults({'settings': 'fps_level=5'})['fps_level'], 5); self.assertNotIn('fps_level', options.defaults(self.CFG))

    def test_power_switches_and_shaders(self):
        a = options.port_args({'power_output': True, 'power_waits': False, 'prepareShaders': False}, self.CFG)
        self.assertIn('--no-prepare-shaders', a); words = a[a.index('--settings') + 1].split()
        self.assertIn('power_output=1', words); self.assertIn('power_waits=0', words); self.assertFalse([w for w in words if w.startswith('power_buffers')])
        view = (Path(__file__).resolve().parents[1] / 'mac-app/OptionsView.swift').read_text(encoding='utf-8')
        for k, v in options.defaults(self.CFG).items():   # an option that is on by default needs a choice: a plain switch shows it as off and cannot turn it off
            if v is True: self.assertNotIn(f'toggle("{k}")', view)

    def test_choices_over_the_defaults(self):
        self.assertEqual(options.port_args({'language': 'en', 'driver': 'system', 'menuButton': True, 'mods': ['/a b', '/c'], 'program': 2}, self.CFG),
                         ['--language', 'en', '--vulkan-driver', 'system', '--program', '2', '--menu-button', '--mod', '/a b', '--mod', '/c'])

    def test_a_switch_2_game_gets_only_what_its_porter_has(self):   # porter/switch2.py MISSING
        chosen = {'rumble': True, 'mods': ['/a'], 'program': 2, 'aspect': '21:9', 'stackHeadroom': 1, 'prepareShaders': False, 'debug': True}
        self.assertEqual(options.port_args(chosen, self.CFG, switch2=True), ['--debug', '--settings', 'overlay=0 rumble=1 labels=1'])
        self.assertEqual((options.install_args({'romfsAt': 'sd'}, True), options.install_args({'romfsAt': 'app'}, True)), ([], ['--romfs-at', 'app']))
        self.assertTrue(is_switch2('0400A3A01EE4C000')); self.assertFalse(is_switch2('0100A3A01EE4C000')); self.assertFalse(is_switch2(None))
        view = (Path(__file__).resolve().parents[1] / 'mac-app/OptionsView.swift').read_text(encoding='utf-8')
        for k in options.NOT_SWITCH2: self.assertIn(f'"{k}"', view.split('if !isSwitch2 {', 1)[1])

    def test_every_argument_is_one_of_porters(self):
        from porter import cli
        chosen = {**dict.fromkeys(options.TEXTS, 'x'), **dict.fromkeys(options.SWITCHES, True), **dict.fromkeys(options.NUMBERS, 1), 'menuButton': False, 'labels': True, 'mods': ['m']}
        a = cli._parser().parse_args(['port', 'f', '-o', 'o', '--progress', 'json', *options.port_args(chosen, {}), '--experimental'])
        self.assertEqual((a.language, a.no_menu_button, a.mods, a.settings, a.stack_headroom), ('x', True, ['m'], 'labels=1', 1))
        a = cli._parser().parse_args(['install', 'd', '--apk', 'a', '--device', 's', '--progress', 'json', *options.install_args({'romfsAt': 'sd', 'romfsPush': True}), '--replace-signer'])
        self.assertEqual((a.romfs_at, a.romfs_push), ('sd', True))

    def test_checked(self):
        self.assertEqual((options.checked('appName', ' x '), options.checked('mods', []), options.checked('fps60', None)), ('x', None, None))
        for name, value in (('fps60', 'yes'), ('program', True), ('mods', [1]), ('replaceSigner', True)):
            with self.assertRaises(ValueError): options.checked(name, value)


@unittest.skipIf(os.name == 'nt', 'the Mac app: process groups')
class Jobs(Case):
    def test_port_then_install(self):
        self.game(); self.b.do_set_option('Game', 'language', 'en'); self.b.do_run('Game', ['port', 'install'], 'S1')
        j = wait(self.b.runner); self.assertEqual((j.status, j.error), ('done', ''))
        args = [json.loads(l.removeprefix('arguments ')) for l in j.lines if l.startswith('arguments ')]
        d = str(self.games / 'Game')
        self.assertEqual(args[0], ['port', d, '-o', d, '--progress', 'json', '--language', 'en'])
        self.assertEqual(args[1], ['install', d + '/Game-data', '--apk', d + '/Game.apk', '--device', 'S1', '--progress', 'json'])
        e = self.entry(until=lambda s: s['games'][0]['installed']); self.assertEqual((e['port'], e['outdated'], e['installed']), ('Game.apk', None, True))

    def test_a_port_is_outdated_by_options_and_files(self):
        d = self.game(); self.b.do_run('Game', ['port']); wait(self.b.runner); self.assertIsNone(self.entry()['outdated'])
        self.b.do_set_option('Game', 'fps60', True); self.assertEqual(self.entry()['outdated'], 'options')
        self.b.do_set_option('Game', 'fps60', None); self.assertIsNone(self.entry()['outdated'])
        (d / 'A_update.nsp').write_bytes(b'x'); self.assertEqual(self.entry()['outdated'], 'files')
        self.b.do_run('Game', ['port']); wait(self.b.runner); self.assertIsNone(self.entry()['outdated'])

    def test_failure_says_why(self):
        self.game('Broken'); self.b.do_run('Broken', ['port', 'install'], 'S1'); j = wait(self.b.runner)
        self.assertEqual((j.status, j.error, j.reason, j.current), ('failed', 'no prod.keys: give -k', 'keys', 0)); self.assertIsNone(self.entry('Broken')['port'])

    def test_cancel_and_one_job_at_a_time(self):
        self.game('Slow'); self.b.do_run('Slow', ['port'])
        while not self.b.runner.job.stages: time.sleep(0.01)
        with self.assertRaises(RequestError) as e: self.b.do_run('Slow', ['port'])
        self.assertEqual(e.exception.reason, 'busy')
        t = time.monotonic(); self.b.do_cancel(); j = wait(self.b.runner); self.assertEqual(j.status, 'cancelled'); self.assertLess(time.monotonic() - t, 5)
        self.assertIn('[RED] interrupted', j.lines)   # SIGINT reached it

    def test_cancel_reaches_the_children(self):
        code = 'import subprocess, sys; p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"]); print(p.pid, flush=True); p.wait()'
        with mock.patch.object(Step, 'command', lambda s: [sys.executable, '-c', code]):
            r = Runner(); r.start('G', [Step('port', [])])
            while not r.job.lines: time.sleep(0.01)
            r.stop()
        self.assertEqual(r.job.status, 'cancelled')
        with self.assertRaises(ProcessLookupError):
            for _ in range(200): os.kill(int(r.job.lines[0]), 0); time.sleep(0.01)

    def test_logs_hold_no_key_and_no_home(self):
        self.game(); self.b.do_run('Game', ['port']); wait(self.b.runner)
        self.assertTrue(any(KEY in l for l in self.b.runner.job.lines))
        log, = self.b.do_logs('Game'); text = Path(log['path']).read_text()
        self.assertIn('said <key> in ~', text); self.assertNotIn(KEY, text); self.assertNotIn(str(Path.home()), text)
        with zipfile.ZipFile(self.b.do_report('Game', 'S1')) as z:
            names = z.namelist(); self.assertIn('summary.txt', names); self.assertIn('device/log.txt', names); self.assertFalse([n for n in names if n.endswith('.dmsv')])
            for n in names: self.assertNotIn(KEY.encode(), z.read(n)); self.assertNotIn(str(Path.home()).encode(), z.read(n))

    def test_a_device_must_be_there_and_arm64(self):
        self.game(); self.b.do_run('Game', ['port']); wait(self.b.runner)
        def why(serial):
            with self.assertRaises(RequestError) as e: self.b.do_run('Game', ['install'], serial)
            return e.exception.reason
        self.assertEqual(why('S2'), 'device'); self.assertEqual(why(None), 'device')
        self.devices = [{'serial': 'S1', 'state': 'unauthorized', 'info': ''}]; self.assertEqual(why('S1'), 'unauthorized')
        self.devices[0]['state'] = 'device'; self.abis = ['armeabi-v7a']; self.b.answers.forget('devices', 'details')
        self.state(until=lambda s: s['devices'] and s['devices'][0]['arm64'] is False); self.assertEqual(why('S1'), 'processor')

    def test_only_folders_of_the_library(self):
        (self.tmp / 'other').mkdir()
        for name in ('../other', '', '.', '..', '/etc', 'missing'):
            with self.assertRaises(RequestError): self.b.do_run(name, ['port'])


class Adding(Case):
    def src(self, *names):
        d = self.tmp / 'downloads'; d.mkdir(exist_ok=True); out = []
        for n in names: (d / n).write_bytes(n.encode()); out.append(str(d / n))
        return out

    def clean(self): self.assertEqual([p for p in self.games.iterdir() if p.name.startswith('.')], [])

    def test_a_new_game_is_linked_not_copied(self):
        a, b = self.src('A_base.nsp', 'A_dlc.nsz'); self.assertEqual(self.b.do_add([a, b]), 'Game One')
        t = self.games / 'Game One'; self.assertTrue(os.path.samefile(a, t / 'A_base.nsp')); self.assertEqual(len(list(t.iterdir())), 2); self.clean()
        self.assertTrue(self.entry('Game One')['info']['needsKeys'])
        self.assertEqual(self.b.do_add([a]), 'Game One'); self.clean()   # again: nothing changes
        self.assertTrue(Path(a).exists() and Path(b).exists())

    def test_a_folder(self): self.src('A_base.nsp', 'readme.txt'); self.assertEqual(self.b.do_add([str(self.tmp / 'downloads')]), 'Game One'); self.assertEqual(len(list((self.games / 'Game One').iterdir())), 1)

    def test_a_nup_container(self):
        self.assertEqual(self.b.do_add(self.src('A_base.nup')), 'Game One'); self.assertTrue((self.games / 'Game One/A_base.nup').is_file())
        self.assertEqual(self.entry('Game One')['info']['switch2'], False); self.assertFalse(self.entry('Game One')['info']['needsKeys'])

    def test_an_update_alone_finds_its_game(self):
        self.game('Mine', ('A_base.nsp',)); self.game('Other', ('B_base.nsp',)); u, = self.src('A_update.nsp')
        self.assertEqual(self.b.do_add([u], 'Other'), 'Mine'); self.assertTrue(os.path.samefile(u, self.games / 'Mine/A_update.nsp')); self.clean()
        self.assertEqual(sorted(p.name for p in (self.games / 'Mine').iterdir()), ['A_base.nsp', 'A_update.nsp'])

    def test_refusals_leave_nothing_and_lose_nothing(self):
        d = self.game('Mine', ('A_base.nsp',)); (d / 'A_dlc.nsp').write_bytes(b'mine')
        for names, reason in ((('C_update.nsp',), 'no_base'), (('B_base.nsp', 'C_base.nsp'), 'several_games'), (('note.txt',), 'no_dump'), (('A_dlc.nsp',), 'file_exists')):
            files = self.src(*names)
            with self.assertRaises(RequestError) as e: self.b.do_add(files)
            self.assertIn(e.exception.reason, (reason, 'no_base') if reason == 'file_exists' else (reason,), names); self.clean(); self.assertTrue(all(Path(f).exists() for f in files))
        self.assertEqual((d / 'A_dlc.nsp').read_bytes(), b'mine'); self.assertEqual(len(list(self.games.iterdir())), 1)

    def test_another_volume_is_refused(self):
        a, = self.src('A_base.nsp'); import errno
        with mock.patch('os.link', side_effect=OSError(errno.EXDEV, 'x')), self.assertRaises(RequestError) as e: self.b.do_add([a])
        self.assertEqual(e.exception.reason, 'other_volume'); self.clean()


class Icons(Case):
    def test_set_and_reset(self):
        from PIL import Image
        self.game(); p = self.tmp / 'p.png'; im = Image.new('RGB', (300, 100), 'red'); im.paste('blue', (100, 0, 200, 100)); im.save(p)
        self.b.do_set_icon('Game', str(p), [100, 0, 100]); out = self.tmp / 'o.png'; self.assertTrue(self.b.do_icon('Game', str(out)))
        got = Image.open(out); self.assertEqual((got.size, got.getpixel((0, 0)), got.getpixel((99, 99))), ((100, 100), (0, 0, 255), (0, 0, 255)))
        self.assertEqual(Path(self.b.library.options('Game')['icon']).parent, self.games / 'Game/icons')
        for part in ([250, 0, 100], None, [0, 0, 0]):
            with self.assertRaises(RequestError): self.b.do_set_icon('Game', str(p), part)
        self.b.do_reset_options('Game'); self.assertIn('icon', self.b.library.options('Game'))
        self.b.do_set_icon('Game'); self.assertFalse(self.b.do_icon('Game', str(out)))

    def test_titles(self):
        for a, b, n in (('Chrono Trigger', 'CHRONO TRIGGER®', 2), ('Evenicle', 'Evenicle 2', 0), ('Ys', 'Ys VIII', 0), ('Tales of Berseria', 'Tales of Berseria Remastered', 1), ('Game', 'Game Demo', 0), ('A', '', 0)):
            self.assertEqual(artwork.similarity(a, b), n, (a, b))

    def test_addresses(self):
        self.assertTrue(artwork.allowed('https://cdn2.steamgriddb.com/x.png', artwork.HOSTS))
        for u in ('http://cdn2.steamgriddb.com/x', 'https://steamgriddb.com.evil.org/x', 'https://evilsteamstatic.com/x', 'file:///etc/passwd'): self.assertFalse(artwork.allowed(u), u)

    def test_liveliest_square(self):
        from PIL import Image
        im = Image.new('RGB', (1000, 250), 'gray')
        for i in range(0, 200, 20): im.paste('white' if i % 40 else 'black', (600 + i, 20, 610 + i, 230))
        left, top, side = artwork.liveliest_square(im); self.assertEqual((top, side), (0, 250)); self.assertTrue(540 <= left <= 620, left)

    def test_one_failing_source_is_no_failure(self):
        art = artwork.Art('Steam', 'G', 'u', 2)
        with mock.patch.object(artwork, '_gog', side_effect=OSError('x'), __name__='_gog'), mock.patch.object(artwork, '_steam', return_value=[art], __name__='_steam'): self.assertEqual(artwork.find('G'), [art])
        with mock.patch.object(artwork, '_gog', side_effect=OSError('x'), __name__='_gog'), mock.patch.object(artwork, '_steam', return_value=[], __name__='_steam'), self.assertRaises(OSError): artwork.find('G')

    @unittest.skipIf(os.name == 'nt', 'file modes')
    def test_the_key_is_checked_first_and_only_the_user_reads_it(self):
        key = 'Q' * 32
        with mock.patch.object(artwork, 'check_key', side_effect=artwork.KeyRejected('no')), self.assertRaises(RequestError): self.b.do_set_key(key)
        self.assertFalse(self.b.do_state()['hasKey'])
        with mock.patch.object(artwork, 'check_key'): backend.answer(self.b, {'action': 'set_key', 'options': {'key': key}})
        self.assertEqual(stat.S_IMODE(self.b.key_file.stat().st_mode), 0o600); self.assertTrue(self.b.do_state()['hasKey'])
        self.b.do_note(f'it is {key}'); self.assertNotIn(key, self.b.journal.app.path.read_text())
        self.b.do_set_key(''); self.assertFalse(self.b.key_file.exists())


class Protocol(Case):
    def test_answers(self):
        out = io.StringIO(); lines = [json.dumps({'id': 1, 'action': 'state'}), 'broken', '[]', json.dumps({'id': 2, 'action': 'nope'}), json.dumps({'id': 3, 'action': 'run', 'options': {'game': 'x', 'steps': ['port']}}),
                                     json.dumps({'id': 4, 'action': 'run', 'options': {'wrong': 1}})]
        def source():
            yield from lines
            end = time.monotonic() + 10
            while out.getvalue().count('\n') < 4 and time.monotonic() < end: time.sleep(0.01)
        serve(self.b, source(), out)
        got = {a['id']: a for a in map(json.loads, out.getvalue().splitlines())}
        self.assertEqual(set(got), {1, 2, 3, 4}); self.assertIn('games', got[1]['result']); self.assertIn('unknown request', got[2]['error']); self.assertEqual(got[3]['reason'], 'no_game'); self.assertIn('TypeError', got[4]['error'])

    def test_state_never_waits(self):
        self.game()
        def slow(d): time.sleep(1); return {}
        self.b.library.inspect = slow; t = time.monotonic(); s = self.b.do_state(); self.assertLess(time.monotonic() - t, 0.5); self.assertEqual(s['games'][0]['state'], 'reading')

    def test_a_waiting_question_does_not_outlive_the_app(self):   # macOS holds a read of ~/Downloads until the user has answered
        with mock.patch.object(porter_cli, 'REPO', self.tmp):   # its porter.py, where a port to Slow waits
            t = threading.Thread(target=lambda: self.assertRaises(PorterError, porter_cli.ask, ['port', '-o', 'Slow']), daemon=True); t.start()
            end = time.monotonic() + 10
            while not porter_cli.asking and time.monotonic() < end: time.sleep(0.01)
        self.assertTrue(porter_cli.asking); self.b.close(); t.join(5); self.assertFalse(t.is_alive())

    def test_a_backend_ends_with_its_app(self):   # the real command: stdin closed at once
        import subprocess
        r = subprocess.run([sys.executable, '-m', 'gui.mac', '--backend'], cwd=HERE, input='{"id": 1, "action": "output", "options": {"start": 0}}\n', capture_output=True, text=True, timeout=60,
                           env={**os.environ, 'NX2A_GAMES': str(self.games)})
        self.assertEqual((r.returncode, [json.loads(l) for l in r.stdout.splitlines()]), (0, [{'id': 1, 'result': {'next': 0, 'lines': []}}]), r.stderr)


if __name__ == '__main__': unittest.main()
