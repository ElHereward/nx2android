"""2D textures read as buffers made texel buffers (nxnative/dm/android/gfx_vk_bufimage.c) on hand-made SPIR-V modules, built with the host's C compiler.

spirv-as and spirv-val (on PATH) assemble and check them.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / 'nxnative/dm/android/gfx_vk_bufimage.c'
HARNESS = r'''
#define _CRT_SECURE_NO_WARNINGS
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
uint32_t *spv_buffer_images(const uint32_t *w, uint32_t nw, uint32_t set, const uint16_t *bind, uint8_t *hit, int nb, uint32_t *onw);
int main(int argc, char **argv) {   // harness <in.spv> <out.spv>: bindings 1 and 2 of set 0; prints which were rewritten
    (void)argc; FILE *f = fopen(argv[1], "rb"); fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
    uint32_t *w = malloc((size_t)n); if (fread(w, 1, (size_t)n, f) != (size_t)n) return 2; fclose(f);
    uint16_t bind[2] = {1, 2}; uint8_t hit[2]; uint32_t no = 0, *o = spv_buffer_images(w, (uint32_t)(n / 4), 0, bind, hit, 2, &no);
    if (o) { f = fopen(argv[2], "wb"); fwrite(o, 4, no, f); fclose(f); }
    printf("%d%d%s\n", hit[0], hit[1], o ? " written" : ""); free(o); free(w);
    return 0;
}
'''
MODULE = '''
OpCapability Shader
OpMemoryModel Logical GLSL450
OpEntryPoint GLCompute %main "main" %gid
OpExecutionMode %main LocalSize 1 1 1
OpDecorate %gid BuiltIn GlobalInvocationId
OpDecorate %a DescriptorSet 0
OpDecorate %a Binding 1
OpDecorate %b DescriptorSet 0
OpDecorate %b Binding 2
%void = OpTypeVoid
%fnt = OpTypeFunction %void
%float = OpTypeFloat 32
%int = OpTypeInt 32 1
%uint = OpTypeInt 32 0
%v3uint = OpTypeVector %uint 3
%v2int = OpTypeVector %int 2
%v2float = OpTypeVector %float 2
%v4float = OpTypeVector %float 4
%pin = OpTypePointer Input %v3uint
%pfi = OpTypePointer Function %int
%scalet = OpTypeFunction %int %pfi %pfi
%img = OpTypeImage %float 2D 0 0 0 1 Unknown
%simg = OpTypeSampledImage %img
%pimg = OpTypePointer UniformConstant %simg
%gid = OpVariable %pin Input
%a = OpVariable %pimg UniformConstant
%b = OpVariable %pimg UniformConstant
%c0 = OpConstant %int 0
%c14 = OpConstant %int 14
%mask = OpConstant %int 16383
%f0 = OpConstant %float 0
%uv = OpConstantComposite %v2float %f0 %f0
%main = OpFunction %void None %fnt
%entry = OpLabel
%vx = OpVariable %pfi Function
%vz = OpVariable %pfi Function
%g = OpLoad %v3uint %gid
%gx = OpCompositeExtract %uint %g 0
%i = OpBitcast %int %gx
{body}
OpReturn
OpFunctionEnd
%scale = OpFunction %int None %scalet
%p0 = OpFunctionParameter %pfi
%p1 = OpFunctionParameter %pfi
%sl = OpLabel
%sv = OpLoad %int %p0
OpReturnValue %sv
OpFunctionEnd
'''


def fetch(n, var, y='OpShiftRightLogical %int %i %c14', scaled=False, x='OpBitwiseAnd %int %i %mask'):
    s = f'%x{n} = {x}\n%y{n} = {y}\n'
    xs = f'%x{n}'
    if scaled:   # as the translator writes it: the coordinate through a variable and its scale function
        s += f'OpStore %vx %x{n}\nOpStore %vz %c0\n%s{n} = OpFunctionCall %int %scale %vx %vz\n'
        xs = f'%s{n}'
    return s + (f'%co{n} = OpCompositeConstruct %v2int {xs} %y{n}\n%l{n} = OpLoad %simg %{var}\n%m{n} = OpImage %img %l{n}\n'
                f'%t{n} = OpImageFetch %v4float %m{n} %co{n} Lod %c0\n')


SAMPLE = '%ls = OpLoad %simg %{0}\n%ts = OpImageSampleExplicitLod %v4float %ls %uv Lod %f0\n'
TOOLS = [shutil.which(t) for t in ('cc', 'spirv-as', 'spirv-val', 'spirv-dis')]


@unittest.skipUnless(all(TOOLS), 'needs cc and SPIRV-Tools')
class BufferImage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        d = Path(cls.dir.name)
        (d / 'h.c').write_text(HARNESS)
        cls.exe = d / 'harness'
        subprocess.run(['cc', '-O1', '-Wall', '-Wextra', '-Werror', '-o', cls.exe, d / 'h.c', SOURCE], check=True)

    def run_on(self, body):
        d = Path(self.dir.name)
        out = d / 'out.spv'
        out.unlink(missing_ok=True)
        subprocess.run(['spirv-as', '--target-env', 'spv1.3', '-o', d / 'in.spv', '-'], input=MODULE.replace('{body}', body), text=True, check=True)
        subprocess.run(['spirv-val', '--target-env', 'vulkan1.1', d / 'in.spv'], check=True)
        said = subprocess.run([self.exe, d / 'in.spv', out], capture_output=True, text=True, check=True).stdout.split()
        if len(said) == 1:
            self.assertFalse(out.exists())
            return said[0], ''
        subprocess.run(['spirv-val', '--target-env', 'vulkan1.1', out], check=True)
        return said[0], subprocess.run(['spirv-dis', '--no-color', out], capture_output=True, text=True, check=True).stdout

    def test_a_read_by_element_becomes_a_texel_buffer(self):
        for scaled in (False, True):
            hit, text = self.run_on(fetch(1, 'a', scaled=scaled))
            self.assertEqual(hit, '10')
            self.assertIn('OpCapability SampledBuffer', text)
            self.assertEqual(text.count(' Buffer 0 0 0 1 Unknown'), 1)
            self.assertNotIn(' Lod ', text)
            self.assertIn('OpShiftLeftLogical', text)

    def test_two_share_their_types_and_a_filtered_one_stays(self):
        hit, text = self.run_on(fetch(1, 'a') + fetch(2, 'b') + fetch(3, 'a'))
        self.assertEqual(hit, '11')
        self.assertEqual(text.count(' Buffer 0 0 0 1 Unknown'), 1)
        hit, text = self.run_on(fetch(1, 'a') + SAMPLE.format('b'))
        self.assertEqual(hit, '10')
        self.assertIn('OpImageSampleExplicitLod', text)

    def test_other_reads_are_left_alone(self):
        self.assertEqual(self.run_on(fetch(1, 'a') + SAMPLE.format('a')), ('00', ''))
        self.assertEqual(self.run_on(fetch(1, 'a', y='OpShiftRightLogical %int %x1 %c14')), ('00', ''))   # y of another value
        self.assertEqual(self.run_on(fetch(1, 'a', y='OpIAdd %int %i %c14')), ('00', ''))
        self.assertEqual(self.run_on(fetch(1, 'a', x='OpIAdd %int %i %mask')), ('00', ''))
        self.assertEqual(self.run_on(fetch(1, 'a') + fetch(2, 'a', y='OpIAdd %int %i %c0')), ('00', ''))   # one read of two


if __name__ == '__main__':
    unittest.main()
