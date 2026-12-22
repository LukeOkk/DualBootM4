// vk-swz: swizzle de vista (R8 -> alfa, texto de CS2), texelFetch y textureLod.
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <windows.h>
#include <stdio.h>
#include <string.h>
static VkBool32 VKAPI_PTR dbg(VkDebugUtilsMessageSeverityFlagBitsEXT sev, VkDebugUtilsMessageTypeFlagsEXT t,
                              const VkDebugUtilsMessengerCallbackDataEXT *d, void *u) {
    (void)t; (void)u; printf("MESA[%x]: %s\n", (unsigned)sev, d->pMessage ? d->pMessage : ""); fflush(stdout); return VK_FALSE; }
#define L(n) PFN_##n n = (PFN_##n)gi(inst, #n)
#define CK(x) do { VkResult _r = (x); if (_r != VK_SUCCESS) { printf("FALLO %s r=%d\n", #x, _r); return 2; } } while (0)
int main(void) {
    HMODULE m = LoadLibraryA("vulkan-1.dll"); if (!m) { puts("FALLO sin vulkan-1.dll"); return 2; }
    PFN_vkGetInstanceProcAddr gi = (PFN_vkGetInstanceProcAddr)GetProcAddress(m, "vkGetInstanceProcAddr");
    VkInstance inst = VK_NULL_HANDLE;
    PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gi(NULL, "vkCreateInstance");
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion = VK_API_VERSION_1_1;
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo = &ai;
    const char *exts[] = {VK_EXT_DEBUG_UTILS_EXTENSION_NAME};
    VkDebugUtilsMessengerCreateInfoEXT mci = {VK_STRUCTURE_TYPE_DEBUG_UTILS_MESSENGER_CREATE_INFO_EXT};
    mci.messageSeverity = 0x1111; mci.messageType = 0x7; mci.pfnUserCallback = dbg;
    ici.enabledExtensionCount = 1; ici.ppEnabledExtensionNames = exts; ici.pNext = &mci;
    CK(ci(&ici, NULL, &inst));
    { PFN_vkCreateDebugUtilsMessengerEXT cm = (PFN_vkCreateDebugUtilsMessengerEXT)gi(inst, "vkCreateDebugUtilsMessengerEXT");
      VkDebugUtilsMessengerEXT me; if (cm) cm(inst, &mci, NULL, &me); }
    L(vkEnumeratePhysicalDevices); L(vkGetPhysicalDeviceProperties); L(vkGetPhysicalDeviceQueueFamilyProperties);
    L(vkGetPhysicalDeviceMemoryProperties); L(vkCreateDevice); L(vkGetDeviceProcAddr);
    uint32_t n = 8; VkPhysicalDevice pds[8]; CK(vkEnumeratePhysicalDevices(inst, &n, pds));
    VkPhysicalDevice pd = VK_NULL_HANDLE;
    for (uint32_t i = 0; i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pds[i], &p);
        printf("dispositivo %u: %s tipo=%d\n", i, p.deviceName, p.deviceType);
        if (!pd && strstr(p.deviceName, "Apple")) pd = pds[i]; }
    if (!pd) { puts("FALLO sin dispositivo Apple"); return 2; }
    uint32_t qn = 8; VkQueueFamilyProperties qf[8]; vkGetPhysicalDeviceQueueFamilyProperties(pd, &qn, qf);
    uint32_t fam = UINT32_MAX; for (uint32_t i = 0; i < qn; i++) if (qf[i].queueFlags & (VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT)) { fam = i; break; }
    float pr = 1.0f; VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex = fam; qci.queueCount = 1; qci.pQueuePriorities = &pr;
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.queueCreateInfoCount = 1; dci.pQueueCreateInfos = &qci;
    VkDevice dev; CK(vkCreateDevice(pd, &dci, NULL, &dev));
    #define D(nm) PFN_##nm nm = (PFN_##nm)vkGetDeviceProcAddr(dev, #nm)
    D(vkGetDeviceQueue); D(vkCreateBuffer); D(vkGetBufferMemoryRequirements); D(vkAllocateMemory); D(vkBindBufferMemory);
    D(vkMapMemory); D(vkCreateCommandPool); D(vkAllocateCommandBuffers); D(vkBeginCommandBuffer); D(vkEndCommandBuffer);
    D(vkCreateFence); D(vkResetFences); D(vkQueueSubmit); D(vkWaitForFences); D(vkCreateImage); D(vkGetImageMemoryRequirements);
    D(vkBindImageMemory); D(vkCreateImageView); D(vkCreateSampler); D(vkCreateDescriptorSetLayout); D(vkCreatePipelineLayout);
    D(vkCreateShaderModule); D(vkCreateComputePipelines); D(vkCreateDescriptorPool); D(vkAllocateDescriptorSets);
    D(vkUpdateDescriptorSets); D(vkCmdPipelineBarrier); D(vkCmdCopyBufferToImage); D(vkCmdBindPipeline);
    D(vkCmdBindDescriptorSets); D(vkCmdDispatch); D(vkResetCommandBuffer);
    VkQueue q; vkGetDeviceQueue(dev, fam, 0, &q);
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    #define MT(bits, want) ({ uint32_t _m = UINT32_MAX; for (uint32_t i = 0; i < mp.memoryTypeCount; i++) if (((bits) & (1u << i)) && (mp.memoryTypes[i].propertyFlags & (want)) == (want)) { _m = i; break; } _m; })
    const uint32_t W = 64, N = W * W;
    /* buffers: staging (pattern) and output */
    VkBuffer bufs[2]; VkDeviceMemory mems[2]; uint32_t *ptr[2];
    for (int b = 0; b < 2; b++) {
        VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = N * 8;
        bci.usage = b ? VK_BUFFER_USAGE_STORAGE_BUFFER_BIT : VK_BUFFER_USAGE_TRANSFER_SRC_BIT;
        CK(vkCreateBuffer(dev, &bci, NULL, &bufs[b])); VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, bufs[b], &mr);
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size;
        mai.memoryTypeIndex = MT(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        CK(vkAllocateMemory(dev, &mai, NULL, &mems[b])); CK(vkBindBufferMemory(dev, bufs[b], mems[b], 0));
        CK(vkMapMemory(dev, mems[b], 0, N * 8, 0, (void **)&ptr[b]));
    }
    /* byte order in memory: c0 c1 c2 c3 = (x*4, y*4, 0x80, idx&255) */
    for (uint32_t y = 0; y < W; y++) for (uint32_t x = 0; x < W; x++) {
        uint32_t i = y * W + x; ptr[0][i] = (x * 4) | ((y * 4) << 8) | (0x80u << 16) | ((i & 255u) << 24); }
    static const uint32_t spv[] = {
    #include "vk-swz.spv.h"
    };
    VkShaderModuleCreateInfo smi = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO}; smi.codeSize = sizeof(spv); smi.pCode = spv;
    VkShaderModule sm; CK(vkCreateShaderModule(dev, &smi, NULL, &sm));
    VkDescriptorSetLayoutBinding lb[2] = {{0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL},
                                          {1, VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 1, VK_SHADER_STAGE_COMPUTE_BIT, NULL}};
    VkDescriptorSetLayoutCreateInfo dli = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO}; dli.bindingCount = 2; dli.pBindings = lb;
    VkDescriptorSetLayout dsl; CK(vkCreateDescriptorSetLayout(dev, &dli, NULL, &dsl));
    VkPipelineLayoutCreateInfo pli = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO}; pli.setLayoutCount = 1; pli.pSetLayouts = &dsl;
    VkPipelineLayout pl; CK(vkCreatePipelineLayout(dev, &pli, NULL, &pl));
    VkComputePipelineCreateInfo cpi = {VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO}; cpi.layout = pl;
    cpi.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO; cpi.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT; cpi.stage.module = sm; cpi.stage.pName = "main";
    VkPipeline pipe; CK(vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cpi, NULL, &pipe));
    VkSamplerCreateInfo sci = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO}; sci.magFilter = sci.minFilter = VK_FILTER_NEAREST;
    VkSampler smp; CK(vkCreateSampler(dev, &sci, NULL, &smp));
    VkDescriptorPoolSize ps[2] = {{VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 8}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER, 8}};
    VkDescriptorPoolCreateInfo dpi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO}; dpi.maxSets = 8; dpi.poolSizeCount = 2; dpi.pPoolSizes = ps;
    VkDescriptorPool dp; CK(vkCreateDescriptorPool(dev, &dpi, NULL, &dp));
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; pci.queueFamilyIndex = fam; pci.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cai.commandPool = pool; cai.commandBufferCount = 1;
    VkCommandBuffer cb; CK(vkAllocateCommandBuffers(dev, &cai, &cb));
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; VkFence fe; CK(vkCreateFence(dev, &fci, NULL, &fe));
    #define SW(r,g,b,a) {VK_COMPONENT_SWIZZLE_##r, VK_COMPONENT_SWIZZLE_##g, VK_COMPONENT_SWIZZLE_##b, VK_COMPONENT_SWIZZLE_##a}
    struct { const char *nom; VkFormat fmt; VkComponentMapping sw; } cs[] = {
        {"R8 identidad", VK_FORMAT_R8_UNORM, SW(IDENTITY,IDENTITY,IDENTITY,IDENTITY)},
        {"R8 (0,0,0,R) texto CS2", VK_FORMAT_R8_UNORM, SW(ZERO,ZERO,ZERO,R)},
        {"R8 (1,1,1,R)", VK_FORMAT_R8_UNORM, SW(ONE,ONE,ONE,R)},
        {"R8 (R,0,0,1) explicito", VK_FORMAT_R8_UNORM, SW(R,ZERO,ZERO,ONE)},
        {"RGBA8 (A,B,G,R)", VK_FORMAT_R8G8B8A8_UNORM, SW(A,B,G,R)},
        {"RGBA8 (R,G,B,1)", VK_FORMAT_R8G8B8A8_UNORM, SW(R,G,B,ONE)},
        {"RG8 (R,G,0,1)", VK_FORMAT_R8G8_UNORM, SW(R,G,ZERO,ONE)},
    };
    int fallos = 0;
    for (unsigned c = 0; c < sizeof(cs) / sizeof(cs[0]); c++) {
        VkImageCreateInfo ii = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; ii.imageType = VK_IMAGE_TYPE_2D; ii.format = cs[c].fmt;
        ii.extent.width = W; ii.extent.height = W; ii.extent.depth = 1; ii.mipLevels = 1; ii.arrayLayers = 1; ii.samples = 1;
        ii.tiling = VK_IMAGE_TILING_OPTIMAL; ii.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        VkImage im; CK(vkCreateImage(dev, &ii, NULL, &im)); VkMemoryRequirements mr; vkGetImageMemoryRequirements(dev, im, &mr);
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size;
        mai.memoryTypeIndex = MT(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
        VkDeviceMemory imem; CK(vkAllocateMemory(dev, &mai, NULL, &imem)); CK(vkBindImageMemory(dev, im, imem, 0));
        VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO}; vi.image = im; vi.viewType = VK_IMAGE_VIEW_TYPE_2D; vi.format = cs[c].fmt; vi.components = cs[c].sw;
        vi.subresourceRange.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; vi.subresourceRange.levelCount = 1; vi.subresourceRange.layerCount = 1;
        VkImageView iv; CK(vkCreateImageView(dev, &vi, NULL, &iv));
        VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO}; dai.descriptorPool = dp; dai.descriptorSetCount = 1; dai.pSetLayouts = &dsl;
        VkDescriptorSet ds; CK(vkAllocateDescriptorSets(dev, &dai, &ds));
        VkDescriptorImageInfo dii = {smp, iv, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL}; VkDescriptorBufferInfo dbi = {bufs[1], 0, N * 8};
        VkWriteDescriptorSet wd[2] = {{VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET}, {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET}};
        wd[0].dstSet = ds; wd[0].dstBinding = 0; wd[0].descriptorCount = 1; wd[0].descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER; wd[0].pImageInfo = &dii;
        wd[1].dstSet = ds; wd[1].dstBinding = 1; wd[1].descriptorCount = 1; wd[1].descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER; wd[1].pBufferInfo = &dbi;
        vkUpdateDescriptorSets(dev, 2, wd, 0, NULL);
        memset(ptr[1], 0xEE, N * 8);
        CK(vkResetCommandBuffer(cb, 0)); VkCommandBufferBeginInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; CK(vkBeginCommandBuffer(cb, &cbi));
        VkImageMemoryBarrier ib = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER}; ib.image = im; ib.subresourceRange = vi.subresourceRange;
        ib.srcQueueFamilyIndex = ib.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
        ib.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED; ib.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL; ib.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &ib);
        VkBufferImageCopy bic = {0}; bic.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; bic.imageSubresource.layerCount = 1;
        bic.imageExtent.width = W; bic.imageExtent.height = W; bic.imageExtent.depth = 1;
        vkCmdCopyBufferToImage(cb, bufs[0], im, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
        ib.oldLayout = ib.newLayout; ib.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL; ib.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; ib.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, 0, 0, NULL, 0, NULL, 1, &ib);
        vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
        vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &ds, 0, NULL);
        vkCmdDispatch(cb, W / 8, W / 8, 1);
        VkMemoryBarrier mb = {VK_STRUCTURE_TYPE_MEMORY_BARRIER}; mb.srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT; mb.dstAccessMask = VK_ACCESS_HOST_READ_BIT;
        vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT, 0, 1, &mb, 0, NULL, 0, NULL);
        CK(vkEndCommandBuffer(cb)); CK(vkResetFences(dev, 1, &fe));
        VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb;
        CK(vkQueueSubmit(q, 1, &si, fe)); CK(vkWaitForFences(dev, 1, &fe, VK_TRUE, 5000000000ull));
        unsigned bpp = cs[c].fmt == VK_FORMAT_R8_UNORM ? 1 : cs[c].fmt == VK_FORMAT_R8G8_UNORM ? 2 : 4;
        const uint8_t *src = (const uint8_t *)ptr[0];
        unsigned malF = 0, malS = 0; uint32_t eF = 0, oF = 0, oS = 0;
        for (uint32_t i = 0; i < N; i++) {
            uint32_t ch[4] = {0, 0, 0, 255};
            for (unsigned k = 0; k < bpp; k++) ch[k] = src[i * bpp + k];
            const VkComponentSwizzle s4[4] = {cs[c].sw.r, cs[c].sw.g, cs[c].sw.b, cs[c].sw.a};
            uint32_t e = 0;
            for (unsigned k = 0; k < 4; k++) {
                uint32_t v;
                switch (s4[k]) {
                case VK_COMPONENT_SWIZZLE_IDENTITY: v = ch[k]; break;
                case VK_COMPONENT_SWIZZLE_ZERO: v = 0; break;
                case VK_COMPONENT_SWIZZLE_ONE: v = 255; break;
                default: v = ch[s4[k] - VK_COMPONENT_SWIZZLE_R]; break;
                }
                e |= v << (8 * k);
            }
            if (ptr[1][i * 2] != e) { if (!malF) { eF = e; oF = ptr[1][i * 2]; } malF++; }
            if (ptr[1][i * 2 + 1] != e) { if (!malS) oS = ptr[1][i * 2 + 1]; malS++; }
        }
        printf("%-26s fetch malos=%4u sample malos=%4u (1er: esperado %08x fetch %08x sample %08x)\n", cs[c].nom, malF, malS, eF, oF, oS);
        if (malF || malS) fallos++;
    }
    puts(fallos ? "RESULTADO FALLO: algun swizzle incorrecto" : "RESULTADO OK: swizzles exactos");
    return fallos ? 4 : 0;
}
