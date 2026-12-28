# porter/switch2.py: a Switch 2 game goes to the engine in switch2/ with matching arguments, a Switch game never does
import argparse, json, os, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
os.environ.setdefault('NX2A_HOME', tempfile.mkdtemp(prefix='nx2a_test_home_'))
import test_nup as boxes
from porter import cli, dumps, nup, pipeline, switch2
from porter.upstream import BuildError

APP = 0x0400A3A01EE4C000   # Pokémon Pokopia, a profile of the Switch 2 engine
KEEP = {'NX2A_LOCAL': ''}

def game(app):   # the test container's files, with a main.npdm that names app as a 64-bit program
    npdm = bytearray(b'META' + bytes(0x7c)) + b'ACI0' + bytes(12) + struct.pack('<Q', app) + bytes(8); npdm[0xC] = 1; struct.pack_into('<II', npdm, 0x70, 0x80, 0x20)
    return {**boxes.GAME, 'exefs': {**boxes.GAME['exefs'], 'main.npdm': bytes(npdm)}}


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_test_s2_'); self.addCleanup(t.cleanup); self.root = Path(t.name).resolve()

    def box(self, app=APP, extra=()):
        p = self.root / 'Game.nup'; p.write_bytes(boxes.make([(app, nup.BASE, 0, game(app), {}), (app + 0x800, nup.UPDATE, 655360, game(app), {}), *extra])); return p

    def dlc(self, app=APP, n=1):
        p = self.root / f'Extra [{app + 0x1000 + n:016X}].nsp'; p.write_bytes(dumps._pfs0_header(['x'], [1]) + b'x'); return p


class Routing(Case):
    def test_title_ids(self):
        self.assertEqual([switch2.is_title(t) for t in (APP, '0400A3A01EE4C000', 0x0100000000AAA000, '0100000000AAA000', '', None, 'x')], [True, True, False, False, False, False, False])

    def test_inspect(self):
        self.box(); extra = self.dlc()
        i = pipeline.inspect(self.root)
        self.assertEqual((i['title_id'], i['name'], i['supported'], i['console'], i['base'], i['pack']), (f'{APP:016X}', 'Pokemon Pokopia', True, 'switch2', 'Game.nup', 'v655360'))
        self.assertEqual((i['dlc'], i['android']['package']), ([{'title_id': f'{APP + 0x1001:016X}', 'file': extra.name}], 'org.nx2a.pokopia'))

    def test_a_game_without_a_profile(self):
        self.box(0x0400000000AAA000); i = pipeline.inspect(self.root)
        self.assertEqual((i['supported'], i['experimental'], i['console']), (False, True, 'switch2')); self.assertIn('no game profile', i['reason'])

    def test_dumps_without_a_container_are_refused(self):
        (self.root / f'Game [{APP:016X}].nsp').write_bytes(dumps._pfs0_header(['x'], [1]) + b'x')
        with self.assertRaisesRegex(BuildError, 'NUP container'): pipeline.inspect(self.root)

    def test_profiles_list_both_consoles(self):
        ids = [r['id'] for r in json.loads(subprocess.run([sys.executable, '-m', 'porter', 'profiles', '--json'], cwd=ROOT, capture_output=True, text=True, check=True).stdout)]
        self.assertIn(f'{APP:016X}', ids); self.assertTrue(any(i.startswith('0100') for i in ids)); self.assertEqual(len(ids), len(set(ids)))


class Port(Case):
    def port(self, *argv, cfg=None, code=0):
        """porter port with the tools, the DLC extraction and the child stood in for → the child's arguments and settings"""
        a = cli._parser().parse_args(['port', str(self.root), '-o', str(self.root / 'out'), '--progress', 'off', *argv]); ran = []
        def run(*args, env=None): ran.append((list(map(str, args)), json.loads(env['NX2A_CONFIG']))); return code
        tools = {'ndk': Path('/ndk'), 'dotnet': Path('/net/dotnet'), 'adb': '/adb'}
        with patch.object(switch2, 'run', run), patch.object(pipeline.toolchain, 'require', return_value=tools), patch.object(pipeline.toolchain, 'dotnet_root', return_value=Path('/net')), \
             patch.object(pipeline.config, 'load', return_value={'keys': '/k', **(cfg or {})}), patch.object(pipeline, 'say'), patch.object(switch2, 'say'), \
             patch.object(switch2, 'extract_dlc', return_value=self.root / 'dlc') as dlc, patch.dict(os.environ, KEEP):
            try: out = cli.cmd_port(a)
            except SystemExit as e: out = e.code
        self.assertEqual(out, code); self.dlc_calls = dlc.call_count
        return ran[0] if ran else None

    def test_defaults_of_the_configuration(self):
        self.box(); drv = self.root / 'drv'; drv.mkdir(); (drv / 'vulkan.so').write_bytes(b'x'); (drv / 'meta.json').write_text('{"libraryName": "vulkan.so"}')
        args, cfg = self.port(cfg={'vulkan_driver': str(drv), 'menu_button': 'off', 'language': 'de', 'settings': 'labels=1 rumble=0'})
        self.assertEqual(args[:4], ['port', str(self.root / 'Game.nup'), '-o', str(self.root / 'out')])
        at = lambda flag: args[args.index(flag) + 1]
        self.assertEqual((at('--vulkan-driver'), at('--settings'), at('--aoc-dir')), (str(drv / 'vulkan.so'), 'labels=1 rumble=0', str(self.root / 'dlc')))
        self.assertIn('--no-menu-button', args); self.assertEqual(cfg, {'language': 'de', 'ndk': '/ndk', 'dotnet': '/net/dotnet', 'adb': '/adb'})
        switch2_parser(args)   # the other porter knows every argument

    def test_every_option_reaches_the_child(self):
        self.box(); pic = self.root / 'i.png'; font = self.root / 'f.ttf'; font.write_bytes(b'x')
        from PIL import Image
        Image.new('RGB', (4, 4)).save(pic)
        args, _ = self.port('-p', 'v655360', '-l', 'ja', '--app-name', 'N', '--icon', str(pic), '--device', 'S', '--package', 'org.nx2a.t', '--shared-font', str(font), '--install', '--replace-signer',
                            '--debug', '--experimental', '--fps60', '--touch', '--mt-replay', '--vercode-offset', '3', '--alias-headroom', '0', '--romfs-at', 'app', '--settings', 'fps=1')
        p = switch2_parser(args)
        self.assertEqual((p['version'], p['language'], p['app_name'], p['icon'], p['device'], p['package'], p['vercode_offset'], p['alias_headroom'], p['romfs_at'], p['settings']),
                         ('v655360', 'ja', 'N', str(pic), 'S', 'org.nx2a.t', 3, 0, 'app', 'fps=1'))
        self.assertTrue(all(p[k] for k in ('install', 'replace_signer', 'debug', 'experimental', 'fps60', 'touch', 'mt_replay')))

    def test_what_the_engine_lacks_is_refused(self):
        self.box()
        for argv in (['--aspect', '21:9'], ['--stack-headroom', '1'], ['--no-prepare-shaders'], ['--mod', str(self.root)]):
            with self.subTest(argv): self.assertIsNone(self.port(*argv, code=1)); self.assertEqual(self.dlc_calls, 0)   # before any work

    def test_a_failed_port_fails(self): self.box(); self.port(code=1)

    def test_a_switch_game_stays_here(self):
        self.box(0x0100000000AAA000)
        with patch.object(pipeline.Port, 'inputs', side_effect=BuildError('here')) as inputs: self.assertIsNone(self.port(code=1)); inputs.assert_called_once()


