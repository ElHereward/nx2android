"""DM_VK_PRESENT_DRAW: a pre-rotated image drawn into directly holds the same picture as the turned copy it replaces."""
from pathlib import Path
import re
import unittest

ANDROID = Path(__file__).resolve().parents[1] / 'nxnative/dm/android'


class PresentTurn(unittest.TestCase):
    def test_the_vertex_turn_is_the_copys(self):
        source = (ANDROID / 'gfx_vk_present.c').read_text(encoding='utf-8')
        m = re.search(r'cw\[6\] = \{([^}]*)\}, ccw\[6\] = \{([^}]*)\}', source)
        copy = {1: [float(v) for v in m[1].split(',')], -1: [float(v) for v in m[2].split(',')]}   # ROTATE_90, ROTATE_270
        self.assertIn('g_pre == VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR ? 1.0f : -1.0f', source)
        self.assertIn('g_pre == VK_SURFACE_TRANSFORM_ROTATE_90_BIT_KHR ? cw : ccw', source)
        for turn, (a, b, c, d, tx, ty) in copy.items():
            for x, y in ((0, 0), (1, 0), (0, 1), (0.25, 0.75)):   # a point of the window (0..1)
                px, py = x * 2 - 1, y * 2 - 1
                u, v = (-turn * py + 1) / 2, (turn * px + 1) / 2   # where the vertex shaders put it in the panel's image
                self.assertEqual((a * u + b * v + tx, c * u + d * v + ty), (x, y))   # what the copy reads there

    def test_every_vertex_shader_of_the_scope_turns(self):
        for name in ('sr', 'hud', 'overlay'):
            text = (ANDROID / f'shaders/{name}.vert').read_text(encoding='utf-8')
            self.assertIn('t == 0.0 ? p : vec2(-t * p.y, t * p.x)', text, name)
            self.assertRegex(text, r'gl_Position = turned\(', name)


if __name__ == '__main__':
    unittest.main()
