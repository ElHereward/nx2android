# Unit tests of the port pipeline's own parts (python -m unittest discover tests). They need no game files, toolchains or device.
import hashlib, importlib.util, json, os, random, re, shutil, struct, sys, tempfile, unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
os.environ['NX2A_HOME'] = tempfile.mkdtemp(prefix='nx2a_test_home_')

from porter import config, datapack, pipeline, profiles   # noqa: E402
from porter.upstream import android_profile, game          # noqa: E402

# The pipeline's messages hold "→" (mem_profile's alias region line): stdout as porter.cli.main sets it, or the Windows release runner's cp1252 pipe fails the test
if hasattr(sys.stdout, 'reconfigure'): sys.stdout.reconfigure(encoding='utf-8', errors='replace')

POKOPIA = '0400A3A01EE4C000'


def profile_dir(rows, gid='0100000000AAA000'):
    """A throwaway game profile with an android.tsv of these rows, found through DM_GAMES_DIR"""
    root = Path(tempfile.mkdtemp(prefix='nx2a_test_profiles_')); d = root / gid; d.mkdir()
    (d / 'game.tsv').write_text(f'title_id\t{gid}\nprogram_id\t{gid}\nname\tTest Game\nipa\tTestGame.ipa\nmodules\tmain sdk\n', encoding='utf-8')
    (d / 'android.tsv').write_text(''.join(f'{k}\t{v}\n' for k, v in rows), encoding='utf-8')
    os.environ['DM_GAMES_DIR'] = str(root)
    return d


class AndroidProfiles(unittest.TestCase):
    def tearDown(self): os.environ.pop('DM_GAMES_DIR', None)

    def test_pokopia(self):
        p = profiles.load(POKOPIA)
        self.assertEqual(p.package, 'org.nx2a.pokopia'); self.assertTrue(p.landscape)
        self.assertEqual(p.settings, {'docked': '0', 'sr': '1', 'sharpness': '50'}); self.assertEqual(p.requires, [])

    def test_only_android_profiles_listed(self):
        rows = profiles.all_entries()
        self.assertIn(POKOPIA, [r.id for r in rows]); self.assertTrue(all(r.android for r in rows))
        self.assertGreater(len(profiles.all_entries(android_only=False)), len(rows))

    def test_fps_setting(self):   # the pause menu's Show FPS (front_android.c settings_load fps=)
        d = profile_dir([('status', 'boots'), ('setting', 'fps=1')])
        self.assertEqual(android_profile.load(d.name).settings, {'fps': '1'})
        with self.assertRaises(android_profile.ProfileError): android_profile.load(profile_dir([('status', 'boots'), ('setting', 'fps=2')]).name)

    def test_default_package(self):
        d = profile_dir([('status', 'boots')])
        self.assertEqual(android_profile.load(d.name).package, 'org.nx2a.t0100000000aaa000')

    def test_bad_keys_are_refused(self):
        for rows in ([('status', 'great')], [('colour', 'red')], [('setting', 'volume=3')], [('overlay', 'tablet a 0.1 0.2')], [('setting', 'overlay=1')], [('env', 'lower=1')], [('package', 'Not A Package')],
                     [('status', 'boots'), ('status', 'playable')]):
            d = profile_dir(rows)
            with self.assertRaises(android_profile.ProfileError, msg=rows): android_profile.load(d.name)

    def test_apk_assets(self):   # mkapk.py --asset: the file under the name given, nothing else
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_apk_'))
        try:
            so = t / 'libdmhost.so'; so.write_bytes(b'\x7fELF' + b'\0' * 60); font = t / 'font.bin'; font.write_bytes(b'glyphs')
            args = ['--asset', f'font/font.bin={font}']
            import subprocess, zipfile
            subprocess.run([sys.executable, str(REPO / 'nxnative/dm/android/apk/mkapk.py'), str(so), str(t / 'a.apk'), str(t / 'k.json'), '--lib', 'dmhost'] + args,
                           check=True, capture_output=True)
            with zipfile.ZipFile(t / 'a.apk') as z:
                self.assertEqual([n for n in z.namelist() if n.startswith('assets/')], ['assets/font/font.bin']); self.assertEqual(z.read('assets/font/font.bin'), b'glyphs')
        finally:
            shutil.rmtree(t, ignore_errors=True)

    def test_apk_adaptive_icon(self):   # mkapk.py --icon-fg/--icon-bg: an anydpi-v26 adaptive icon beside the plain one, its layers as drawables 1 and 2
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_apk_'))
        try:
            so = t / 'libdmhost.so'; so.write_bytes(b'\x7fELF' + b'\0' * 60)
            for n in ('icon', 'fg', 'bg'): (t / f'{n}.png').write_bytes(n.encode())
            import subprocess, zipfile
            subprocess.run([sys.executable, str(REPO / 'nxnative/dm/android/apk/mkapk.py'), str(so), str(t / 'a.apk'), str(t / 'k.json'), '--lib', 'dmhost',
                            '--icon', str(t / 'icon.png'), '--icon-fg', str(t / 'fg.png'), '--icon-bg', str(t / 'bg.png')], check=True, capture_output=True)
            with zipfile.ZipFile(t / 'a.apk') as z:
                self.assertEqual(z.read('res/drawable-nodpi-v4/icon_fg.png'), b'fg'); self.assertEqual(z.read('res/drawable-nodpi-v4/icon_bg.png'), b'bg')
                xml, arsc = z.read('res/drawable-anydpi-v26/icon.xml'), z.read('resources.arsc')
                self.assertIn('adaptive-icon'.encode('utf-16-le'), xml)
                for ref in (0x7f010001, 0x7f010002): self.assertIn(struct.pack('<I', ref), xml)   # background and foreground point at icon_bg and icon_fg
                for s in ('icon_fg', 'icon_bg', 'res/drawable-anydpi-v26/icon.xml'): self.assertIn(s.encode('utf-16-le'), arsc)
            bad = subprocess.run([sys.executable, str(REPO / 'nxnative/dm/android/apk/mkapk.py'), str(so), str(t / 'b.apk'), str(t / 'k.json'), '--icon', str(t / 'icon.png'),
                                  '--icon-fg', str(t / 'fg.png')], capture_output=True)
            self.assertNotEqual(bad.returncode, 0)
        finally:
            shutil.rmtree(t, ignore_errors=True)


