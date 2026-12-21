import sys
src, dst = sys.argv[1], sys.argv[2]
s = open(src, newline='').read(); nl = '\r\n' if '\r\n' in s else '\n'
anchor = '   vk_image_view_init(&dev->vk, &view->vk, pCreateInfo);'
assert s.count(anchor) == 1
log = '''
#ifdef _WIN32
   { /* DBM diag: unique (format, swizzle, type, usage) image views */
      static uint64_t seen[512]; static unsigned nseen; static volatile long lk;
      uint64_t key = (uint64_t)view->vk.format |
         ((uint64_t)(view->vk.swizzle.r & 7) << 32) | ((uint64_t)(view->vk.swizzle.g & 7) << 35) |
         ((uint64_t)(view->vk.swizzle.b & 7) << 38) | ((uint64_t)(view->vk.swizzle.a & 7) << 41) |
         ((uint64_t)(view->vk.view_type & 7) << 44) | ((uint64_t)(view->vk.usage & 0xffff) << 47);
      while (_InterlockedCompareExchange(&lk, 1, 0)) {}
      bool fresh = true;
      for (unsigned i = 0; i < nseen; i++) if (seen[i] == key) { fresh = false; break; }
      if (fresh && nseen < 512) seen[nseen++] = key;
      _InterlockedExchange(&lk, 0);
      if (fresh) {
         FILE *f = fopen("C:\\\\Users\\\\<usuario>\\\\dbm\\\\views.txt", "a");
         if (f) {
            fprintf(f, "fmt=%d sw=%d%d%d%d type=%d usage=0x%x imgfmt=%d aspect=0x%x %ux%u\\n",
                    view->vk.format, view->vk.swizzle.r, view->vk.swizzle.g,
                    view->vk.swizzle.b, view->vk.swizzle.a, view->vk.view_type,
                    view->vk.usage, image->vk.format, view->vk.aspects,
                    image->vk.extent.width, image->vk.extent.height);
            fclose(f);
         }
      }
   }
#endif'''
s = s.replace(anchor, anchor + log.replace('\n', nl))
if '#include <stdio.h>' not in s:
    s = s.replace('#include <math.h>', '#include <math.h>' + nl + '#include <stdio.h>' + nl + '#ifdef _WIN32' + nl + '#include <intrin.h>' + nl + '#endif', 1)
open(dst, 'w', newline='').write(s)
