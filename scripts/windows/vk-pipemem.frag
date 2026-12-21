#version 450
layout(constant_id = 0) const int K = 0;
layout(push_constant) uniform P { vec4 color; int mode; } pc;
layout(binding = 0) uniform sampler2D t;
layout(location = 0) out vec4 o;
void main() {
   vec2 uv = gl_FragCoord.xy / 64.0;
   vec4 acc = vec4(0.0);
   for (int i = 0; i < 4; i++)
      acc += texture(t, uv + float(i * (K + 1)) / 997.0);
   o = pc.color * acc * float(K + 3) / 1000.0;
}