class DataPack(unittest.TestCase):
    def test_build(self):
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_pack_'))
        try:
            (t / 'patched').mkdir(); (t / 'patched/main.patched.bin').write_bytes(b'x' * 10)
            (t / 'romfs/Data').mkdir(parents=True); (t / 'romfs/Data/a.bin').write_bytes(b'y' * 20)
            (t / 'aoc/1').mkdir(parents=True); (t / 'aoc/1/d.bin').write_bytes(b'z')
            (t / 'shaders.dmsv').write_bytes(b'DMSV')
            p = profiles.load(POKOPIA)
            man = datapack.build(t / 'out-data', profile=p, version='v196608', display='1.03', patched=t / 'patched', romfs=t / 'romfs', shaders=t / 'shaders.dmsv',
                                 aoc=t / 'aoc', language='ja')
            o = t / 'out-data'
            self.assertTrue((o / 'mods/main.patched.bin').is_file()); self.assertTrue((o / 'RomFS/Data/a.bin').is_file()); self.assertTrue((o / 'aoc/1/d.bin').is_file())
            env = (o / 'env.txt').read_text(encoding='utf-8')
            self.assertIn('DM_LANG=ja', env); self.assertIn('DM_AOC_DIR=/sdcard/Android/data/org.nx2a.pokopia/files/aoc', env)
            self.assertEqual((o / 'settings.txt').read_text(encoding='utf-8'), 'docked=0\nsr=1\nsharpness=50\n')
            self.assertEqual((man['files'], man['bytes'], man['dlc'], man['requires']), (4, 35, [1], []))   # the installer checks requires
            self.assertEqual(datapack.read_manifest(o)['package'], 'org.nx2a.pokopia')
        finally:
            shutil.rmtree(t, ignore_errors=True)

    @unittest.skipUnless(any(Path(p).is_file() for p in pipeline.LETTER_FONTS), 'no letter font on this machine')
    def test_pack_key_names_android_profile(self):   # an edit to android.tsv's rows makes the data pack again (its env.txt is written from them)
        from types import SimpleNamespace as NS
        with tempfile.TemporaryDirectory() as d:
            d = Path(d); (d / 'game.tsv').write_text('x'); (d / 'android.tsv').write_text('status\tboots\n')
            port = NS(g=NS(dir=d), ap=NS(path=d / 'android.tsv'))
            got = pipeline.Port.pack_profile_files(port)
            self.assertEqual(got.count(d / 'android.tsv'), 1); self.assertIn(d / 'game.tsv', got)

    def test_button_font(self):   # the Nintendo extension stand-in: made once, in the pack, named in env.txt (Super Mario Bros. Wonder's "Press L+R" drew '?' without it)
        try: from fontTools.ttLib import TTFont
        except ImportError: self.skipTest('no fontTools')
        from types import SimpleNamespace
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_font_'))
        try:
            port = SimpleNamespace(aw=t / 'android', logs=t / 'logs', env=dict(os.environ, PYTHONUTF8='1'), package='org.nx2a.test')
            env, files = pipeline.Port.button_font(port)
            self.assertEqual(env, ['DM_SHARED_FONT_EXT=/sdcard/Android/data/org.nx2a.test/files/nintendo_ext.ttf']); self.assertEqual(list(files), ['nintendo_ext.ttf'])
            cmap = TTFont(files['nintendo_ext.ttf']).getBestCmap()
            self.assertTrue({0xE0E0, 0xE0E1, 0xE0E4, 0xE0E5, 0xE0EF, 0xE100} <= set(cmap))   # A, B, L, R, +, stick
            made = files['nintendo_ext.ttf'].stat().st_mtime_ns
            self.assertEqual(pipeline.Port.button_font(port)[1]['nintendo_ext.ttf'].stat().st_mtime_ns, made)   # reused while the tool and the letters are unchanged
        finally:
            shutil.rmtree(t, ignore_errors=True)


