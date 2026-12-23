"""Vulkan of a 32-bit game (dm/android/vk32_android.c and the generated vk32_gen.h): the 32-bit structures have the layout a 32-bit ARM compiler gives them, and calls
reach a stand-in driver with converted arguments, copy results back, and map memory inside the game's window."""
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host_cc   # noqa: E402

DM = Path(__file__).resolve().parents[1] / 'nxnative/dm'
HEADERS = DM / 'third_party/vulkan-headers/include'
GEN = DM / 'android/vk32_gen.h'

HLE_H = r'''
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
static int g_red;
#define LOG(...) (g_red++, printf(__VA_ARGS__), printf("\n"))
#define die(...) (printf(__VA_ARGS__), abort())
#define DM_GAME_APP_POOL 0x10000000ull
'''
CODE = r'''
#include "vk32_android.c"
#include <assert.h>
#include <sys/mman.h>
int g_is_arm32 = 1; uint8_t *g_guest32_base; uint32_t g_arm32_heap_end = 0xE0000000u;
static char reg_name[64];
uint32_t arm32_hle_register(const char *n) { snprintf(reg_name, sizeof reg_name, "%s", n); return 0x08000010; }
static VkResult map2(VkDevice d, const VkMemoryMapInfo *i, void **pp) { (void)d; const VkMemoryMapPlacedInfoEXT *p = i->pNext;
    assert(i->flags == VK_MEMORY_MAP_PLACED_BIT_EXT && i->size == VK_WHOLE_SIZE && p->pPlacedAddress); *pp = p->pPlacedAddress; return VK_SUCCESS; }
static int n_unmap; static VkResult unmap2(VkDevice d, const VkMemoryUnmapInfo *i) { (void)d; assert(i->flags == VK_MEMORY_UNMAP_RESERVE_BIT_EXT); n_unmap++; return VK_SUCCESS; }
PFN_vkVoidFunction vk_guest_device_fn(const char *n) { return !strcmp(n, "vkMapMemory2") ? (PFN_vkVoidFunction)map2 : (PFN_vkVoidFunction)unmap2; }

static int devs[4];
#define DEV ((VkDevice)&devs[0])
static VkResult d_enum(VkInstance i, uint32_t *n, VkPhysicalDevice *p) { assert(i == (VkInstance)&devs[1]); if (!p) { *n = 2; return VK_SUCCESS; }
    assert(*n == 1); p[0] = (VkPhysicalDevice)&devs[2]; return VK_INCOMPLETE; }
static VkResult d_alloc_cb(VkDevice d, const VkCommandBufferAllocateInfo *a, VkCommandBuffer *o) { assert(d == DEV && a->commandBufferCount == 2 && a->commandPool == (VkCommandPool)0x123456789aull);
    o[0] = (VkCommandBuffer)&devs[2]; o[1] = (VkCommandBuffer)&devs[3]; return VK_SUCCESS; }
static VkResult d_submit(VkQueue q, uint32_t n, const VkSubmitInfo *s, VkFence f) { assert(q == (VkQueue)&devs[1] && n == 2 && f == (VkFence)0xaabbccddeeull);
    assert(!s[0].commandBufferCount && !s[0].pCommandBuffers && s[1].commandBufferCount == 2 && s[1].pCommandBuffers[1] == (VkCommandBuffer)&devs[3]);
    const VkTimelineSemaphoreSubmitInfo *t = s[1].pNext; assert(t && t->sType == VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO && t->signalSemaphoreValueCount == 1 && t->pSignalSemaphoreValues[0] == 77 && !t->pNext); return VK_SUCCESS; }
static void d_props(VkPhysicalDevice pd, VkPhysicalDeviceProperties *p) { (void)pd; memset(p, 0, sizeof *p); strcpy(p->deviceName, "gpu"); p->limits.minMemoryMapAlignment = 4096; p->limits.nonCoherentAtomSize = 64; p->sparseProperties.residencyNonResidentStrict = 1; }
static void d_feat2(VkPhysicalDevice pd, VkPhysicalDeviceFeatures2 *p) { (void)pd; p->features.wideLines = 1; VkPhysicalDeviceTimelineSemaphoreFeatures *t = p->pNext; assert(t && !t->pNext); t->timelineSemaphore = 1; }
static VkResult d_cache(VkDevice d, VkPipelineCache c, size_t *n, void *p) { (void)d; assert(c == (VkPipelineCache)5ull && *n == 100 && p == arm32_ptr(0x9000)); *n = 42; return VK_SUCCESS; }
static VkResult d_query(VkDevice d, VkQueryPool q, uint32_t a, uint32_t b, size_t n, void *p, VkDeviceSize st, VkQueryResultFlags f) { (void)d; assert(q == (VkQueryPool)7ull && a == 1 && b == 2 && n == 32 && p == arm32_ptr(0x9000) && st == 0x500000008ull && f == 3); return VK_NOT_READY; }
static void d_bias(VkCommandBuffer cb, float a, float b, float c) { assert(cb == (VkCommandBuffer)&devs[2] && a == 1.5f && b == -2 && c == 3); }
static VkResult d_gp(VkDevice d, VkPipelineCache c, uint32_t n, const VkGraphicsPipelineCreateInfo *ci, const VkAllocationCallbacks *a, VkPipeline *o) { (void)d; (void)c; assert(n == 1 && !a);
    assert(ci->stageCount == 1 && !strcmp(ci->pStages[0].pName, "main") && ci->pStages[0].pSpecializationInfo->dataSize == 8 && ci->pStages[0].pSpecializationInfo->pMapEntries[1].size == 4 && ci->pStages[0].pSpecializationInfo->pMapEntries[1].constantID == 9);
    assert(!ci->pTessellationState && !ci->pViewportState && ci->pRasterizationState->lineWidth == 1 && ci->basePipelineIndex == -1); o[0] = (VkPipeline)0x1122334455ull; return VK_SUCCESS; }
static VkResult d_alloc(VkDevice d, const VkMemoryAllocateInfo *a, const VkAllocationCallbacks *c, VkDeviceMemory *o) { (void)d; (void)c; static uint64_t k = 0x100; assert(a->allocationSize); *o = (VkDeviceMemory)++k; return VK_SUCCESS; }
static int n_free; static void d_free(VkDevice d, VkDeviceMemory m, const VkAllocationCallbacks *c) { (void)d; (void)m; assert(!c); n_free++; }
static void *d_gpa(void *o, const char *n) { assert(o == (void *)&devs[1]); return strcmp(n, "vkNothing") ? (void *)d_gpa : NULL; }

static arm32_ctx_t c; static uint32_t *stk;
static void call(const char *name, void *fn) { void (*f)(arm32_ctx_t *, void *) = dm_vk32_bridge(name); assert(f); f(&c, fn); assert(!t_arena.used && !t_arena.more); }
static uint32_t *W(uint32_t a) { return arm32_ptr(a); }
#define REGS(a, b, d, e) (c.r[0] = (a), c.r[1] = (b), c.r[2] = (d), c.r[3] = (e))

int main(void) {
    g_guest32_base = mmap(NULL, 1ull << 32, PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0); assert(g_guest32_base != MAP_FAILED);
    assert(!mprotect(g_guest32_base, 0x100000, PROT_READ | PROT_WRITE)); c.r[13] = 0x80000; stk = W(0x80000);
    uint32_t dev = vk32_token(DEV), t1 = vk32_token(&devs[1]);
    assert(dev && dev != t1 && vk32_token(DEV) == dev && vk32_obj(dev) == DEV && !vk32_obj(0) && !vk32_token(NULL));

    REGS(t1, 0x1000, 0, 0); call("vkEnumeratePhysicalDevices", d_enum); assert(!c.r[0] && W(0x1000)[0] == 2);
    W(0x1000)[0] = 1; W(0x1010)[1] = 0xdead; REGS(t1, 0x1000, 0x1010, 0); call("vkEnumeratePhysicalDevices", d_enum);
    assert(c.r[0] == VK_INCOMPLETE && vk32_obj(W(0x1010)[0]) == &devs[2] && W(0x1010)[1] == 0xdead);

    *(VkCommandBufferAllocateInfo_32 *)W(0x2000) = (VkCommandBufferAllocateInfo_32){VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, 0, (VkCommandPool)0x123456789aull, 0, 2};
    REGS(dev, 0x2000, 0x2100, 0); call("vkAllocateCommandBuffers", d_alloc_cb); assert(vk32_obj(W(0x2100)[1]) == &devs[3]);

    VkSubmitInfo_32 *si = (void *)W(0x3000); si[0] = (VkSubmitInfo_32){.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO}; si[1] = (VkSubmitInfo_32){.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = 0x3200, .commandBufferCount = 2, .pCommandBuffers = 0x2100};
    W(0x3200)[0] = 0x7ffffff0; W(0x3200)[1] = 0x3240;   // unknown: skipped with a red line, what follows is kept
    *(VkTimelineSemaphoreSubmitInfo_32 *)W(0x3240) = (VkTimelineSemaphoreSubmitInfo_32){.sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO, .signalSemaphoreValueCount = 1, .pSignalSemaphoreValues = 0x3300}; *(uint64_t *)W(0x3300) = 77;
    REGS(t1, 2, 0x3000, 0xbad); *(uint64_t *)stk = 0xaabbccddeeull; int red = g_red; call("vkQueueSubmit", d_submit); assert(!c.r[0] && g_red == red + 1);

    REGS(vk32_token(&devs[2]), 0x4000, 0, 0); call("vkGetPhysicalDeviceProperties", d_props); VkPhysicalDeviceProperties_32 *pp = (void *)W(0x4000);
    assert(!strcmp(pp->deviceName, "gpu") && pp->limits.minMemoryMapAlignment == 4096 && pp->limits.nonCoherentAtomSize == 64 && pp->sparseProperties.residencyNonResidentStrict == 1);
    VkPhysicalDeviceFeatures2_32 *f2 = (void *)W(0x5000); f2->sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2; f2->pNext = 0x5800; VkPhysicalDeviceTimelineSemaphoreFeatures_32 *tf = (void *)W(0x5800); tf->sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_TIMELINE_SEMAPHORE_FEATURES;
    REGS(vk32_token(&devs[2]), 0x5000, 0, 0); call("vkGetPhysicalDeviceFeatures2KHR", d_feat2); assert(f2->features.wideLines == 1 && f2->pNext == 0x5800 && tf->timelineSemaphore == 1);

    W(0x6000)[0] = 100; W(0x6000)[1] = 0xdead; REGS(dev, 0xbad, 5, 0); stk[0] = 0x6000; stk[1] = 0x9000; call("vkGetPipelineCacheData", d_cache); assert(W(0x6000)[0] == 42 && W(0x6000)[1] == 0xdead);
    REGS(dev, 0xbad, 7, 0); stk[0] = 1; stk[1] = 2; stk[2] = 32; stk[3] = 0x9000; *(uint64_t *)(stk + 4) = 0x500000008ull; stk[6] = 3; call("vkGetQueryPoolResults", d_query); assert(c.r[0] == VK_NOT_READY);
    float fl[3] = {1.5f, -2, 3}; memcpy(c.v, fl, sizeof fl); REGS(vk32_token(&devs[2]), 0, 0, 0); call("vkCmdSetDepthBias", d_bias);

    VkGraphicsPipelineCreateInfo_32 *gp = (void *)W(0x7000); *gp = (VkGraphicsPipelineCreateInfo_32){.sType = VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO, .stageCount = 1, .pStages = 0x7100, .pTessellationState = 0xfffffff0, .pViewportState = 0xfffffff0, .pRasterizationState = 0x7200, .basePipelineIndex = -1};
    *(VkPipelineShaderStageCreateInfo_32 *)W(0x7100) = (VkPipelineShaderStageCreateInfo_32){.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO, .stage = VK_SHADER_STAGE_VERTEX_BIT, .pName = 0x7300, .pSpecializationInfo = 0x7400}; strcpy((char *)W(0x7300), "main");
    *(VkSpecializationInfo_32 *)W(0x7400) = (VkSpecializationInfo_32){2, 0x7500, 8, 0x7600}; VkSpecializationMapEntry_32 *me = (void *)W(0x7500); me[1] = (VkSpecializationMapEntry_32){9, 4, 4};
    *(VkPipelineRasterizationStateCreateInfo_32 *)W(0x7200) = (VkPipelineRasterizationStateCreateInfo_32){.sType = VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO, .rasterizerDiscardEnable = 1, .lineWidth = 1};
    REGS(dev, 0xbad, 0, 0); stk[0] = 1; stk[1] = 0x7000; stk[2] = 0x1234; stk[3] = 0x7700; call("vkCreateGraphicsPipelines", d_gp); assert(*(uint64_t *)W(0x7700) == 0x1122334455ull);

    // mapped memory: inside the window, each object apart from the others, the same address again, a freed range used again
    uint64_t mem[3]; uint32_t at[3];
    for (int i = 0; i < 3; i++) {
        *(VkMemoryAllocateInfo_32 *)W(0x8000) = (VkMemoryAllocateInfo_32){VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, 0, 0x2000000, 0}; REGS(dev, 0x8000, 0, 0x8100); call("vkAllocateMemory", d_alloc); mem[i] = *(uint64_t *)W(0x8100);
        for (int k = 0; k < 2; k++) { REGS(dev, 0, (uint32_t)mem[i], (uint32_t)(mem[i] >> 32)); *(uint64_t *)stk = 0x100; *(uint64_t *)(stk + 2) = VK_WHOLE_SIZE; stk[4] = 0; stk[5] = 0x8200; call("vkMapMemory", NULL); assert(!c.r[0]); if (k) assert(at[i] == W(0x8200)[0]); at[i] = W(0x8200)[0]; }
        assert(at[i] - 0x100 >= WIN_START && at[i] + 0x2000000 <= WIN_END); for (int k = 0; k < i; k++) assert(at[i] >= at[k] + 0x2000000);
        call("vkUnmapMemory", NULL);
    }
    REGS(dev, 0, (uint32_t)mem[1], 0); stk[0] = 0; call("vkFreeMemory", d_free); assert(n_free == 1 && n_unmap == 1 && win_find(0x2010000) == at[1] - 0x100);

    strcpy((char *)W(0x8300), "vkCreateBuffer"); REGS(t1, 0x8300, 0, 0); call("vkGetInstanceProcAddr", d_gpa); assert(c.r[0] == 0x08000010 && !strcmp(reg_name, "vkCreateBuffer"));
    strcpy((char *)W(0x8300), "vkNothing"); REGS(t1, 0x8300, 0, 0); call("vkGetInstanceProcAddr", d_gpa); assert(!c.r[0]);
    assert(!dm_vk32_bridge("vkNothing") && dm_vk32_bridge("vkCreateViSurfaceNN") && dm_vk32_bridge("vkCreateSwapchainKHR"));
    puts("ok"); return 0;
}
'''