def switch2_parser(args):
    """The arguments as the Switch 2 porter reads them (in a process of its own: its package is named porter too)"""
    r = subprocess.run([sys.executable, '-c', 'import json, sys; sys.path.insert(0, "."); from porter.cli import _parser; print(json.dumps(vars(_parser().parse_args(sys.argv[1:])), default=str))', *args],
                       cwd=ROOT / 'switch2', capture_output=True, text=True)
    if r.returncode: raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class Child(Case):
    def test_dlc_beside_the_container(self):
        self.box(); extra = self.dlc(); ran = []
        def run(cmd, log, env=None): ran.append(cmd); cmd[4].mkdir(parents=True); (cmd[4] / 'a').write_bytes(b'1')
        with patch.object(pipeline, 'say'), patch.object(switch2, 'say'): app, fam = pipeline.scan(self.root, None)
        for _ in range(2):
            port = pipeline.Port.__new__(pipeline.Port); port.o = SimpleNamespace(folder=self.root, keys='KEYS'); port.env = {}; port.unpacked = {}
            with patch.object(switch2, 'say'), patch.object(switch2, 'PROG'), patch.object(switch2.nsp, 'run', run), patch.object(switch2.nsp, 'build_nx_extract', return_value='NX'):
                d = switch2.extract_dlc(port, app, fam)
            self.assertEqual(((d / '1/a').read_bytes(), d.parent.name), (b'1', f'{APP:016X}_build'))
        self.assertEqual([c[:4] + c[5:] for c in ran], [['NX', 'KEYS', '--aoc', extra, f'{APP + 0x1001:x}']])   # the second port reuses it

    def test_the_child_runs_its_own_porter(self):   # also where another package named porter is loaded first, as in the bundle
        code = 'import runpy, sys; import porter; sys.modules.pop("porter"); sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")'
        r = subprocess.run([sys.executable, '-c', code, str(switch2.ENGINE / 'run.py'), 'profiles', '--json'], cwd=ROOT, capture_output=True, text=True)
        ids = [x['id'] for x in json.loads(r.stdout)]; self.assertTrue(ids and all(i.startswith('04') for i in ids), r.stderr)

    def test_settings_and_tools_given(self):
        env = switch2.environment({'language': 'de', 'device': ''}, {'ndk': '/n', 'dotnet': '/d', 'adb': None})
        r = subprocess.run([sys.executable, '-c', 'import sys; sys.path.insert(0, "."); from porter import config; c = config.load(); print(c["language"], c["ndk"], c["dotnet"], repr(c["adb"]))'],
                           cwd=ROOT / 'switch2', env=env, capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), ['de', '/n', '/d', "''"], r.stderr)

    def test_install_and_rebuild(self):
        ran = []; a = argparse.Namespace(device='', romfs_at='no-sd', romfs_push=False, replace_signer=True, cmd='host', jobs=3, json=True)
        with patch.object(switch2, 'run', lambda *x, env=None: ran.append(list(map(str, x))) or 0), patch.object(switch2, 'environment', return_value={}):
            switch2.install(a, Path('/d'), Path('/a.apk'), {'device': 'S'}); switch2.rebuild(a, 'org.nx2a.x', {})
            a.romfs_at = 'sd'
            with self.assertRaises(BuildError): switch2.install(a, Path('/d'), Path('/a.apk'), {})
        self.assertEqual((ran[0][0], ran[0][-3:]), ('install', ['--device', 'S', '--replace-signer'])); self.assertEqual(ran[1], ['host', '--jobs', '3', '--package', 'org.nx2a.x', '--json'])


if __name__ == '__main__': unittest.main()