class Experimental(unittest.TestCase):
    def test_ios_profile_copied_with_experimental_android_tsv(self):   # an iOS-only profile is copied out of the repository, never edited in place
        ios_only = '0400D4201C6EA000'   # Mario Tennis Fever: a profile without android.tsv or patches.py
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_exp_')); environ = dict(os.environ)
        try:
            port = pipeline.Port(pipeline.Options(folder=t, experimental=True)); port.env = {}; port.work = t / f'{ios_only}_build'; port.o.keys = None
            g, ap = port.experimental_profile(game.load(ios_only), ios_only)
            self.assertEqual(g.dir, (t / f'{ios_only}_build/profile/{ios_only}').resolve())
            self.assertEqual((ap.status, ap.package), ('experimental', f'org.nx2a.t{ios_only.lower()}'))
            self.assertFalse((REPO / f'nxnative/dm/games/{ios_only}/android.tsv').exists())
            self.assertFalse((g.dir / 'patches.py').exists())   # patch_nso.py finds the per-build cuts in dm/games
            self.assertEqual(os.environ.get('DM_GAMES_FIRST'), '1')
        finally:
            os.environ.clear(); os.environ.update(environ); shutil.rmtree(t, ignore_errors=True)

    @staticmethod
    def _npdm(exefs, flags):   # a main.npdm: META magic, the flags byte (bit 0 Is64BitInstruction) at 0xC
        exefs.mkdir(parents=True, exist_ok=True); d = bytearray(0x80); d[:4] = b'META'; d[0xC] = flags; (exefs / 'main.npdm').write_bytes(bytes(d))

    def test_32bit_game_refused(self):   # issue #161: Rune Factory 4 Special is AArch32 (flags 0x0); every 64-bit game has bit 0 set (0x27, 0x37)
        from porter.upstream import BuildError, nsp
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_32_'))
        try:
            nsp.require_64bit(t, 'no npdm')   # no main.npdm: nothing to judge, the run goes on
            self._npdm(t, 0x37); nsp.require_64bit(t, 'a 64-bit game')
            self._npdm(t, 0x00)
            with self.assertRaisesRegex(BuildError, r'32-bit \(AArch32\)'): nsp.require_64bit(t, 'Rune Factory 4 Special')
        finally: shutil.rmtree(t, ignore_errors=True)

    def test_32bit_reused_provisional_profile_refused(self):   # a provisional profile an older porter wrote for a 32-bit game is not reused
        from porter.upstream import BuildError
        tid = '010051D00E3A4000'; t = Path(tempfile.mkdtemp(prefix='nx2a_test_32_')); environ = dict(os.environ)
        try:
            d = t / f'{tid}_build/profile/{tid}'; d.mkdir(parents=True); (d / 'game.tsv').write_text(f'title_id\t{tid}\n')
            self._npdm(t / f'{tid}_survey/extract/ExeFS', 0x00)
            port = pipeline.Port(pipeline.Options(folder=t, experimental=True)); port.env = {}; port.work = t / f'{tid}_build'
            with self.assertRaisesRegex(BuildError, '32-bit'): port.experimental_profile(None, tid)
        finally:
            os.environ.clear(); os.environ.update(environ); shutil.rmtree(t, ignore_errors=True)

    def test_dynsyms_elf32_is_named(self):   # an AArch32 module's ELF32 dynamic entries read as 64-bit ones have no DT_SYMTAB: a ValueError that says so, not KeyError: 6
        sys.path.insert(0, str(REPO / 'nxnative/dm/tools')); import nso_syms
        img = bytearray(0x400); struct.pack_into('<I', img, 4, 0x100); img[0x100:0x104] = b'MOD0'; struct.pack_into('<i', img, 0x104, 0x100)
        for i, (tag, v) in enumerate([(1, 1), (1, 0x4b), (0x15, 0), (6, 0x300), (5, 0x340), (0, 0)]): struct.pack_into('<II', img, 0x200 + i * 8, tag, v)   # Elf32_Dyn
        with self.assertRaisesRegex(ValueError, 'not a 64-bit NSO'): nso_syms.dynsyms(bytes(img))

    def test_crash_log(self):   # an error porter does not expect: the traceback goes to <build folder>/logs/crash.log, and the error is raised again
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_crash_'))
        try:
            port = pipeline.Port.__new__(pipeline.Port); port.work = t / 'X_build'
            def boom(): return {}[6]
            port._run = boom
            with self.assertRaises(KeyError): port.run()
            self.assertIn('KeyError: 6', (t / 'X_build/logs/crash.log').read_text(encoding='utf-8'))
        finally: shutil.rmtree(t, ignore_errors=True)


