#version 450
// Android port: the small picture of the 3D resolution (gfx_vk_exec_res_scale.inc) enlarged with the pause menu's Super resolution. Not a pass of its own: spv_upscale
// (gfx_vk_res_scale.c) takes the function rs_up out of this module and puts a call of it in the place of the one read with which the game's own shader draws the scene into
// its window, so nothing is written to memory in between and the game's text and menus, drawn later, stay as they are.
// Two steps in one: the base colour is read along the edge under the pixel (FXAA's console variant: two taps near, two far, the far ones only while they stay inside the
// neighbours' range), which smooths the stairs of a scene drawn without antialiasing, and the 12-tap edge-direction filter of Snapdragon Game Super Resolution 1.0 (sr.frag,
// the same arithmetic) then sharpens it. A smooth area ends after one read and two gathers.
// lin 1: the texture holds linear light (a float format, or sRGB, which the sampler decodes): the filter works on its square root, near what the eye sees.
// mediump: 16-bit arithmetic for colours and weights, which Adreno does two at a time; places in the picture stay 32-bit.
// Built without -O (build.py): the function has to stay one.
//
// SGSR: Copyright (c) 2025, Qualcomm Innovation Center, Inc. All rights reserved. SPDX-License-Identifier: BSD-3-Clause (sgsr1.LICENSE)
layout(set = 0, binding = 0) uniform sampler2D t0;
layout(location = 0) in vec2 uv0;
layout(location = 0) out vec4 o0;

