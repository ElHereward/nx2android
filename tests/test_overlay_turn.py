"""Direct output (DM_VK_PRESENT_DRAW) draws into a pre-rotated swapchain image, so every vertex shader of the overlay turns its corners itself, in both engines.
The Switch 2 engine's overlay.vert once did not: the pause menu stood on its side, squeezed, as soon as the Power tab's direct output was on."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINES = ('nxnative/dm/android', 'switch2/nxnative/dm/android')


class OverlayTurn(unittest.TestCase):
    def test_the_overlays_vertex_shaders_turn(self):
        for e in ENGINES:
            for name in ('overlay.vert', 'hud.vert'):
                with self.subTest(engine=e, shader=name):
                    s = re.sub(r'//.*', '', (ROOT / e / 'shaders' / name).read_text(encoding='utf-8'))
                    self.assertRegex(s, r'float\s+[^;]*\bturn\b')
                    self.assertRegex(s, r'gl_Position\s*=\s*turned\(')

    def test_the_overlay_block_is_the_hosts(self):
        """The push constants the host sends (ov_quad) are the shader's block, member by member."""
        for e in ENGINES:
            with self.subTest(engine=e):
                self.assertIn('typedef struct { float pos[4], uv[4], alpha, turn; } ov_quad;', (ROOT / e / 'gfx_vk_present.c').read_text(encoding='utf-8'))
                self.assertIn('uniform Q { vec4 pos; vec4 uv; float alpha; float turn; } q;', (ROOT / e / 'shaders/overlay.vert').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