class Misc(unittest.TestCase):
    def test_config_roundtrip(self):
        config.set_value('device', 'abc:5555'); self.assertEqual(config.load()['device'], 'abc:5555')
        with self.assertRaises(KeyError): config.set_value('nope', 'x')

    def test_version_code_grows_with_updates(self):
        self.assertLess(pipeline.version_code('v0'), pipeline.version_code('v65536'))
        self.assertEqual(pipeline.version_code('v196608'), 196609)

    def test_version_code_offset(self):   # a rebuild lifted above an earlier one, still below the next game version's port
        self.assertEqual(pipeline.version_code('v589824', 1), 589826)
        self.assertLess(pipeline.version_code('v65536', pipeline.VERCODE_OFFSET_MAX), pipeline.version_code('v131072'))
        for bad in (-1, pipeline.VERCODE_OFFSET_MAX + 1):
            with self.assertRaises(pipeline.BuildError): pipeline.version_code('v65536', bad)

    def test_install_downgrade_names_the_offset(self):   # a refused downgrade says what is installed and how to lift the rebuild above it
        from porter.adb import Adb, AdbError
        a = Adb('adb')
        def run(*x, **_):
            if x[0] == 'install': raise AdbError('adb install: Failure [INSTALL_FAILED_VERSION_DOWNGRADE: Downgrade detected: Update version code 589825 is older than current 589826]')
            return '    versionCode=589826 minSdk=29 targetSdk=34\n'
        a.run = run
        with self.assertRaises(AdbError) as e: a.install('x.apk', 'org.nx2a.test')
        self.assertIn('(589826)', str(e.exception)); self.assertIn('--vercode-offset', str(e.exception))

    def test_derived_alias_headroom(self):   # issue #26: a derived profile of a game with virtual address memory gets 8 GB more alias region, the heap unchanged
        d = profile_dir([('status', 'playable')])
        try:
            t = d / 'game.tsv'; base = t.read_text(encoding='utf-8')
            t.write_text(base + '# memory\nmem_reserve\t0x140000000\nmem_alias\t0x118000000\nmem_stack\t0x10000000\nsys_resource\t0x1000000\n', encoding='utf-8')
            self.assertEqual(pipeline.alias_headroom(t), (0x118000000, 0x318000000))
            g = game.load(d.name)
            self.assertEqual((g.int('mem_reserve'), g.int('mem_alias'), g.int('mem_stack')), (0x340000000, 0x318000000, 0x10000000))
            self.assertIn('# porter: 8 GB more alias region', t.read_text(encoding='utf-8'))
            vam = base + 'mem_reserve\t0x140000000\nmem_alias\t0x118000000\nmem_stack\t0x10000000\nsys_resource\t0x1000000\n'
            t.write_text(vam, encoding='utf-8'); self.assertEqual(pipeline.alias_headroom(t, 16), (0x118000000, 0x518000000))   # --alias-headroom 16
            self.assertIn('# porter: 16 GB more alias region', t.read_text(encoding='utf-8'))
            t.write_text(vam, encoding='utf-8'); self.assertIsNone(pipeline.alias_headroom(t, 0)); self.assertEqual(t.read_text(encoding='utf-8'), vam)   # 0: as it is
            for rows in ('sys_resource\t0x0\n', ''):   # no virtual address memory, or a profile older than the key (heap games): as it is
                t.write_text(base + 'mem_reserve\t0x100000000\nmem_alias\t0x10000000\nmem_stack\t0x10000000\n' + rows, encoding='utf-8')
                self.assertIsNone(pipeline.alias_headroom(t)); self.assertIsNone(pipeline.alias_headroom(t, 16))
                self.assertEqual(game.load(d.name).int('mem_alias'), 0x10000000)
        finally: shutil.rmtree(d.parent, ignore_errors=True); os.environ.pop('DM_GAMES_DIR', None)

    def test_mt_replay_option(self):   # --mt-replay: off unless given; the port's env rows then end with DM_VK_MT_REPLAY=1 (gfx_vk_dq.c)
        from porter import cli
        self.assertTrue(cli._parser().parse_args(['port', 'x', '--mt-replay']).mt_replay); self.assertFalse(cli._parser().parse_args(['port', 'x']).mt_replay)
        self.assertFalse(pipeline.Options(Path(".")).mt_replay)

    def test_shared_font_option(self):   # --shared-font FILE: parsed, and a file that is not a .ttf fails before any stage
        from porter import cli
        self.assertEqual(cli._parser().parse_args(['port', 'x', '--shared-font', 'cjk.ttf']).shared_font, 'cjk.ttf')
        self.assertIsNone(cli._parser().parse_args(['port', 'x']).shared_font)
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_game_'))
        try:
            (t / 'cjk.ttc').write_bytes(b'x')
            for bad in ('cjk.ttc', 'missing.ttf'):
                with self.assertRaisesRegex(pipeline.BuildError, 'shared-font'): pipeline.Port(pipeline.Options(t, shared_font=t / bad)).run()
        finally: shutil.rmtree(t, ignore_errors=True)

    def test_vulkan_driver_option(self):   # --vulkan-driver FILE: parsed, and a file that is not a .so library fails before any stage
        from porter import cli
        self.assertEqual(cli._parser().parse_args(['port', 'x', '--vulkan-driver', 'libvulkan_freedreno.so']).vulkan_driver, 'libvulkan_freedreno.so')
        self.assertIsNone(cli._parser().parse_args(['port', 'x']).vulkan_driver)
        # the APK carries it as lib*.so, the only names the package manager extracts; env.txt's DM_VK_DRIVER names that file
        self.assertEqual(pipeline.driver_lib_name(Path('/d/libvulkan_freedreno.so')), 'libvulkan_freedreno.so')
        self.assertEqual(pipeline.driver_lib_name(Path('/d/vulkan.purple.so')), 'libvulkan.purple.so')
        self.assertEqual(pipeline.driver_lib_name('vulkan.freedreno.so'), 'libvulkan.freedreno.so')
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_game_'))
        try:
            with self.assertRaises(pipeline.BuildError): pipeline.Port(pipeline.Options(t, vulkan_driver=t / 'driver.txt')).run()
        finally: shutil.rmtree(t, ignore_errors=True)

    def test_alias_headroom_option(self):   # --alias-headroom: parsed, checked before any stage, and kept as None (automatic) when not given
        from porter import cli
        self.assertEqual(cli._parser().parse_args(['port', 'x', '--alias-headroom', '16']).alias_headroom, 16)
        self.assertIsNone(cli._parser().parse_args(['port', 'x']).alias_headroom)
        for ok in (None, 0, pipeline.ALIAS_HEADROOM_MAX): self.assertEqual(pipeline.alias_headroom_gb(ok), ok)
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_game_'))
        try:
            for bad in (-1, pipeline.ALIAS_HEADROOM_MAX + 1):
                with self.assertRaises(pipeline.BuildError) as e: pipeline.Port(pipeline.Options(folder=t, alias_headroom=bad)).run()
                self.assertIn('--alias-headroom', str(e.exception))
        finally: shutil.rmtree(t, ignore_errors=True)

    def test_mem_profile(self):   # --alias-headroom on a version the profile was brought up on: a copy in profile-mem/ in front, without patches.py; none without the option
        d = profile_dir([('status', 'playable')]); environ = dict(os.environ); t = Path(tempfile.mkdtemp(prefix='nx2a_test_build_'))
        try:
            (d / 'game.tsv').write_text((d / 'game.tsv').read_text(encoding='utf-8') + 'mem_reserve\t0x140000000\nmem_alias\t0x118000000\nmem_stack\t0x10000000\nsys_resource\t0x1000000\n',
                                        encoding='utf-8')
            (d / 'patches.py').write_text('CUTS = {}\n', encoding='utf-8')
            port = pipeline.Port(pipeline.Options(folder=t, alias_headroom=16)); port.env = {}; port.work = t; port.g = game.load(d.name)
            port.mem_profile()
            self.assertEqual(port.g.dir, (t / 'profile-mem' / d.name).resolve())
            self.assertEqual((port.g.int('mem_alias'), port.g.int('mem_reserve')), (0x518000000, 0x540000000))
            self.assertFalse((port.g.dir / 'patches.py').exists()); self.assertEqual(os.environ.get('DM_GAMES_FIRST'), '1')
            shutil.rmtree(t / 'profile-mem')   # as extract() does before it
            port.o.alias_headroom = None; port.g = game.load(d.name); port.mem_profile()
            self.assertFalse((t / 'profile-mem').exists()); self.assertEqual(port.g.dir, d.resolve())
        finally:
            os.environ.clear(); os.environ.update(environ); shutil.rmtree(d.parent, ignore_errors=True); shutil.rmtree(t, ignore_errors=True)

    def test_lost_patches(self):   # issue #26: a derived module of another build than the tested one, which has cuts, is named; one with cuts of its own, or no cuts lost, is not
        d = Path(tempfile.mkdtemp(prefix='nx2a_test_exefs_'))
        try:
            for m, bid in (('main', 'aa' * 16), ('sdk', 'bb' * 16), ('subsdk0', 'cc' * 16)): (d / m).write_bytes(b'NSO0' + bytes(0x3c) + bytes.fromhex(bid))
            builds = {'v65536': {'display': '1.1.0', 'main': '11' * 16, 'sdk': '22' * 16, 'subsdk0': 'cc' * 16}}
            table = {'22' * 16: ('dm/tools/sdk_patches.py', ['AddressRegionManager constructor: node area limit', 'AddressRegionManager constructor: length']), '33' * 16: ('x', ['y'])}
            lost = pipeline.lost_patches(builds, d, ['main', 'sdk', 'subsdk0'], table)
            self.assertEqual(len(lost), 1); self.assertTrue(lost[0].startswith('sdk build bbbbbbbb… is not the tested 22222222…'))
            self.assertIn('2 registered patches (dm/tools/sdk_patches.py: AddressRegionManager constructor)', lost[0])
            table['bb' * 16] = ('dm/tools/sdk_patches.py', ['z'])   # the derived build has cuts of its own
            self.assertEqual(pipeline.lost_patches(builds, d, ['main', 'sdk', 'subsdk0'], table), [])
            self.assertIn('1643a838814f9c10c696f930ed681e7f', pipeline.registered_patches())   # the real files load (OoT's SDK 22 cut; 5b050c55 went to the engine-wide rules, nxnative 56e4f2ab9)
        finally: shutil.rmtree(d, ignore_errors=True)

    def test_app_stem(self):
        self.assertEqual(pipeline.app_stem(game.load(POKOPIA), 'Pokopia'), 'PokemonPokopia')

    def test_disk_space(self):   # twice the game files, less what the build folder holds, plus 1 GB
        from types import SimpleNamespace as NS
        d = Path(tempfile.mkdtemp(prefix='nx2a_test_game_')); (d / 'g.nup').write_bytes(b'\0' * 2**20); work = d / 'build'
        p = NS(o=NS(folder=d), nup=d / 'g.nup', work=work); real = shutil.disk_usage
        try:
            shutil.disk_usage = lambda _: NS(free=2**30 + 2**20)
            with self.assertRaises(pipeline.BuildError): pipeline.Port.check_space(p)
            work.mkdir(); (work / 'x').write_bytes(b'\0' * 2**20); pipeline.Port.check_space(p)   # a build folder already there counts
        finally: shutil.disk_usage = real


