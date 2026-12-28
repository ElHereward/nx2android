#version 450
// Android port: Zero FG (gfx_vk_zfg.inc). One triangle over the target; uv goes from 0 to 1 over it
layout(location = 0) out vec2 uv;
void main() {
    vec2 p = vec2((gl_VertexIndex << 1) & 2, gl_VertexIndex & 2);
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
    uv = p;
}
