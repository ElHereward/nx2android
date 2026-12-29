#version 450
// Android port: the small picture of the 3D resolution (gfx_vk_exec_res_scale.inc) enlarged with the pause menu's Super resolution. Not a pass of its own: spv_upscale
// (gfx_vk_res_scale.c) takes the function rs_up out of this module and puts a call of it in the place of the one read with which the game's own shader draws the scene into
// its window, so nothing is written to memory in between and the game's text and menus, drawn later, stay as they are.
// AMD FidelityFX Super Resolution 1: the enlargement along edges (EASU: twelve texels, a Lanczos-like filter turned and stretched along the edge under the pixel, held inside the
// four nearest texels) and the sharpening (RCAS: against the four neighbours, only as far as no channel leaves their range). RCAS is a second pass over the enlarged picture; here
// its neighbours, one pixel of the target away, are read from the small one, which gives the same picture (32.76 against 32.75 dB on a scene of Pokemon Pokopia at 45 %, the filter
// before this one, SGSR 1.0 on a smoothed base, 31.73) and needs no picture in between. A smooth area ends after one read and five gathers.
// lin 1: the texture holds linear light (a float format, or sRGB, which the sampler decodes): the filter works on its square root, near what the eye sees.
// mediump: 16-bit arithmetic for colours and weights, which Adreno does two at a time; places in the picture stay 32-bit.
// Built without -O (build.py): the function has to stay one.
//
// FSR 1: Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved. SPDX-License-Identifier: MIT (fsr1.LICENSE)
layout(set = 0, binding = 0) uniform sampler2D t0;
layout(location = 0) in vec2 uv0;
layout(location = 0) out vec4 o0;