class FpsLocker(unittest.TestCase):   # porter/fpslocker.py: FPSLocker-Warehouse configs → the host's rows (hle_fpslock.c DM_FPS_LOCKS) and the rewriter's cuts
    BID = 'd49165c05ead8ae140f189aa97934f39'
    UNITY = ('ALL_FPS:\n  # Vsync\n  -\n    type: evaluate_write\n    address: [MAIN, 0x7A642D8]\n    value_type: int32\n    value: VSYNC_TARGET\n'
             '  -\n    type: evaluate_write\n    address: [MAIN, 0x7A642E4]\n    value_type: float\n    value: "1 / FPS_LOCK_TARGET"\n')   # the shape of Viractal 1.4.5's config

    def rows(self, text, image=b''):
        from porter import fpslocker
        tsv, cuts = fpslocker.convert(text, image, self.BID, 'test')
        return [l.split('\t') for l in tsv.splitlines() if not l.startswith('#')], cuts

    def test_unity_vsync_and_frame_time(self):   # 2 vsyncs / 1/30 s at 30; 1 vsync / 1/62 s at 60 (FPS_LOCK_TARGET is the target + 2 at the refresh rate)
        rows, cuts = self.rows(self.UNITY)
        self.assertEqual(rows[0], ['build', self.BID]); self.assertEqual(cuts, [])
        self.assertEqual(rows[1][1:], ['int32', '0x7a642d8', '2', '1', '-'])
        self.assertEqual(rows[2][1:3], ['float', '0x7a642e4']); self.assertAlmostEqual(float(rows[2][3]), 1 / 30); self.assertAlmostEqual(float(rows[2][4]), 1 / 62)

    def test_expressions(self):
        from porter.fpslocker import evaluate
        self.assertEqual(evaluate('TruncDec(FRAMETIME_TARGET, 2)', 30), 33.33); self.assertEqual(evaluate('2^3', 60), 8)
        self.assertEqual(evaluate('VSYNC_TARGET', 60), 1); self.assertEqual(evaluate('floor(FPS_TARGET / 7)', 60), 8)
        with self.assertRaises(Exception): evaluate('__import__("os")', 60)

    def test_pointers_lists_and_compares(self):
        rows, _ = self.rows('ALL_FPS:\n  -\n    type: compare\n    compare_address: [MAIN, 0x10, 0x8]\n    compare_type: "!="\n    compare_value_type: int8\n    compare_value: 0\n'
                            '    address: [MAIN, 0x20, 0x30, -4]\n    value_type: int32\n    value: [2, 2]\n  -\n    type: block\n    what: timing\n')
        self.assertEqual(rows[1][1:], ['int32', '0x20,0x30,-0x4', '2,2', '2,2', 'int8 0x10,0x8 != 0'])
        self.assertEqual(len(rows), 2)   # block timing is FPSLocker's own frame delay: dropped

    def test_refused_whole(self):   # entries work together: one the host cannot apply refuses the config
        from porter import fpslocker
        for text in (self.UNITY + 'DECLARATIONS:\n  -\n    type: variable\n    name: x\n    value_type: float\n    default_value: 0\n',
                     self.UNITY + 'MASTER_WRITE:\n  -\n    type: asm_a64\n    main_offset: 0x10\n    instructions: [[b.ne, :goto1], [nop], :goto1, [nop]]\n',   # labels parse
                     'ALL_FPS:\n  -\n    type: write\n    address: [HEAP, 0x10]\n    value_type: int32\n    value: 1\n',
                     'ALL_FPS:\n  -\n    type: compare\n    compare_address: [MAIN, 0x10]\n    compare_type: "=="\n    compare_value_type: int8\n    compare_value: 1\n    value_type: refresh_rate\n    value: 30\n',
                     'ALL_FPS: [\n'):
            with self.assertRaises(fpslocker.Refused): fpslocker.convert(text, b'', self.BID)

    def test_master_write_bytes_are_cuts(self):   # the original bytes come from main's image, so the rewriter can assert them
        image = bytes(range(256)) * 4
        _, cuts = self.rows(self.UNITY + 'MASTER_WRITE:\n  -\n    type: bytes\n    main_offset: 0x10\n    value_type: uint8\n    value: [0x1F, 0x20, 0x03]\n', image)
        self.assertEqual(cuts, [(0x10, '101112', '1f2003', 'FPSLocker-Warehouse MASTER_WRITE entry 1')])
        from porter import fpslocker
        ns = {}; exec(fpslocker.patches_py(self.BID, cuts), ns); self.assertEqual(ns['CUTS'][self.BID][0][:3], (0x10, '101112', '1f2003'))

    def test_url(self):
        from porter import fpslocker
        self.assertTrue(fpslocker.url('0100fd501f95a000', self.BID).endswith('/patches/0100FD501F95A000/D49165C05EAD8AE1.yaml'))


