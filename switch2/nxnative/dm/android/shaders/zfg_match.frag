#version 450
// Android port: Zero FG (gfx_vk_zfg.inc), step 2: how far each part of the picture moved since the frame before, in pixels: new(x) = old(x - motion). From the coarsest
// level of the brightness to the finest: mode 0 searches 3 texels around, 1 takes the best of the coarser level's vectors nearby (and standing still) and tries the
// eight places around it, 2 does so at the finest level and then finds the place between texels
layout(set = 0, binding = 0) uniform sampler2D cur;
layout(set = 0, binding = 1) uniform sampler2D old;
layout(set = 0, binding = 2) uniform sampler2D coarse;
layout(push_constant) uniform P { vec2 px; float texel, lvl, mode, t, lin, pad; } p;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec2 o;
mediump float a[16];
float differs(vec2 mv) {   // the mean difference over 4x4 texels
    mediump float s = 0.0; vec2 at = uv - mv * p.px;
    for (int i = 0; i < 16; i++) s += abs(a[i] - textureLod(old, at + (vec2(i & 3, i >> 2) - 1.5) * p.texel * p.px, p.lvl).r);
    return s / 16.0;
}
void main() {
    for (int i = 0; i < 16; i++) a[i] = textureLod(cur, uv + (vec2(i & 3, i >> 2) - 1.5) * p.texel * p.px, p.lvl).r;
    vec2 best = vec2(0.0); float d = differs(best) - 0.002;   // (a flat area stands still)
    if (p.mode < 0.5) {
        for (int y = -3; y <= 3; y++) for (int x = -3; x <= 3; x++) if (x != 0 || y != 0) {
            vec2 mv = vec2(x, y) * p.texel; float e = differs(mv) + 0.0004 * length(vec2(x, y)); if (e < d) { d = e; best = mv; } }
        o = best; return;
    }
    vec2 step = 1.0 / vec2(textureSize(coarse, 0)), from = vec2(0.0); const vec2 n[5] = vec2[5](vec2(0, 0), vec2(-1, 0), vec2(1, 0), vec2(0, -1), vec2(0, 1));
    for (int i = 0; i < 5; i++) { vec2 mv = textureLod(coarse, uv + n[i] * step, 0.0).xy; float e = differs(mv) + (i > 0 ? 0.0008 : 0.0); if (e < d) { d = e; best = mv; } }
    from = best;
    for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) if (x != 0 || y != 0) {
        vec2 mv = from + vec2(x, y) * p.texel; float e = differs(mv) + 0.0004; if (e < d) { d = e; best = mv; } }
    if (p.mode > 1.5) {
        if (d > 0.10) best = vec2(0.0);   // nothing like it in the old frame (a cut, an effect): it stays where it is
        else if (dot(best, best) > 0.0) {
            float h = p.texel * 0.5, m = differs(best), l = differs(best - vec2(h, 0)), r = differs(best + vec2(h, 0)), u = differs(best - vec2(0, h)), w = differs(best + vec2(0, h));
            float cx = l + r - 2.0 * m, cy = u + w - 2.0 * m;
            if (cx > 1.0e-4) best.x += clamp(0.5 * (l - r) / cx, -1.0, 1.0) * h;
            if (cy > 1.0e-4) best.y += clamp(0.5 * (u - w) / cy, -1.0, 1.0) * h;
        }
    }
    o = best;
}
