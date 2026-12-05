#version 300 es
// VesperOS night light: ~4000K warm tint, keeps blacks black.
precision highp float;
in vec2 v_texcoord;
uniform sampler2D tex;
out vec4 fragColor;
void main() {
    vec4 c = texture(tex, v_texcoord);
    fragColor = vec4(c.r, c.g * 0.86, c.b * 0.68, c.a);
}
