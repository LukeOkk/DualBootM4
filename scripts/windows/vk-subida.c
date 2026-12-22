// vk-subida: subida de texturas como la hace un motor (búfer intermedio mapeado de forma persistente, sin flush ni unmap)
// y verificación por lectura. Uso: vk-subida [lastreMB] [imgtipo local|host] [ruido] [formato rgba|bc1|bc3|bc7] [tex]
//   lastreMB: memoria extra mapeada (para superar el tope de 256 MiB de rangos por envío)
//   ruido: envíos sin relación entre la subida y la lectura
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CK(x) do { VkResult _r = (x); if (_r != VK_SUCCESS) { printf("FALLO %s r=%d\n", #x, _r); fflush(stdout); return 2; } } while (0)
static uint32_t hsh(uint32_t a) { a ^= a >> 16; a *= 0x7feb352dU; a ^= a >> 15; a *= 0x846ca68bU; a ^= a >> 16; return a; }
int main(int argc, char **argv) {
    unsigned lastre = argc > 1 ? atoi(argv[1]) : 0; int host = argc > 2 && !strncmp(argv[2], "host", 4);
    /* host1m/host2m: tipo de memoria 1 o 2 y además mapeada de forma persistente (como hacen los asignadores por bloques) */
    int htipo = (argc > 2 && strlen(argv[2]) > 4) ? argv[2][4] - '0' : -1; int hmap = argc > 2 && strlen(argv[2]) > 5 && argv[2][5] == 'm';
    int ruido = argc > 3 ? atoi(argv[3]) : 8; const char *fn = argc > 4 ? argv[4] : "rgba"; int NT = argc > 5 ? atoi(argv[5]) : 6; int rondas = argc > 6 ? atoi(argv[6]) : 1;
    VkFormat fmt = VK_FORMAT_R8G8B8A8_UNORM; unsigned bw = 1, bs = 4;
    if (!strcmp(fn, "bc1")) { fmt = VK_FORMAT_BC1_RGBA_UNORM_BLOCK; bw = 4; bs = 8; }
    if (!strcmp(fn, "bc3")) { fmt = VK_FORMAT_BC3_UNORM_BLOCK; bw = 4; bs = 16; }
    if (!strcmp(fn, "bc7")) { fmt = VK_FORMAT_BC7_UNORM_BLOCK; bw = 4; bs = 16; }
    setvbuf(stdout, NULL, _IONBF, 0);
    HMODULE m = LoadLibraryA("vulkan-1.dll"); if (!m) { puts("FALLO sin vulkan-1.dll"); return 2; }
    PFN_vkGetInstanceProcAddr gi = (PFN_vkGetInstanceProcAddr)GetProcAddress(m, "vkGetInstanceProcAddr");
    #define L(n) PFN_##n n = (PFN_##n)gi(inst, #n)
    VkInstance inst = VK_NULL_HANDLE; PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gi(NULL, "vkCreateInstance");
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion = VK_API_VERSION_1_2;
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo = &ai; CK(ci(&ici, NULL, &inst));
    L(vkEnumeratePhysicalDevices); L(vkGetPhysicalDeviceProperties); L(vkGetPhysicalDeviceQueueFamilyProperties);
    L(vkGetPhysicalDeviceMemoryProperties); L(vkCreateDevice); L(vkGetDeviceProcAddr);
    uint32_t n = 8; VkPhysicalDevice pds[8]; CK(vkEnumeratePhysicalDevices(inst, &n, pds)); VkPhysicalDevice pd = VK_NULL_HANDLE;
    for (uint32_t i = 0; i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pds[i], &p); if (!pd && strstr(p.deviceName, "Apple")) pd = pds[i]; }
    if (!pd) { puts("FALLO sin dispositivo Apple"); return 2; }
    uint32_t qn = 8; VkQueueFamilyProperties qf[8]; vkGetPhysicalDeviceQueueFamilyProperties(pd, &qn, qf);
    uint32_t fam = 0; for (uint32_t i = 0; i < qn; i++) if (qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { fam = i; break; }
    float pr = 1.0f; VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex = fam; qci.queueCount = 1; qci.pQueuePriorities = &pr;
    VkPhysicalDeviceFeatures pf = {0}; pf.textureCompressionBC = bw == 4;
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.queueCreateInfoCount = 1; dci.pQueueCreateInfos = &qci; dci.pEnabledFeatures = &pf;
    VkDevice dev; CK(vkCreateDevice(pd, &dci, NULL, &dev));
    #define D(nm) PFN_##nm nm = (PFN_##nm)vkGetDeviceProcAddr(dev, #nm)
    D(vkGetDeviceQueue); D(vkCreateBuffer); D(vkGetBufferMemoryRequirements); D(vkAllocateMemory); D(vkBindBufferMemory);
    D(vkMapMemory); D(vkCreateCommandPool); D(vkAllocateCommandBuffers); D(vkBeginCommandBuffer); D(vkEndCommandBuffer);
    D(vkCreateFence); D(vkResetFences); D(vkQueueSubmit); D(vkWaitForFences); D(vkCreateImage); D(vkGetImageMemoryRequirements);
    D(vkBindImageMemory); D(vkCmdPipelineBarrier); D(vkCmdCopyBufferToImage); D(vkCmdCopyImageToBuffer); D(vkResetCommandBuffer); D(vkCmdFillBuffer); D(vkUnmapMemory); D(vkFreeMemory); D(vkDestroyBuffer); D(vkDestroyImage);
    VkQueue q; vkGetDeviceQueue(dev, fam, 0, &q);
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++) printf("tipo %u: flags=0x%x monton=%u\n", i, mp.memoryTypes[i].propertyFlags, mp.memoryTypes[i].heapIndex);
    const VkMemoryPropertyFlags HV = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT;
    #define MT(bits, want, no) ({ uint32_t _m = UINT32_MAX; for (uint32_t i = 0; i < mp.memoryTypeCount; i++) if (((bits) & (1u << i)) && (mp.memoryTypes[i].propertyFlags & (want)) == (want) && !(mp.memoryTypes[i].propertyFlags & (no))) { _m = i; break; } _m; })
    #define MKBUF(buf, mem, ptr, sz, usg) do { VkBufferCreateInfo bci_ = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci_.size = (sz); bci_.usage = (usg); CK(vkCreateBuffer(dev, &bci_, NULL, &buf)); \
        VkMemoryRequirements r; vkGetBufferMemoryRequirements(dev, buf, &r); VkMemoryAllocateInfo a = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; a.allocationSize = r.size; \
        a.memoryTypeIndex = MT(r.memoryTypeBits, HV, 0); CK(vkAllocateMemory(dev, &a, NULL, &mem)); CK(vkBindBufferMemory(dev, buf, mem, 0)); CK(vkMapMemory(dev, mem, 0, VK_WHOLE_SIZE, 0, (void **)&ptr)); } while (0)
    // Lastre: memoria mapeada y tocada, que el driver debe considerar «posiblemente escrita» en cada envío
    for (unsigned i = 0; i < lastre / 32; i++) { VkBuffer lb; VkDeviceMemory mm; uint8_t *p; MKBUF(lb, mm, p, 32u << 20, VK_BUFFER_USAGE_TRANSFER_SRC_BIT); for (unsigned o = 0; o < (32u << 20); o += 4096) p[o] = (uint8_t)o; }
    static const unsigned dims[][2] = {{256, 256}, {1024, 1024}, {300, 172}, {2048, 2048}, {512, 128}, {1280, 720}, {64, 64}, {4096, 2048}};
    const VkDeviceSize MAXB = 4096u * 2048u * 4u;
    VkBuffer sb, rb, nb; VkDeviceMemory sm, rm, nm; uint8_t *sp, *rp, *np;
    MKBUF(sb, sm, sp, MAXB, VK_BUFFER_USAGE_TRANSFER_SRC_BIT); MKBUF(rb, rm, rp, MAXB, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    MKBUF(nb, nm, np, 65536, VK_BUFFER_USAGE_TRANSFER_DST_BIT);
    VkCommandPoolCreateInfo cpi = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; cpi.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT; cpi.queueFamilyIndex = fam;
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &cpi, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cai.commandPool = pool; cai.commandBufferCount = 1; VkCommandBuffer cb; CK(vkAllocateCommandBuffers(dev, &cai, &cb));
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; VkFence fe; CK(vkCreateFence(dev, &fci, NULL, &fe));
    #define BEGIN() do { CK(vkResetCommandBuffer(cb, 0)); VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; CK(vkBeginCommandBuffer(cb, &bi)); } while (0)
    #define RUN() do { CK(vkEndCommandBuffer(cb)); VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb; CK(vkResetFences(dev, 1, &fe)); \
        CK(vkQueueSubmit(q, 1, &si, fe)); CK(vkWaitForFences(dev, 1, &fe, VK_TRUE, 20000000000ull)); } while (0)
    #define BARR(img, o, nl, sa, da) do { VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER}; b.oldLayout = o; b.newLayout = nl; b.srcAccessMask = sa; b.dstAccessMask = da; \
        b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED; b.image = img; b.subresourceRange = (VkImageSubresourceRange){VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}; \
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &b); } while (0)
    VkImage img[8]; VkDeviceSize bytes[8]; if (NT > 8) NT = 8;
    if (rondas > 1) {
        // Modo rotación: como un motor con carga progresiva. Cada subida usa un búfer intermedio NUEVO (alloc, map, escribir, copiar,
        // esperar, unmap, free) y las imágenes se destruyen y recrean, para ejercitar la reutilización de memoria del driver.
        VkDeviceMemory imem[8] = {0}; uint32_t semilla[8] = {0}; int vivas[8] = {0}; int malas = 0, comprobadas = 0; uint32_t rnd = 12345;
        printf("rotacion: %d rondas, %d texturas, imagen en memoria %s%s, formato=%s, lastre=%u\n", rondas, NT, host ? "visible por CPU" : "solo GPU", hmap ? " y mapeada" : "", fn, lastre);
        for (int r = 0; r < rondas; r++) {
            for (int t = 0; t < NT; t++) {
                rnd = hsh(rnd + r * 131 + t); unsigned w = dims[t][0], h = dims[t][1];
                bytes[t] = (VkDeviceSize)((w + bw - 1) / bw) * ((h + bw - 1) / bw) * bs;
                if (vivas[t] && (rnd & 3) == 0) continue;                      // algunas se conservan varias rondas
                if (vivas[t]) { vkDestroyImage(dev, img[t], NULL); vkFreeMemory(dev, imem[t], NULL); vivas[t] = 0; }
                VkImageCreateInfo ii = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; ii.imageType = VK_IMAGE_TYPE_2D; ii.format = fmt; ii.extent = (VkExtent3D){w, h, 1}; ii.mipLevels = 1; ii.arrayLayers = 1;
                ii.samples = VK_SAMPLE_COUNT_1_BIT; ii.tiling = VK_IMAGE_TILING_OPTIMAL; ii.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
                CK(vkCreateImage(dev, &ii, NULL, &img[t])); VkMemoryRequirements rq; vkGetImageMemoryRequirements(dev, img[t], &rq);
                VkMemoryAllocateInfo a = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; a.allocationSize = rq.size;
                a.memoryTypeIndex = host ? MT(rq.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT, 0) : MT(rq.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
                if (host && htipo >= 0 && (rq.memoryTypeBits & (1u << htipo))) a.memoryTypeIndex = (uint32_t)htipo;
                CK(vkAllocateMemory(dev, &a, NULL, &imem[t])); CK(vkBindImageMemory(dev, img[t], imem[t], 0)); vivas[t] = 1; semilla[t] = rnd | 1u;
                VkBuffer b2; VkDeviceMemory m2; uint8_t *p2; MKBUF(b2, m2, p2, bytes[t], VK_BUFFER_USAGE_TRANSFER_SRC_BIT);
                for (VkDeviceSize i = 0; i < bytes[t]; i += 4) *(uint32_t *)(p2 + i) = hsh((uint32_t)i * 2654435761u + semilla[t]);
                BEGIN(); BARR(img[t], VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
                VkBufferImageCopy c = {0}; c.imageSubresource = (VkImageSubresourceLayers){VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}; c.imageExtent = (VkExtent3D){w, h, 1};
                vkCmdCopyBufferToImage(cb, b2, img[t], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &c);
                BARR(img[t], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT); RUN();
                vkUnmapMemory(dev, m2); vkDestroyBuffer(dev, b2, NULL); vkFreeMemory(dev, m2, NULL);
            }
            for (int i = 0; i < ruido; i++) { BEGIN(); vkCmdFillBuffer(cb, nb, 0, 65536, 0x11110000u + i); RUN(); }
            for (int t = 0; t < NT; t++) {
                if (!vivas[t]) continue; unsigned w = dims[t][0], h = dims[t][1];
                VkBuffer b3; VkDeviceMemory m3; uint8_t *p3; MKBUF(b3, m3, p3, bytes[t], VK_BUFFER_USAGE_TRANSFER_DST_BIT); memset(p3, 0xEE, bytes[t]);
                BEGIN(); VkBufferImageCopy c = {0}; c.imageSubresource = (VkImageSubresourceLayers){VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}; c.imageExtent = (VkExtent3D){w, h, 1};
                vkCmdCopyImageToBuffer(cb, img[t], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, b3, 1, &c); RUN();
                VkDeviceSize bad = 0, first = 0, zero = 0, ee = 0; unsigned pg = 0, lastpg = ~0u;
                for (VkDeviceSize i = 0; i < bytes[t]; i += 4) { uint32_t e = hsh((uint32_t)i * 2654435761u + semilla[t]), g = *(uint32_t *)(p3 + i);
                    if (e != g) { if (!bad) first = i; bad += 4; if (g == 0) zero += 4; if (g == 0xEEEEEEEEu) ee += 4; if ((unsigned)(i >> 14) != lastpg) { lastpg = (unsigned)(i >> 14); pg++; } } }
                comprobadas++;
                if (bad) { malas++; if (malas <= 12) printf("ronda %d textura %d %ux%u: MAL malos=%llu de %llu (ceros=%llu, sin escribir=%llu) primero=0x%llx paginas16K malas=%u\n", r, t, w, h,
                    (unsigned long long)bad, (unsigned long long)bytes[t], (unsigned long long)zero, (unsigned long long)ee, (unsigned long long)first, pg); }
                vkUnmapMemory(dev, m3); vkDestroyBuffer(dev, b3, NULL); vkFreeMemory(dev, m3, NULL);
            }
        }
        printf(malas ? "RESULTADO FALLO: %d lecturas incorrectas de %d\n" : "RESULTADO OK: %d lecturas incorrectas de %d\n", malas, comprobadas);
        return malas ? 1 : 0;
    }
    printf("lastre=%u MiB imagen en memoria %s%s, ruido=%d, formato=%s\n", lastre, host ? "visible por CPU" : "solo GPU", hmap ? " y mapeada" : "", ruido, fn);
    for (int t = 0; t < NT; t++) {
        unsigned w = dims[t][0], h = dims[t][1]; bytes[t] = (VkDeviceSize)((w + bw - 1) / bw) * ((h + bw - 1) / bw) * bs;
        VkImageCreateInfo ii = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; ii.imageType = VK_IMAGE_TYPE_2D; ii.format = fmt; ii.extent = (VkExtent3D){w, h, 1}; ii.mipLevels = 1; ii.arrayLayers = 1;
        ii.samples = VK_SAMPLE_COUNT_1_BIT; ii.tiling = VK_IMAGE_TILING_OPTIMAL; ii.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        CK(vkCreateImage(dev, &ii, NULL, &img[t])); VkMemoryRequirements r; vkGetImageMemoryRequirements(dev, img[t], &r);
        VkMemoryAllocateInfo a = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; a.allocationSize = r.size;
        a.memoryTypeIndex = host ? MT(r.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT, 0) : MT(r.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT);
        if (host && htipo >= 0 && (r.memoryTypeBits & (1u << htipo))) a.memoryTypeIndex = (uint32_t)htipo;
        if (a.memoryTypeIndex == UINT32_MAX) a.memoryTypeIndex = MT(r.memoryTypeBits, 0, 0);
        if (t == 0) printf("tipo de memoria de la imagen: %u (bits 0x%x)\n", a.memoryTypeIndex, r.memoryTypeBits);
        VkDeviceMemory im; CK(vkAllocateMemory(dev, &a, NULL, &im)); CK(vkBindImageMemory(dev, img[t], im, 0));
        if (hmap) { void *ip; CK(vkMapMemory(dev, im, 0, VK_WHOLE_SIZE, 0, &ip)); }
        // el mismo búfer intermedio para todas: se reescribe sin unmap ni flush
        for (VkDeviceSize i = 0; i < bytes[t]; i += 4) *(uint32_t *)(sp + i) = hsh((uint32_t)i * 2654435761u + (uint32_t)t * 977u + 1u);
        BEGIN(); BARR(img[t], VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 0, VK_ACCESS_TRANSFER_WRITE_BIT);
        VkBufferImageCopy c = {0}; c.imageSubresource = (VkImageSubresourceLayers){VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}; c.imageExtent = (VkExtent3D){w, h, 1};
        vkCmdCopyBufferToImage(cb, sb, img[t], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &c);
        BARR(img[t], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_TRANSFER_READ_BIT); RUN();
    }
    for (int i = 0; i < ruido; i++) { BEGIN(); vkCmdFillBuffer(cb, nb, 0, 65536, 0x11110000u + i); RUN(); }
    int malas = 0;
    for (int t = 0; t < NT; t++) {
        unsigned w = dims[t][0], h = dims[t][1]; memset(rp, 0xEE, bytes[t]);
        BEGIN(); VkBufferImageCopy c = {0}; c.imageSubresource = (VkImageSubresourceLayers){VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}; c.imageExtent = (VkExtent3D){w, h, 1};
        vkCmdCopyImageToBuffer(cb, img[t], VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, rb, 1, &c); RUN();
        VkDeviceSize bad = 0, first = 0, zero = 0, ee = 0; unsigned pg = 0, lastpg = ~0u;
        for (VkDeviceSize i = 0; i < bytes[t]; i += 4) { uint32_t e = hsh((uint32_t)i * 2654435761u + (uint32_t)t * 977u + 1u), g = *(uint32_t *)(rp + i);
            if (e != g) { if (!bad) first = i; bad += 4; if (g == 0) zero += 4; if (g == 0xEEEEEEEEu) ee += 4; if ((unsigned)(i >> 14) != lastpg) { lastpg = (unsigned)(i >> 14); pg++; } } }
        printf("textura %d %ux%u (%llu bytes): %s malos=%llu (ceros=%llu, sin escribir=%llu) primero=0x%llx paginas16K malas=%u de %llu\n", t, w, h, (unsigned long long)bytes[t], bad ? "MAL" : "bien",
               (unsigned long long)bad, (unsigned long long)zero, (unsigned long long)ee, (unsigned long long)first, pg, (unsigned long long)((bytes[t] + 16383) >> 14));
        if (bad) malas++;
    }
    printf(malas ? "RESULTADO FALLO: %d de %d texturas con datos incorrectos\n" : "RESULTADO OK: %d texturas incorrectas de %d\n", malas, NT);
    return malas ? 1 : 0;
}
