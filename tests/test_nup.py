"""NUP containers (porter/nup.py), made here: read, checked against damage, extracted, and taken by the porter's scan."""
import hashlib
import io
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from porter import dumps, nup, pipeline
from porter.upstream import BuildError

APP = 0x0100000000AAA000


def make(packages, codec=nup.ZSTD, sha=None):
    """packages: [(title, kind, version, {'exefs': {…}, 'romfs': {…}}, {meta kind: bytes})], a folder as {name: bytes or folder} → the container's bytes"""
    dirs, files, slots, pool, blobs, metas = [], [], [], bytearray(), [], []
    def name(n):
        n = n.encode(); pool.extend(n); return len(pool) - len(n), len(n)
    def folder(n, tree):
        i = len(dirs); dirs.append(None); kids = []
        for k, v in tree.items():
            if isinstance(v, dict): kids.append(('d', folder(k, v)))
            else: files.append((name(k), v)); kids.append(('f', len(files) - 1))
        dirs[i] = (name(n), kids); return i
    pk = []
    for title, kind, ver, tree, meta in packages:
        root = folder('', tree); sub = {dirs_name: next((i for t, i in dirs[root][1] if t == 'd' and pool[dirs[i][0][0]:sum(dirs[i][0])].decode() == dirs_name), nup.NONE) for dirs_name in ('exefs', 'romfs')}
        pk.append((title, root, sub['exefs'], sub['romfs'], ver, kind)); metas.append(b''.join(struct.pack('<HHI', t, 0, len(b)) + b for t, b in meta.items()))
    table = []
    for (o, n), kids in dirs: table.append(nup.DIR.pack(o, n, len(slots), len(kids), 0)); slots += [i if t == 'd' else len(dirs) + i for t, i in kids]
    toc_size = nup.TOC.size + len(pk) * nup.PKG.size + len(dirs) * nup.DIR.size + len(files) * nup.FILE.size + 4 * len(slots) + len(pool)
    at = data = (nup.SUPER.size + toc_size + 15) // 16 * 16; recs = []; body = bytearray()
    for (o, n), b in files:
        c = dumps.zstd_mod().compress(b) if codec == nup.ZSTD and b else b
        recs.append(nup.FILE.pack(o, n, len(b), at + len(body) if b else 0, len(c), sha or hashlib.sha256(b).digest(), codec if b else 0, 0, 0)); body += c; body += bytes(-len(body) % 16)
    prec = []
    for (title, root, exe, rom, ver, kind), m in zip(pk, metas): prec.append(nup.PKG.pack(title, root, exe, rom, ver, kind, 0, 0, 0, at + len(body), len(m))); body += m
    toc = nup.TOC.pack(b'TOC\1', len(pk), len(dirs), len(files), toc_size - len(pool), len(pool), 0) + b''.join(prec + table + recs) + struct.pack(f'<{len(slots)}I', *slots) + pool
    head = nup.SUPER.pack(b'NUP\1', nup.SUPER.size, 1, nup.SUPER.size, len(toc), hashlib.sha256(toc).digest(), data, data + len(body), len(pk), 0, bytes(16), bytes(32))
    return head + toc + bytes(data - len(head) - len(toc)) + body


GAME = {'exefs': {'main': b'code' * 5000, 'main.npdm': b'META'}, 'romfs': {'data': {'a.bin': b'a' * 100000, 'empty': b''}, 'b.txt': b'b'}}
WHOLE = [(APP, nup.BASE, 0, {}, {nup.NACP: b'nacp', nup.ICONS: b'\2ja' + struct.pack('<I', 2) + b'JA' + b'\5en-US' + struct.pack('<I', 2) + b'EN'}), (APP, nup.UPDATE, 65536, GAME, {})]


class NupTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='nx2a_nup_'); self.addCleanup(t.cleanup); self.root = Path(t.name)

    def box(self, packages=WHOLE, name='Game.nup', **k):
        p = self.root / name; p.write_bytes(make(packages, **k)); return p

    def test_an_update_that_is_the_whole_game(self):
        for codec in (nup.RAW, nup.ZSTD):
            with self.subTest(codec=codec), nup.Nup(self.box(codec=codec)) as n:
                self.assertEqual((n.app(), list(n.versions()), n.dlc()), (APP, ['v65536'], {}))
                out = self.root / f'out{codec}'; files, size = n.extract('v65536', out)
                self.assertEqual((files, size), (5, 20000 + 4 + 100000 + 1))
                self.assertEqual((out / 'ExeFS/main').read_bytes(), b'code' * 5000)
                self.assertEqual((out / 'RomFS/data/a.bin').read_bytes(), b'a' * 100000)
                self.assertEqual((out / 'RomFS/data/empty').read_bytes(), b'')
                self.assertEqual(((out / 'control.nacp').read_bytes(), (out / 'icon.jpg').read_bytes()), (b'nacp', b'EN'))

    def test_base_update_and_dlc(self):
        p = self.box([(APP, nup.BASE, 0, GAME, {}), (APP + 0x800, nup.UPDATE, 65536, {'exefs': {'main': b'new'}}, {}), (APP + 0x1003, nup.DLC, 0, {'romfs': {'dlc': b'3'}}, {})])
        with nup.Nup(p) as n:
            self.assertEqual((set(n.versions()), list(n.dlc())), ({'v0', 'v65536'}, [APP + 0x1003]))
            n.extract('v65536', self.root / 'o')   # the update has no RomFS of its own: the base game's
            self.assertEqual(((self.root / 'o/ExeFS/main').read_bytes(), (self.root / 'o/RomFS/b.txt').read_bytes()), (b'new', b'b'))

    def test_damage_is_refused(self):
        good = make(WHOLE); toc = bytearray(good); toc[nup.SUPER.size + 60] ^= 1
        for what, b in (('cut short', good[:-5]), ('table', bytes(toc)), ('empty', b''), ('another file', b'PFS0' + bytes(300)), ('version', b'NUP\2' + good[4:])):
            with self.subTest(what):
                p = self.root / 'bad.nup'; p.write_bytes(b)
                with self.assertRaises(BuildError): nup.Nup(p)
        for codec in (nup.RAW, nup.ZSTD):
            with nup.Nup(self.box(codec=codec, sha=bytes(32))) as n, self.assertRaisesRegex(BuildError, 'SHA-256'): n.extract('v65536', self.root / 'x')

    def test_a_file_longer_than_its_record_stops_early(self):
        with nup.Nup(self.box([(APP, nup.UPDATE, 65536, {'exefs': {'main': bytes(50 << 20)}, 'romfs': {'a': b'1'}}, {})])) as n:
            f = n.files[0]; n.files[0] = (f[0], 1000, *f[2:]); out = io.BytesIO()
            with self.assertRaisesRegex(BuildError, 'longer than its record'): n.write(0, out)
            self.assertLess(len(out.getvalue()), 2000)

    def test_a_name_that_leaves_the_folder_is_refused(self):
        for bad in ('..', 'a/b', 'a\\b', ''):
            with self.subTest(bad), nup.Nup(self.box([(APP, nup.UPDATE, 65536, {'exefs': {'main': b'1'}, 'romfs': {bad: b'1'}}, {})])) as n, self.assertRaisesRegex(BuildError, 'invalid name'):
                n.extract('v65536', self.root / 'x')

    def test_scan_takes_the_container_and_dlc_beside_it(self):
        p = self.box()
        for name in (f'Extra [{APP + 0x1001:016X}].nsp', f'Other [{APP:016X}].nsp'): (self.root / name).write_bytes(dumps._pfs0_header(['x'], [1]) + b'x')
        with patch.object(pipeline, 'say'): app, fam = pipeline.scan(self.root, None)
        self.assertEqual((app, fam['base'], fam['updates'], [t for t, _, _ in fam['dlc']]), (APP, p, [(65536, p)], [APP + 0x1001]))
        self.assertEqual(pipeline.versions_of(fam, {}), {'v65536': p})
        self.assertFalse(pipeline.nup_only(self.root)); self.assertTrue(pipeline.nup_only(self.root, p))

    def test_the_stages_extract_versions_and_dlc(self):
        self.box([*WHOLE, (APP + 0x1002, nup.DLC, 0, {'romfs': {'in.txt': b'2'}}, {})]); beside = self.root / f'Extra [{APP + 0x1001:016X}].nsp'; beside.write_bytes(dumps._pfs0_header(['x'], [1]) + b'x')
        port = pipeline.Port.__new__(pipeline.Port); port.work = self.root / 'work'; port.logs = port.work / 'logs'; port.env = {}; port.unpacked = {}; port.versions = ['v65536']
        port.g = {'romfs_marker': 'b.txt'}; port.o = SimpleNamespace(keys='KEYS'); ran = []
        def run(cmd, log, env=None): ran.append(cmd); cmd[4].mkdir(parents=True)
        with patch.object(pipeline, 'say'), patch.object(pipeline, 'PROG', MagicMock()), patch.object(pipeline.nsp, 'run', run):
            port.app, port.fam = pipeline.scan(self.root, None)
            for _ in range(2):   # the second run reuses both
                d = port.extract_nup(port.work / 'extract')['v65536']; aoc = port.nup_dlc('NX')
                self.assertEqual(((d / 'RomFS/b.txt').read_bytes(), (d / 'ExeFS/main.npdm').read_bytes(), (aoc / '2/in.txt').read_bytes()), (b'b', b'META', b'2'))
                self.assertEqual([c[:4] + c[5:] for c in ran], [['NX', 'KEYS', '--aoc', beside, f'{APP + 0x1001:x}']])

    def test_two_containers_are_refused(self):
        self.box(); self.box(name='Second.nup')
        with self.assertRaisesRegex(BuildError, 'more than one NUP'): pipeline.scan(self.root, None)

    def test_a_switch_2_game_says_why_it_cannot_be_ported(self):
        a = 0x0400000000AAA000; self.box([(a, nup.UPDATE, 65536, GAME, {})])
        info = pipeline.inspect(self.root)
        self.assertEqual((info['title_id'], info['supported'], info['experimental']), (f'{a:016X}', False, False)); self.assertIn('NVN2', info['reason'])


if __name__ == '__main__': unittest.main()
