#version 450
layout(push_constant) uniform P { vec4 color; int mode; } pc;
layout(binding = 0) uniform sampler2D t;
layout(location = 0) out vec4 o;
void main() {
   if (pc.mode == 1) {
      vec2 uv = gl_FragCoord.xy / 64.0;
      o = vec4(pc.color.rgb, pc.color.a * texture(t, uv).a);
   } else {
      o = pc.color;
   }
}
