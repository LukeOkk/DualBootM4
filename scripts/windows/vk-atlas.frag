#version 450
layout(push_constant) uniform P { vec4 color; int mode; float size; } pc;
layout(binding = 0) uniform sampler2D t;
layout(location = 0) out vec4 o;
void main() {
   if (pc.mode == 1)
      o = vec4(pc.color.rgb, pc.color.a * texture(t, gl_FragCoord.xy / pc.size).a);
   else
      o = pc.color;
}
