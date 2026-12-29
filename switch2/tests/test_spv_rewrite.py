"""The SPIR-V rewrites after the translation (dm/gfx/tools/dmsh_spv, dm/android/tools/spv_rewrite.py): the real tool, on shaders written the way the translator writes them.
All 6,958 vertex and fragment shaders of Pokémon Pokopia gave byte for byte what the original C++ passes give (2026-12-29); here the cases that matter are small ones."""
import contextlib, io, os, re, shutil, struct, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / 'nxnative/dm/android/tools'))
import spv_rewrite   # noqa: E402

NDKS = [Path(os.environ[k]) for k in ('ANDROID_NDK_HOME', 'ANDROID_NDK_ROOT') if os.environ.get(k)] + sorted((Path.home() / 'Library/Android/sdk/ndk').glob('*'), reverse=True)
SHADER_TOOLS = next((p.parent for n in NDKS for p in n.glob('shader-tools/*/glslc*')), None)

BLOCK = 'layout(std140, binding = 0) uniform B { vec4 data[1024]; } b;\n'
WORD = 'b.data[(o + {0}u) >> 4][((o + {0}u) >> 2) & 3u]'
VERTEX = '#version 450\n' + BLOCK + 'layout(location = 0) in uint idx;\nvoid main() { uint o = idx << 6; gl_Position = vec4(' + ', '.join(WORD.format(k) for k in (16, 20, 24, 28)) + '); }\n'
UNPROVEN = VERTEX.replace('idx << 6', 'idx')   # the component is not a constant: nothing may change
FRAGMENT = ('#version 450\n' + BLOCK + 'layout(location = 0) flat in uint idx; layout(location = 0) out vec4 c;\nvoid main() { uint o = idx << 6; c = vec4(' + ', '.join(WORD.format(k) for k in (0, 4, 8, 12)) + '); }\n')
SINK = ('#version 450\nlayout(binding = 1) uniform sampler2D t; layout(location = 0) flat in ivec2 at; layout(location = 1) in float d; layout(location = 0) out vec4 c;\n'
        'void main() { vec4 v = texelFetch(t, at, 0); if (d > 1.0) { c = vec4(0.0); } else { c = v; } }\n')

# The translator's texelFetch helper: the coordinates scaled by the texture's render scale, which is 1 for every texture here
SCALED = ('#version 450\nlayout(std140, binding = 0) uniform S { uint a; uint b; vec4 c; ivec4 d; ivec4 e; float render_scale[73]; } support_buffer;\nlayout(binding = 1) uniform sampler2D t;\n'
          'layout(location = 0) flat in ivec2 at; layout(location = 0) out vec4 c;\nint scaled(int v) { float scale = abs(support_buffer.render_scale[1]); if (scale == %s) { return v; } return int(float(v) * scale); }\n'
          'void main() { c = texelFetch(t, ivec2(scaled(at.x), scaled(at.y)), 0); }\n')


def ops(spv):   # the opcodes in order
    w = struct.unpack(f'<{len(spv) // 4}I', spv); i, out = 5, []
    while i < len(w): out.append(w[i] & 0xffff); i += w[i] >> 16
    return out


class Answers(unittest.TestCase):
    """What spv_rewrite.py takes from the tool, without the tool"""
    ENTRIES = [(1, 0, b'A' * 8, b'r1'), (2, 5, b'C' * 8, b'r2'), (3, 1, b'F' * 8, b'r3')]

    def run_with(self, stdout, code=0, stderr=b''):
        with mock.patch.object(spv_rewrite.subprocess, 'run', return_value=subprocess.CompletedProcess([], code, stdout, stderr)) as run, contextlib.redirect_stdout(io.StringIO()) as self.said:
            r = spv_rewrite.rewrite(self.ENTRIES, 'tool'); self.sent = run.call_args.kwargs['input']; return r

    def test_only_the_changed_modules_are_replaced(self):
        out, n = self.run_with(struct.pack('<II', 0, 0) + struct.pack('<II', 1, 1) + b'NEW!')
        self.assertEqual((out, n), ([self.ENTRIES[0], self.ENTRIES[1], (3, 1, b'NEW!', b'r3')], 1))
        self.assertEqual(self.sent, struct.pack('<II', 2, 0) + b'A' * 8 + struct.pack('<II', 2, 1) + b'F' * 8)   # the compute shader is not sent

    def test_a_broken_answer_stops_the_build(self):
        whole = struct.pack('<II', 0, 0) + struct.pack('<II', 1, 1) + b'NEW!'
        for bad in (whole[:-2], whole + b'more', struct.pack('<II', 0, 1) + whole[8:]):
            with self.subTest(bad=bad), self.assertRaises(ValueError): self.run_with(bad)
        with self.assertRaises(RuntimeError): self.run_with(whole, code=1)

    def test_a_shader_that_fails_is_named(self):
        self.run_with(struct.pack('<IIII', 0, 0, 0, 1), stderr=b'[RED] module 0: it stays\n'); self.assertIn('[RED] module 0', self.said.getvalue())


