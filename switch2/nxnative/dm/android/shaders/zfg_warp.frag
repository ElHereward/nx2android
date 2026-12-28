#version 450
// Android port: Zero FG (gfx_vk_zfg.inc), step 4: the newest frame moved on by t of a frame's time, along the motion that brought it here. Nothing waits for the next frame, so
// nothing is shown later than without it; what comes into view behind a moving edge is not known yet and is filled from the newest frame.
// Text and menus stand still over a moving scene: what is the same in both frames, and has an edge, keeps its place
layout(set = 0, binding = 0) uniform sampler2D now;
layout(set = 0, binding = 1) uniform sampler2D before;
layout(set = 0, binding = 2) uniform sampler2D motion;
layout(push_constant) uniform P { vec2 px; float texel, lvl, mode, t, lin, pad; } p;
layout(location = 0) in vec2 uv;
layout(location = 0) out vec4 o;
vec3 eye(vec3 c) { return p.lin > 0.5 ? sqrt(max(c, vec3(0.0))) : c; }
bool still(vec2 at) {   // the same as before, with an edge within 4 pixels
    vec3 lo = vec3(1.0e3), hi = vec3(0.0); float d = 0.0; const vec2 n[5] = vec2[5](vec2(0, 0), vec2(-3, -2), vec2(2, -3), vec2(3, 2), vec2(-2, 3));
    for (int i = 0; i < 5; i++) {
        vec3 a = eye(textureLod(now, at + n[i] * p.px, 0.0).rgb), b = eye(textureLod(before, at + n[i] * p.px, 0.0).rgb); vec3 e = abs(a - b);
        if (i == 0 && max(e.r, max(e.g, e.b)) > 0.02) return false;
        d += step(0.03, max(e.r, max(e.g, e.b))); lo = min(lo, a); hi = max(hi, a); }
    vec3 c = hi - lo;
    return d < 1.5 && max(c.r, max(c.g, c.b)) > 0.15;
}
void main() {
    // the motion of what will be here: a vector whose own source moves the same way. What is here now comes first (a character in front of a moving scene keeps its outline)
    const vec2 n[5] = vec2[5](vec2(0, 0), vec2(-12, 0), vec2(12, 0), vec2(0, -12), vec2(0, 12)); vec2 v = vec2(0.0); float least = 1.0e9;
    for (int i = 0; i < 5; i++) {
        vec2 c = textureLod(motion, uv + n[i] * p.px, 0.0).xy, s = textureLod(motion, uv - p.t * c * p.px, 0.0).xy; float e = distance(c, s);
        if (e < least - 0.5) { least = e; v = c; }
        if (least < 1.0 + 0.08 * length(v)) break; }
    vec2 from = uv - p.t * v * p.px;
    if (dot(v, v) > 0.04 && (still(uv) || still(from))) from = uv;
    o = vec4(textureLod(now, from, 0.0).rgb, 1.0);
}