def struct_fields():
    """{structure: its member names} from the generated header"""
    out = {}
    for body, name in re.findall(r'^typedef struct \{ (.*) \} (\w+)_32;$', GEN.read_text(encoding='utf-8'), re.M):
        out[name] = [re.search(r'(\w+)(?:\[[^\]]*\])*$', f.strip()).group(1) for f in body.rstrip(';').split(';')]
    return out


def has_arm32_clang():
    if not shutil.which('clang'):
        return False
    r = subprocess.run(['clang', '-target', 'armv7-none-linux-gnueabihf', '-ffreestanding', '-fsyntax-only', '-x', 'c', '-'], input=b'#include <stdint.h>\n#include <stddef.h>\n_Static_assert(sizeof(void *) == 4, "");\n', capture_output=True)
    return r.returncode == 0


@unittest.skipUnless(host_cc.posix(), 'needs a POSIX C compiler')
class Vk32Test(unittest.TestCase):
    def run_c(self, d, code, *flags):
        (d / 't.c').write_text(code, encoding='utf-8')
        subprocess.run(['cc', '-std=gnu11', '-Wall', '-Werror', '-Wno-unused-function', *flags, f'-I{HEADERS}', str(d / 't.c'), '-o', str(d / 't'), '-lpthread'], check=True)
        return subprocess.run([str(d / 't')], check=True, capture_output=True, text=True).stdout

    def test_calls(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            for sub in ('android', 'host'):
                (d / sub).mkdir()
            for f in ('android/vk32_android.c', 'android/vk32_gen.h', 'host/arm32.h'):
                shutil.copy(DM / f, d / f)
            (d / 'host/hle.h').write_text(HLE_H, encoding='utf-8')
            self.assertIn('ok', self.run_c(d, CODE, f'-I{d}/android'))

    @unittest.skipUnless(has_arm32_clang(), 'needs clang with the ARM target')
    def test_layout_is_the_compilers(self):
        fields = struct_fields()
        self.assertGreater(len(fields), 200)
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            lines = [f'    printf("{s} %zu' + ' %zu' * len(m) + f'\\n", sizeof({s}_32)' + ''.join(f', offsetof({s}_32, {f})' for f in m) + ');' for s, m in fields.items()]
            out = self.run_c(d, '#include <stdio.h>\n#include <stddef.h>\n#include <vulkan/vulkan_core.h>\n#define VK32_STRUCTS_ONLY\n'
                             f'#include "{GEN}"\nint main(void) {{\n' + '\n'.join(lines) + '\nreturn 0; }\n')
            checks = ['#include <stddef.h>', '#include <vulkan/vulkan_core.h>']
            for line in out.splitlines():
                s, size, *offs = line.split()
                checks.append(f'_Static_assert(sizeof({s}) == {size}, "{s}");')
                checks += [f'_Static_assert(offsetof({s}, {f}) == {o}, "{s}.{f}");' for f, o in zip(fields[s], offs)]
            (d / 'a.c').write_text('\n'.join(checks) + '\n', encoding='utf-8')
            r = subprocess.run(['clang', '-target', 'armv7-none-linux-gnueabihf', '-ffreestanding', '-fsyntax-only', f'-I{HEADERS}', str(d / 'a.c')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[:3000])


if __name__ == '__main__':
    unittest.main()