vec4 rs_up(sampler2D t, const vec2 uv, const float sharp, const float lin) {
    mediump vec4 c = textureLod(t, uv, 0.0);
    vec2 size = vec2(textureSize(t, 0)), px = 1.0 / size;
    vec2 at = uv * size + vec2(-0.5, 0.5), cell = floor(at), coord = cell * px, pl = at - cell;
    mediump vec4 left = textureGather(t, coord, 1);
    mediump vec4 r4 = textureGather(t, coord + vec2(px.x, 0.0), 0);   // red of the four texels around the pixel: a pink hill and a light blue sky are the same green
    mediump vec3 col = c.rgb;
    if (lin > 0.5) { col = sqrt(max(col, vec3(0.0))); left = sqrt(max(left, vec4(0.0))); r4 = sqrt(max(r4, vec4(0.0))); }
    mediump float hr = max(max(r4.x, r4.y), max(r4.z, r4.w)), lr = min(min(r4.x, r4.y), min(r4.z, r4.w));
    mediump float vote = abs(left.z - left.y) + abs(col.g - left.y) + abs(col.g - left.z) + (hr - lr);
    if (vote > mix(4.0, 3.0, sharp) / 255.0) {
        mediump vec4 right = textureGather(t, coord + vec2(2.0 * px.x, 0.0), 1);
        mediump vec4 ud = vec4(textureGather(t, coord + vec2(px.x, -px.y), 1).wz, textureGather(t, coord + vec2(px.x, px.y), 1).yx);
        if (lin > 0.5) { right = sqrt(max(right, vec4(0.0))); ud = sqrt(max(ud, vec4(0.0))); }
        mediump float hi = max(max(left.y, left.z), max(right.x, right.w)), lo = min(min(left.y, left.z), min(right.x, right.w));
        // the base along the edge: only where the four texels around it differ clearly
        mediump float edge = smoothstep(0.012, 0.035, max(hi - lo, hr - lr));
        bool red = hr - lr > hi - lo;   // the channel that shows the edge better gives its direction
        if (edge > 0.0) {
            mediump vec4 q = red ? r4 : vec4(left.y, right.x, right.w, left.z);
            mediump float hq = red ? hr : hi, lq = red ? lr : lo;
            vec2 g = vec2((q.y + q.z) - (q.x + q.w), (q.x + q.y) - (q.w + q.z));
            vec2 d = vec2(-g.y, g.x);
            d *= 1.0 / (min(abs(d.x), abs(d.y)) + (hq + lq) * 0.0078125 + 0.002);
            d = clamp(d, vec2(-6.0), vec2(6.0)) * px;
            mediump vec3 a = textureLod(t, uv - d * 0.166667, 0.0).rgb, b = textureLod(t, uv + d * 0.166667, 0.0).rgb;
            mediump vec3 e = textureLod(t, uv - d * 0.5, 0.0).rgb, f = textureLod(t, uv + d * 0.5, 0.0).rgb;
            if (lin > 0.5) { a = sqrt(max(a, vec3(0.0))); b = sqrt(max(b, vec3(0.0))); e = sqrt(max(e, vec3(0.0))); f = sqrt(max(f, vec3(0.0))); }
            mediump vec3 near = 0.5 * (a + b), far = 0.5 * near + 0.25 * (e + f);
            mediump float lo2 = min(lo, min(min(left.x, left.w), min(right.y, right.z))), hi2 = max(hi, max(max(left.x, left.w), max(right.y, right.z)));
            mediump float fq = red ? far.r : far.g;
            col = mix(col, fq < (red ? lr : lo2) || fq > (red ? hr : hi2) ? near : far, edge);
        }
        // SGSR 1.0 (sr.frag)
        mediump float mean = (left.y + left.z + right.x + right.w) * 0.25;
        left -= mean; right -= mean; ud -= mean;
        mediump float w0 = col.g - mean;
        mediump float sum = dot(abs(left), vec4(1.0)) + dot(abs(right), vec4(1.0)) + dot(abs(ud), vec4(1.0));
        mediump float sm = 10.14185 / max(sum, 0.01);
        float rl = right.x - left.z, rw = right.w - left.y;
        vec2 dir = vec2(rl + rw, rl - rw); dir *= inversesqrt(dot(dir, dir) + 3.075740e-05);
        mediump vec4 vx[3], vy[3], vc[3];
        vx[0] = vec4(pl.x, pl.x - 1.0, pl.x - 1.0, pl.x);             vy[0] = vec4(pl.y + 1.0, pl.y + 1.0, pl.y - 2.0, pl.y - 2.0); vc[0] = ud;
        vx[1] = vec4(pl.x + 1.0, pl.x, pl.x, pl.x + 1.0);             vy[1] = vec4(pl.y - 1.0, pl.y - 1.0, pl.y, pl.y);             vc[1] = left;
        vx[2] = vec4(pl.x - 1.0, pl.x - 2.0, pl.x - 2.0, pl.x - 1.0); vy[2] = vec4(pl.y - 1.0, pl.y - 1.0, pl.y, pl.y);             vc[2] = right;
        mediump float ws = 0.0, wc = 0.0;
        for (int i = 0; i < 3; i++) {
            mediump vec4 ed = vx[i] * dir.y + vy[i] * dir.x;
            mediump vec4 x = vx[i] * vx[i] + vy[i] * vy[i] + ed * ed * (clamp((vc[i] * sm) * (vc[i] * sm), 0.0, 1.0) * 0.7 - 1.0);
            mediump vec4 wa = x - 4.0, wb = x * wa - wa, w = wb * wa * wa;
            ws += dot(w, vec4(1.0)); wc += dot(w, vc[i]);
        }
        mediump float y = wc / (abs(ws) < 0.01 ? 0.01 : ws), es = mix(2.0, 8.0, sharp);
        mediump float s = mix(clamp(es * y, lo - mean, hi - mean), es * y, sharp * 0.35), lim = mix(23.0, 70.0, sharp) / 255.0;
        // on a clear edge the smoothed base counts more than the filter's step, which knows the stairs
        col = max(col + clamp(s - w0, -lim, lim) * (1.0 - 0.8 * edge), vec3(0.0));
    }
    if (lin > 0.5) col *= col;
    return vec4(col, c.a);
}
void main() { o0 = rs_up(t0, uv0, 0.5, 1.0); }