vec4 rs_up(sampler2D t, const vec2 uv, const float sharp, const float lin) {
    vec2 ox = dFdx(uv), oy = dFdy(uv);   // a pixel of the target
    mediump vec4 c = textureLod(t, uv, 0.0);
    vec2 size = vec2(textureSize(t, 0)), px = 1.0 / size;
    vec2 at = uv * size - 0.5, cell = floor(at), p = (cell + 1.0) * px; mediump vec2 pp = at - cell;
    //   b c        the twelve texels, the pixel between f, g, j and k; a gather gives the lower left, lower right, upper right and upper left one
    // e f g h
    // i j k l
    //   n o
    vec2 p0 = p - vec2(0.0, px.y), p1 = p - vec2(px.x, 0.0), p2 = p + vec2(px.x, 0.0), p3 = p + vec2(0.0, px.y);
    mediump vec4 g0 = textureGather(t, p0, 1), g1 = textureGather(t, p1, 1), g2 = textureGather(t, p2, 1), g3 = textureGather(t, p3, 1);   // fgcb ijfe klhg nokj
    mediump vec4 rm = textureGather(t, p, 0);   // red of the four around the pixel: a pink hill and a light blue sky are the same green
    if (lin > 0.5) { c.rgb = sqrt(max(c.rgb, vec3(0.0))); g0 = sqrt(max(g0, vec4(0.0))); g1 = sqrt(max(g1, vec4(0.0))); g2 = sqrt(max(g2, vec4(0.0))); g3 = sqrt(max(g3, vec4(0.0))); rm = sqrt(max(rm, vec4(0.0))); }
    mediump vec3 col = c.rgb;
    mediump vec4 mx = max(max(g0, g1), max(g2, g3)), mn = min(min(g0, g1), min(g2, g3));
    mediump float span = max(max(max(mx.x, mx.y), max(mx.z, mx.w)) - min(min(mn.x, mn.y), min(mn.z, mn.w)), max(max(rm.x, rm.y), max(rm.z, rm.w)) - min(min(rm.x, rm.y), min(rm.z, rm.w)));
    if (span > 0.04) {
        mediump vec4 r0 = textureGather(t, p0, 0), r1 = textureGather(t, p1, 0), r2 = textureGather(t, p2, 0), r3 = textureGather(t, p3, 0);
        mediump vec4 b0 = textureGather(t, p0, 2), b1 = textureGather(t, p1, 2), b2 = textureGather(t, p2, 2), b3 = textureGather(t, p3, 2);
        mediump vec3 nu = textureLod(t, uv - oy, 0.0).rgb, nl = textureLod(t, uv - ox, 0.0).rgb, nr = textureLod(t, uv + ox, 0.0).rgb, nd = textureLod(t, uv + oy, 0.0).rgb;
        if (lin > 0.5) {
            r0 = sqrt(max(r0, vec4(0.0))); r1 = sqrt(max(r1, vec4(0.0))); r2 = sqrt(max(r2, vec4(0.0))); r3 = sqrt(max(r3, vec4(0.0)));
            b0 = sqrt(max(b0, vec4(0.0))); b1 = sqrt(max(b1, vec4(0.0))); b2 = sqrt(max(b2, vec4(0.0))); b3 = sqrt(max(b3, vec4(0.0)));
            nu = sqrt(max(nu, vec3(0.0))); nl = sqrt(max(nl, vec3(0.0))); nr = sqrt(max(nr, vec3(0.0))); nd = sqrt(max(nd, vec3(0.0)));
        }
        // the edge: direction and length from the luma differences around f, g, j and k, each counting by how near it is
        mediump vec4 l0 = 0.5 * (r0 + b0) + g0, l1 = 0.5 * (r1 + b1) + g1, l2 = 0.5 * (r2 + b2) + g2, l3 = 0.5 * (r3 + b3) + g3;
        mediump vec4 w = vec4((1.0 - pp.x) * (1.0 - pp.y), pp.x * (1.0 - pp.y), (1.0 - pp.x) * pp.y, pp.x * pp.y);
        mediump vec4 mid = vec4(l1.z, l2.w, l1.y, l2.x);                      // f g j k
        mediump vec4 lf = vec4(l1.w, l1.z, l1.x, l1.y), rt = vec4(l2.w, l2.z, l2.x, l2.y);   // to their left e f i j, right g h k l
        mediump vec4 up = vec4(l0.w, l0.z, l1.z, l2.w), dn = vec4(l1.y, l2.x, l3.x, l3.y);   // above b c f g, below j k n o
        mediump vec4 dx = rt - lf, dy = dn - up;
        mediump vec4 lx = clamp(abs(dx) / max(max(abs(rt - mid), abs(mid - lf)), vec4(1e-3)), 0.0, 1.0), ly = clamp(abs(dy) / max(max(abs(dn - mid), abs(mid - up)), vec4(1e-3)), 0.0, 1.0);
        mediump float len = 0.5 * dot(lx * lx + ly * ly, w); len *= len;
        vec2 dir = vec2(dot(dx, w), dot(dy, w)); float d2 = dot(dir, dir);
        dir = d2 < 3.0517578e-05 ? vec2(1.0, 0.0) : dir * inversesqrt(d2);
        mediump float stretch = 1.0 / max(abs(dir.x), abs(dir.y));
        mediump vec2 k = vec2(1.0 + (stretch - 1.0) * len, 1.0 - 0.5 * len);
        mediump float lob = 0.5 - 0.29 * len, clp = 1.0 / lob;
        // the filter
        mediump vec4 vx[3], vy[3], cr[3], cg[3], cb[3];
        vx[0] = vec4(0.0, 1.0, 0.0, 1.0) - pp.x;   vy[0] = vec4(-1.0, -1.0, 2.0, 2.0) - pp.y; cr[0] = vec4(r0.wz, r3.xy); cg[0] = vec4(g0.wz, g3.xy); cb[0] = vec4(b0.wz, b3.xy);   // b c n o
        vx[1] = vec4(-1.0, 0.0, 0.0, -1.0) - pp.x; vy[1] = vec4(1.0, 1.0, 0.0, 0.0) - pp.y;   cr[1] = r1; cg[1] = g1; cb[1] = b1;                                                          // i j f e
        vx[2] = vec4(1.0, 2.0, 2.0, 1.0) - pp.x;   vy[2] = vy[1];                             cr[2] = r2; cg[2] = g2; cb[2] = b2;                                                          // k l h g
        mediump vec4 sum = vec4(0.0);
        for (int i = 0; i < 3; i++) {
            mediump vec4 a = (vx[i] * dir.x + vy[i] * dir.y) * k.x, b = (vy[i] * dir.x - vx[i] * dir.y) * k.y, q = min(a * a + b * b, vec4(clp));
            mediump vec4 wb = 0.4 * q - 1.0, wa = lob * q - 1.0; wb = 1.5625 * wb * wb - 0.5625; wb *= wa * wa;
            sum += vec4(dot(wb, cr[i]), dot(wb, cg[i]), dot(wb, cb[i]), dot(wb, vec4(1.0)));
        }
        mediump vec3 f = vec3(r1.z, g1.z, b1.z), g = vec3(r2.w, g2.w, b2.w), j = vec3(r1.y, g1.y, b1.y), n = vec3(r2.x, g2.x, b2.x);
        mediump vec3 lo = min(min(f, g), min(j, n)), hi = max(max(f, g), max(j, n));
        col = clamp(sum.rgb / sum.w, lo, hi);
        // the sharpening
        mediump vec3 l4 = min(min(nu, nl), min(nr, nd)), h4 = max(max(nu, nl), max(nr, nd));
        mediump vec3 a = max(-l4 / (4.0 * max(h4, vec3(0.004))), (1.0 - h4) / min(4.0 * l4 - 4.0, vec3(-0.004)));
        mediump float lobe = max(-0.1875, min(max(a.r, max(a.g, a.b)), 0.0)) * sharp;
        col = clamp((lobe * (nu + nl + nr + nd) + col) / (4.0 * lobe + 1.0), lo, hi);
    }
    if (lin > 0.5) col *= col;
    return vec4(col, c.a);
}
void main() { o0 = rs_up(t0, uv0, 0.5, 1.0); }
