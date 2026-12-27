#!/usr/bin/env python3
# The performance overlay's letters (dm/android/hud_font.bin, read by dm/android/hud.h) from an outline font: printable ASCII and the degree sign as a signed distance field, so one
# atlas serves every size and the shader draws the outline from the same texels.
# Usage: make_hud_font.py font.otf out.bin   (needs Pillow; only to make the file again, porter and the build read the .bin)
# The file: "HUDF", u8 columns, rows, cell width, cell height, spread, line height, u16 advance in 1/256 texel, u32 0; then the atlas, a byte a texel: 128 is the letter's edge, 127 steps = spread texels
import math, struct, sys
from PIL import Image, ImageDraw, ImageFont

LINE, SPREAD, OVER, COLS = 40, 6, 8, 16   # texels from ascent to descent; the field's reach; the supersampling; cells a row
CHARS = [chr(c) for c in range(32, 127)] + ['\u00b0']
INF = 1e12

def edt(f):   # the squared distance transform of one line (Felzenszwalb and Huttenlocher)
    n = len(f); v = [0] * n; z = [0.0] * (n + 1); k = 0; z[0], z[1] = -INF, INF; d = [0.0] * n
    for q in range(1, n):
        while True:
            s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k])
            if s > z[k] or k == 0 and s == -INF: break
            k -= 1
            if k < 0: k = 0; s = -INF; break
        if s == -INF: v[0] = q; z[0], z[1] = -INF, INF; continue
        k += 1; v[k] = q; z[k] = s; z[k + 1] = INF
    k = 0
    for q in range(n):
        while z[k + 1] < q: k += 1
        d[q] = (q - v[k]) ** 2 + f[v[k]]
    return d

def distance(on, w, h):   # from each point to the nearest set one
    rows = [edt([0.0 if on[y * w + x] else 1e9 for x in range(w)]) for y in range(h)]
    cols = [edt([rows[y][x] for y in range(h)]) for x in range(w)]
    return cols

def main(font, out):
    probe = ImageFont.truetype(font, 1000); up, down = probe.getmetrics(); em = LINE / (up + down)   # a texel's share: ascent to descent is LINE texels, as Dear ImGui sizes a font
    f = ImageFont.truetype(font, em * 1000 * OVER); adv = probe.getlength('0') * em
    if any(abs(probe.getlength(c) * em - adv) > 0.01 for c in CHARS): sys.exit('the overlay needs a font whose letters are all as wide')
    cw, ch = math.ceil(adv) + 2 * SPREAD, LINE + 2 * SPREAD; rows = -(-len(CHARS) // COLS); W = COLS * cw; px = bytearray(W * ch * rows)
    for i, c in enumerate(CHARS):
        w, h = cw * OVER, ch * OVER; im = Image.new('L', (w, h)); ImageDraw.Draw(im).text((SPREAD * OVER, (SPREAD + up * em) * OVER), c, font=f, fill=255, anchor='ls')
        on = [p > 127 for p in im.tobytes()]
        if not any(on): continue   # the space
        outside, inside = distance(on, w, h), distance([not p for p in on], w, h); x0, y0 = i % COLS * cw, i // COLS * ch
        for y in range(ch):
            for x in range(cw):
                s = 0.0
                for a, b in ((-1, -1), (0, -1), (-1, 0), (0, 0)):   # the four samples round the texel's middle
                    X, Y = x * OVER + OVER // 2 + a, y * OVER + OVER // 2 + b; s += math.sqrt(inside[X][Y]) - math.sqrt(outside[X][Y])
                px[(y0 + y) * W + x0 + x] = max(0, min(255, round(128 + s / 4 / OVER / SPREAD * 127)))
    open(out, 'wb').write(b'HUDF' + struct.pack('<6BHI', COLS, rows, cw, ch, SPREAD, LINE, round(adv * 256), 0) + px)
    print(f'{out}: {COLS} x {rows} cells of {cw} x {ch}, advance {adv:.3f}')

if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit('usage: make_hud_font.py font.otf out.bin')
    main(*sys.argv[1:])