@unittest.skipUnless(shutil.which('dotnet') and SHADER_TOOLS, 'needs the .NET SDK and the NDK\'s glslc')
class Tool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='spv-rewrite-'); cls.addClassCleanup(cls.tmp.cleanup); cls.dir = Path(cls.tmp.name)
        p = subprocess.run(['dotnet', 'build', str(REPO / 'nxnative/dm/gfx/tools/dmsh_spv'), '-c', 'Release', '-o', str(cls.dir / 'tool'), '--artifacts-path', str(cls.dir / 'obj'), '-nologo', '-v', 'quiet'], capture_output=True, text=True)
        if p.returncode: raise AssertionError(p.stdout + p.stderr)

    def compiled(self, text, kind):
        src, out = self.dir / f's.{kind}', self.dir / 's.spv'; src.write_text(text, encoding='utf-8')
        subprocess.run([str(SHADER_TOOLS / 'glslc'), '-O0', '--target-env=vulkan1.1', str(src), '-o', str(out)], check=True); return out.read_bytes()

    def rewritten(self, text, kind):
        spv = self.compiled(text, kind); out, n = spv_rewrite.rewrite([(1, 0 if kind == 'vert' else 1, spv, b'')], self.dir / 'tool/dmsh_spv.dll')
        f = self.dir / 'r.spv'; f.write_bytes(out[0][2]); p = subprocess.run([str(SHADER_TOOLS / 'spirv-val'), '--target-env', 'vulkan1.1', str(f)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr); return spv, out[0][2], n

    def test_a_matrix_row_is_one_load(self):
        for text, kind in ((VERTEX, 'vert'), (FRAGMENT, 'frag')):
            with self.subTest(stage=kind):
                before, after, n = self.rewritten(text, kind); self.assertEqual(n, 1)
                self.assertEqual(ops(before).count(81), 0); self.assertEqual(ops(after).count(81), 4)   # OpCompositeExtract: the four words from the one vec4
                self.assertEqual(ops(before).count(61) - ops(after).count(61), 3)                     # OpLoad

    def test_a_component_that_may_vary_stays(self):
        before, after, n = self.rewritten(UNPROVEN, 'vert'); self.assertEqual((n, after), (0, before))

    def test_a_fetch_moves_to_the_path_that_uses_it(self):
        before, after, n = self.rewritten(SINK, 'frag'); self.assertEqual(n, 1)
        self.assertLess(ops(before).index(95), ops(before).index(250)); self.assertGreater(ops(after).index(95), ops(after).index(250))   # OpImageFetch, OpBranchConditional
        self.assertEqual(sorted(ops(before)), sorted(ops(after)))

    def test_the_render_scale_is_known_to_be_one(self):
        before, after, n = self.rewritten(SCALED % '1.0', 'frag'); self.assertEqual((n, len(after), ops(after)), (1, len(before), ops(before)))
        a, b = (struct.unpack(f'<{len(x) // 4}I', x) for x in (before, after)); d = [i for i in range(len(a)) if a[i] != b[i]]
        self.assertEqual(len(d), 1); self.assertEqual(b[d[0]], b[d[0] + 1])   # OpFOrdEqual with 1.0 on both sides
        before, after, n = self.rewritten(SCALED % '2.0', 'frag'); self.assertEqual((n, after), (0, before))

    def test_a_second_run_finds_nothing(self):
        _, after, _ = self.rewritten(FRAGMENT, 'frag'); _, n = spv_rewrite.rewrite([(1, 1, after, b'')], self.dir / 'tool/dmsh_spv.dll'); self.assertEqual(n, 0)


if __name__ == '__main__': unittest.main()