class Saves(unittest.TestCase):   # porter/saves.py: the save folders on the device, a .zip or folder to import (no device: the shell answers are made up)
    class FakeAdb:
        def __init__(self, sizes, times, packages=('org.nx2a.a',)): self.sizes, self.times, self.packages, self.cmds = sizes, times, packages, []
        def remote_sizes(self, rdir): return dict(self.sizes)
        def shell(self, script, **kw):
            self.cmds.append(script)
            if script.startswith('pm list packages'): return ''.join(f'package:{p}\n' for p in self.packages)
            if 'stat -c "%Y %n"' in script: return ''.join(f'{t} {n}\n' for n, t in self.times.items())
            return ''

    def test_listing(self):   # newest first; a device save counts with its own; hidden folders (an export still copying) and the request files left out
        from porter import saves
        adb = self.FakeAdb({'20261030-100000/a.dat': 10, '20261030-100000.device/d.dat': 5, '20261029-090000/a.dat': 7, 'result.txt': 40, '.x.part/a.dat': 9, 'console/sub/b.bin': 3},
                           {'20261030-100000': 200, '20261030-100000.device': 200, '20261029-090000': 100, 'console': 300})
        rows = saves.listing(adb, 'org.nx2a.a')
        self.assertEqual([r['name'] for r in rows], ['console', '20261030-100000', '20261029-090000'])
        self.assertEqual((rows[1]['files'], rows[1]['bytes'], rows[1]['device']), (2, 15, True))
        self.assertEqual((rows[0]['files'], rows[0]['bytes'], rows[0]['device']), (1, 3, False))

    def test_pick_app(self):
        from porter import saves
        from porter.upstream import BuildError
        self.assertEqual(saves.pick_app(self.FakeAdb({}, {}), ''), 'org.nx2a.a')
        two = self.FakeAdb({}, {}, ('org.nx2a.a', 'org.nx2a.b'))
        self.assertEqual(saves.pick_app(two, 'org.nx2a.b'), 'org.nx2a.b')
        with self.assertRaises(BuildError): saves.pick_app(two, '')
        with self.assertRaises(BuildError): saves.pick_app(two, 'org.nx2a.c')

    def test_zip(self):   # a .zip of one folder imports that folder; one of loose files imports them; a path out of the archive is refused
        import zipfile
        from porter import saves
        from porter.upstream import BuildError
        t = Path(tempfile.mkdtemp(prefix='nx2a_test_saves_'))
        with zipfile.ZipFile(t / 'one.zip', 'w') as z: z.writestr('MySave/main.dat', b'x'); z.writestr('MySave/sub/b.dat', b'y')
        with zipfile.ZipFile(t / 'loose.zip', 'w') as z: z.writestr('main.dat', b'x'); z.writestr('other.dat', b'y')
        with zipfile.ZipFile(t / 'bad.zip', 'w') as z: z.writestr('../evil.dat', b'x')
        u = Path(tempfile.mkdtemp(dir=t)); self.assertEqual(saves._unpacked(t / 'one.zip', u), u / 'MySave')
        u = Path(tempfile.mkdtemp(dir=t)); self.assertEqual(sorted(p.name for p in saves._unpacked(t / 'loose.zip', u).iterdir()), ['main.dat', 'other.dat'])
        with self.assertRaises(BuildError): saves._unpacked(t / 'bad.zip', Path(tempfile.mkdtemp(dir=t)))
        self.assertEqual(saves._unpacked(t, None), t)   # a folder: as it is


if __name__ == '__main__':
    unittest.main()
