"""The RomFS image unpacked in place (porter/pipeline.py unpack_romfs_image): every file whole, and never image and folder in full side by side"""
import sys, tempfile, unittest
from pathlib import Path
from unittest import mock
sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[1] / 'nxnative/dm/tools')]
import romfs_image
from porter import pipeline


class UnpackImage(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.d = Path(t.name) / 'v1'; src = Path(t.name) / 'src'
        self.files = {'a.bin': b'A' * 70001, 'x/empty': b'', 'x/b.bin': bytes(range(256)) * 900, 'x/y/c': b'c', 'z.bin': b'Z' * 50000}
        for n, b in self.files.items(): (src / n).parent.mkdir(parents=True, exist_ok=True); (src / n).write_bytes(b)
        (src / 'nothing').mkdir(); self.d.mkdir(); romfs_image.pack(src, self.d / 'RomFS.img'); self.size = (self.d / 'RomFS.img').stat().st_size

    def content(self): return {p.relative_to(self.d / 'RomFS').as_posix(): p.read_bytes() for p in (self.d / 'RomFS').rglob('*') if p.is_file()}

    def test_whole_and_in_place(self):
        peak = []; real = open
        def spy(p, mode='r', *a, **k):   # what lies on the disk when a file is begun
            if mode == 'wb': peak.append(sum(f.stat().st_size for f in self.d.rglob('*') if f.is_file() and not f.name.endswith('.json')))
            return real(p, mode, *a, **k)
        with mock.patch.object(pipeline, 'open', spy, create=True): pipeline.unpack_romfs_image(self.d)
        self.assertEqual(self.content(), self.files); self.assertTrue((self.d / 'RomFS/nothing').is_dir())
        self.assertLessEqual(max(peak), self.size)
        self.assertEqual([p.name for p in self.d.iterdir() if p.name.startswith('RomFS') and not p.name.endswith('.json')], ['RomFS'])

    def test_stopped_run_leaves_no_short_image(self):
        class Stop(Exception): pass
        real, n = open, []
        def stop(p, mode='r', *a, **k):
            if mode == 'wb': n.append(p)
            if len(n) == 3: raise Stop
            return real(p, mode, *a, **k)
        with mock.patch.object(pipeline, 'open', stop, create=True), self.assertRaises(Stop): pipeline.unpack_romfs_image(self.d)
        self.assertFalse((self.d / 'RomFS.img').exists()); self.assertFalse((self.d / 'RomFS').exists())
        pipeline.drop_partial_unpack(self.d)
        self.assertEqual([p.name for p in self.d.iterdir() if not p.name.endswith('.json')], [])


if __name__ == '__main__': unittest.main()
