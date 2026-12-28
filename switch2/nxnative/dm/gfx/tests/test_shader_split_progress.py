"""shader_split.py's progress lines: the jobs are counted as they finish, in any order, while the results keep the job order."""
import concurrent.futures as cf
import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import shader_split as split


class PooledProgressTests(unittest.TestCase):
    def test_a_slow_first_job_does_not_hold_the_count(self):
        release = threading.Event()
        def scan(job):   # job 0 is a large archive range: it finishes only after the others
            if job == 0 and not release.wait(10): raise TimeoutError('progress did not report the other 19 jobs')
            return job
        class Output(io.StringIO):
            def write(self, text):
                n = super().write(text)
                if text == 'progress: 19/20': release.set()
                return n
        lines = Output()
        with mock.patch.object(split, 'scan_file', scan), cf.ThreadPoolExecutor(4) as ex, contextlib.redirect_stdout(lines):
            try: results = split.pooled(ex, list(range(20)), 20)
            finally: release.set()   # unblock the worker before the executor joins it if the scan fails
        self.assertEqual(results, list(range(20)))   # the job order, as pool.map gave it
        counts = [l for l in lines.getvalue().split('\n') if l.startswith('progress: ')]
        self.assertIn('progress: 19/20', counts)
        self.assertEqual(counts[-1], 'progress: 20/20')

    def test_batches_and_an_offset_count_every_job_once(self):
        lines = io.StringIO()
        with mock.patch.object(split, 'scan_file', lambda job: job * 2), cf.ThreadPoolExecutor(3) as ex, contextlib.redirect_stdout(lines):
            results = split.pooled(ex, list(range(37)), 40, start=3, chunk=16)
        self.assertEqual(results, [j * 2 for j in range(37)])
        self.assertEqual(lines.getvalue().split('\n')[-2], 'progress: 40/40')   # the 3 jobs before, then all 37 of these


def found(job):   # a scan_file that finds two shaders in each file, one of them in every file
    code = lambda n: bytes([n]) * (100 + n)
    return f'f{job}', {f'k{job}': (f'/f{job}', 'vs', b'ctl' + bytes([job]), code(job)), 'shared': (f'/f{job}', 'ps', b'ctl', code(200))}, {(f'k{job}', 'shared')}, {}


class SpillTests(unittest.TestCase):
    """scan_batch's spill files: the shaders read back from the disk are the ones the workers found, in the job order"""
    def test_shaders_come_back_from_the_spill_files(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(split, 'scan_file', found), mock.patch.object(split, 'SPILL_DIR', d), mock.patch.object(split, 'SPILL', None), contextlib.redirect_stdout(io.StringIO()):
            with cf.ThreadPoolExecutor(1) as ex: results = split.pooled(ex, list(range(20)), 20, chunk=3) + split.pooled(ex, [20, 21], 22, 20)   # the second call appends to the worker's file
            self.assertEqual(len(list(Path(d).iterdir())), 1)
            for job, (rel, uniq, pairs, extra) in enumerate(results):
                want = found(job)
                self.assertEqual((rel, {k: tuple(v) for k, v in uniq.items()}, pairs, extra), want)
                for k, v in uniq.items(): self.assertEqual((v[0], v[1], v[2:4], v[3]), (want[1][k][0], want[1][k][1], want[1][k][2:4], want[1][k][3]))
            del results, uniq, v; split.SPILL.f.close()   # the file goes before the folder does (Windows)

    def test_a_repeated_shader_of_one_file_is_written_once(self):
        ctl, code = split.CTL_MAGIC + bytes(0x87c), bytes(300)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(split, 'SPILL_DIR', d), mock.patch.object(split, 'SPILL', None):
            kept = {}; found = split.spilled([('a', 'vs', ctl, code)], kept) + split.spilled([('b', 'vs', ctl, code), ('c', 'ps', ctl, b'x' * 300)], kept)
            self.assertEqual([tuple(v) for v in found], [('a', 'vs', ctl, code), ('b', 'vs', ctl, code), ('c', 'ps', ctl, b'x' * 300)])
            uniq = split.uniq_keys(found)
            self.assertEqual([v[0] for v in uniq.values()], ['a', 'c'])
            split.spill_refs(uniq); self.assertEqual((Path(d) / f'{os.getpid()}.shaders').stat().st_size, 2 * (len(ctl) + 300))
            split.SPILL.f.close()


if __name__ == '__main__':
    unittest.main()
