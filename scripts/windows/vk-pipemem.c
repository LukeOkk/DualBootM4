// vk-pipemem: memoria privada y tiempo por pipeline grafico (shaders distintos via spec constant).
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <string.h>
#include <math.h>
#define CK(x) do { VkResult _r = (x); if (_r != VK_SUCCESS) { printf("FALLO %s r=%d\n", #x, _r); return 2; } } while (0)
static float h2f(uint16_t h) {
    unsigned e = (h >> 10) & 31, m = h & 1023; float v;
    if (e == 0) v = ldexpf((float)m, -24); else if (e == 31) v = 65504.f; else v = ldexpf(1.f + m / 1024.f, (int)e - 15);
    return (h & 0x8000) ? -v : v; }
static float uf(unsigned bits, unsigned mb) { /* unsigned small float: mb mantissa bits, 5 exp bits */
    unsigned m = bits & ((1u << mb) - 1), e = bits >> mb;
    if (e == 0) return ldexpf((float)m, -14 - (int)mb);
    return ldexpf(1.f + (float)m / (float)(1u << mb), (int)e - 15); }
static const uint32_t vspv[] = {
#include "vk-blend.vert.h"
};
static const uint32_t fspv[] = {
#include "vk-pipemem.frag.h"
};
int main(void) {
    HMODULE m = LoadLibraryA("vulkan-1.dll"); if (!m) { puts("FALLO sin vulkan-1.dll"); return 2; }
    PFN_vkGetInstanceProcAddr gi = (PFN_vkGetInstanceProcAddr)GetProcAddress(m, "vkGetInstanceProcAddr");
    #define L(n) PFN_##n n = (PFN_##n)gi(inst, #n)
    VkInstance inst = VK_NULL_HANDLE;
    PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gi(NULL, "vkCreateInstance");
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion = VK_API_VERSION_1_3;
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo = &ai;
    CK(ci(&ici, NULL, &inst));
    L(vkEnumeratePhysicalDevices); L(vkGetPhysicalDeviceProperties); L(vkGetPhysicalDeviceQueueFamilyProperties);
    L(vkGetPhysicalDeviceMemoryProperties); L(vkCreateDevice); L(vkGetDeviceProcAddr); L(vkGetPhysicalDeviceFeatures2);
    L(vkEnumerateDeviceExtensionProperties);
    uint32_t n = 8; VkPhysicalDevice pds[8]; CK(vkEnumeratePhysicalDevices(inst, &n, pds));
    VkPhysicalDevice pd = VK_NULL_HANDLE;
    for (uint32_t i = 0; i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pds[i], &p);
        if (!pd && strstr(p.deviceName, "Apple")) { pd = pds[i]; printf("dispositivo: %s\n", p.deviceName); } }
    if (!pd) { puts("FALLO sin dispositivo Apple"); return 2; }
    uint32_t ne = 0; vkEnumerateDeviceExtensionProperties(pd, NULL, &ne, NULL);
    VkExtensionProperties *ep = calloc(ne, sizeof(*ep)); vkEnumerateDeviceExtensionProperties(pd, NULL, &ne, ep);
    int has_eds3 = 0; for (uint32_t i = 0; i < ne; i++) if (!strcmp(ep[i].extensionName, VK_EXT_EXTENDED_DYNAMIC_STATE_3_EXTENSION_NAME)) has_eds3 = 1;
    VkPhysicalDeviceExtendedDynamicState3FeaturesEXT e3 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTENDED_DYNAMIC_STATE_3_FEATURES_EXT};
    VkPhysicalDeviceVulkan13Features f13 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES}; f13.pNext = has_eds3 ? &e3 : NULL;
    VkPhysicalDeviceFeatures2 f2 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_FEATURES_2}; f2.pNext = &f13;
    vkGetPhysicalDeviceFeatures2(pd, &f2);
    has_eds3 = has_eds3 && e3.extendedDynamicState3ColorBlendEnable && e3.extendedDynamicState3ColorBlendEquation;
    printf("dynamicRendering=%u eds3 blend=%d\n", f13.dynamicRendering, has_eds3);
    if (!f13.dynamicRendering) { puts("FALLO sin dynamicRendering"); return 2; }
    VkPhysicalDeviceExtendedDynamicState3FeaturesEXT e3on = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTENDED_DYNAMIC_STATE_3_FEATURES_EXT};
    e3on.extendedDynamicState3ColorBlendEnable = e3on.extendedDynamicState3ColorBlendEquation = VK_TRUE;
    VkPhysicalDeviceVulkan13Features f13on = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES}; f13on.dynamicRendering = VK_TRUE;
    f13on.pNext = has_eds3 ? &e3on : NULL;
    uint32_t qn = 8; VkQueueFamilyProperties qf[8]; vkGetPhysicalDeviceQueueFamilyProperties(pd, &qn, qf);
    uint32_t fam = UINT32_MAX; for (uint32_t i = 0; i < qn; i++) if (qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { fam = i; break; }
    float pr = 1.0f; VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex = fam; qci.queueCount = 1; qci.pQueuePriorities = &pr;
    const char *dext[] = {VK_EXT_EXTENDED_DYNAMIC_STATE_3_EXTENSION_NAME};
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.pNext = &f13on; dci.queueCreateInfoCount = 1; dci.pQueueCreateInfos = &qci;
    dci.enabledExtensionCount = has_eds3 ? 1 : 0; dci.ppEnabledExtensionNames = dext;
    VkDevice dev; CK(vkCreateDevice(pd, &dci, NULL, &dev));
    #define D(nm) PFN_##nm nm = (PFN_##nm)vkGetDeviceProcAddr(dev, #nm)
    D(vkGetDeviceQueue); D(vkCreateBuffer); D(vkGetBufferMemoryRequirements); D(vkAllocateMemory); D(vkBindBufferMemory);
    D(vkMapMemory); D(vkCreateCommandPool); D(vkAllocateCommandBuffers); D(vkBeginCommandBuffer); D(vkEndCommandBuffer);
    D(vkCreateFence); D(vkResetFences); D(vkQueueSubmit); D(vkWaitForFences); D(vkCreateImage); D(vkGetImageMemoryRequirements);
    D(vkBindImageMemory); D(vkCreateImageView); D(vkCreateSampler); D(vkCreateDescriptorSetLayout); D(vkCreatePipelineLayout);
    D(vkCreateShaderModule); D(vkCreateGraphicsPipelines); D(vkCreateDescriptorPool); D(vkAllocateDescriptorSets);
    D(vkUpdateDescriptorSets); D(vkCmdPipelineBarrier); D(vkCmdCopyBufferToImage); D(vkCmdCopyImageToBuffer); D(vkCmdBindPipeline);
    D(vkCmdBindDescriptorSets); D(vkCmdDraw); D(vkResetCommandBuffer); D(vkCmdBeginRendering); D(vkCmdEndRendering);
    D(vkCmdPushConstants); D(vkCmdClearColorImage); D(vkCmdClearAttachments); D(vkCmdSetViewport); D(vkCmdSetScissor);
    PFN_vkCmdSetColorBlendEnableEXT setBE = has_eds3 ? (PFN_vkCmdSetColorBlendEnableEXT)vkGetDeviceProcAddr(dev, "vkCmdSetColorBlendEnableEXT") : NULL;
    PFN_vkCmdSetColorBlendEquationEXT setBQ = has_eds3 ? (PFN_vkCmdSetColorBlendEquationEXT)vkGetDeviceProcAddr(dev, "vkCmdSetColorBlendEquationEXT") : NULL;
    VkQueue q; vkGetDeviceQueue(dev, fam, 0, &q);
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    #define MT(bits, want) ({ uint32_t _m = UINT32_MAX; for (uint32_t i = 0; i < mp.memoryTypeCount; i++) if (((bits) & (1u << i)) && (mp.memoryTypes[i].propertyFlags & (want)) == (want)) { _m = i; break; } _m; })
    const uint32_t W = 64, N = W * W;
    VkBuffer bufs[2]; VkDeviceMemory mems[2]; uint8_t *ptr[2];
    for (int b = 0; b < 2; b++) {
        VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = N * 8;
        bci.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT;
        CK(vkCreateBuffer(dev, &bci, NULL, &bufs[b])); VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, bufs[b], &mr);
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size;
        mai.memoryTypeIndex = MT(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT);
        CK(vkAllocateMemory(dev, &mai, NULL, &mems[b])); CK(vkBindBufferMemory(dev, bufs[b], mems[b], 0));
        CK(vkMapMemory(dev, mems[b], 0, N * 8, 0, (void **)&ptr[b]));
    }
    for (uint32_t y = 0; y < W; y++) for (uint32_t x = 0; x < W; x++) ptr[0][y * W + x] = (uint8_t)(x * 4); /* atlas R8 */
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; pci.queueFamilyIndex = fam; pci.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cai.commandPool = pool; cai.commandBufferCount = 1;
    VkCommandBuffer cb; CK(vkAllocateCommandBuffers(dev, &cai, &cb));
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; VkFence fe; CK(vkCreateFence(dev, &fci, NULL, &fe));
    VkCommandBufferBeginInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb;
    /* atlas R8 con vista (0,0,0,R) */
    VkImageCreateInfo ti = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; ti.imageType = VK_IMAGE_TYPE_2D; ti.format = VK_FORMAT_R8_UNORM;
    ti.extent.width = W; ti.extent.height = W; ti.extent.depth = 1; ti.mipLevels = 1; ti.arrayLayers = 1; ti.samples = 1;
    ti.tiling = VK_IMAGE_TILING_OPTIMAL; ti.usage = VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
    VkImage tex; CK(vkCreateImage(dev, &ti, NULL, &tex)); { VkMemoryRequirements mr; vkGetImageMemoryRequirements(dev, tex, &mr);
    VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size; mai.memoryTypeIndex = MT(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT);
    VkDeviceMemory tm; CK(vkAllocateMemory(dev, &mai, NULL, &tm)); CK(vkBindImageMemory(dev, tex, tm, 0)); }
    VkImageSubresourceRange sr = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    CK(vkBeginCommandBuffer(cb, &cbi));
    { VkImageMemoryBarrier ib = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER}; ib.image = tex; ib.subresourceRange = sr; ib.srcQueueFamilyIndex = ib.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
      ib.oldLayout = VK_IMAGE_LAYOUT_UNDEFINED; ib.newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL; ib.dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
      vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &ib);
      VkBufferImageCopy bic = {0}; bic.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; bic.imageSubresource.layerCount = 1;
      bic.imageExtent.width = W; bic.imageExtent.height = W; bic.imageExtent.depth = 1;
      vkCmdCopyBufferToImage(cb, bufs[0], tex, VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, 1, &bic);
      ib.oldLayout = ib.newLayout; ib.newLayout = VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL; ib.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT; ib.dstAccessMask = VK_ACCESS_SHADER_READ_BIT;
      vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT, 0, 0, NULL, 0, NULL, 1, &ib); }
    CK(vkEndCommandBuffer(cb)); CK(vkResetFences(dev, 1, &fe)); CK(vkQueueSubmit(q, 1, &si, fe)); CK(vkWaitForFences(dev, 1, &fe, VK_TRUE, 5000000000ull));
    VkImageViewCreateInfo tvi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO}; tvi.image = tex; tvi.viewType = VK_IMAGE_VIEW_TYPE_2D; tvi.format = VK_FORMAT_R8_UNORM;
    tvi.components.r = tvi.components.g = tvi.components.b = VK_COMPONENT_SWIZZLE_ZERO; tvi.components.a = VK_COMPONENT_SWIZZLE_R; tvi.subresourceRange = sr;
    VkImageView tv; CK(vkCreateImageView(dev, &tvi, NULL, &tv));
    VkSamplerCreateInfo sci = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO}; sci.magFilter = sci.minFilter = VK_FILTER_LINEAR; sci.maxLod = 0.25f;
    sci.addressModeU = sci.addressModeV = sci.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE;
    VkSampler smp; CK(vkCreateSampler(dev, &sci, NULL, &smp));
    VkDescriptorSetLayoutBinding lb = {0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo dli = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO}; dli.bindingCount = 1; dli.pBindings = &lb;
    VkDescriptorSetLayout dsl; CK(vkCreateDescriptorSetLayout(dev, &dli, NULL, &dsl));
    VkPushConstantRange pcr = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 20};
    VkPipelineLayoutCreateInfo pli = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO}; pli.setLayoutCount = 1; pli.pSetLayouts = &dsl; pli.pushConstantRangeCount = 1; pli.pPushConstantRanges = &pcr;
    VkPipelineLayout pl; CK(vkCreatePipelineLayout(dev, &pli, NULL, &pl));
    VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1};
    VkDescriptorPoolCreateInfo dpi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO}; dpi.maxSets = 1; dpi.poolSizeCount = 1; dpi.pPoolSizes = &ps;
    VkDescriptorPool dp; CK(vkCreateDescriptorPool(dev, &dpi, NULL, &dp));
    VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO}; dai.descriptorPool = dp; dai.descriptorSetCount = 1; dai.pSetLayouts = &dsl;
    VkDescriptorSet ds; CK(vkAllocateDescriptorSets(dev, &dai, &ds));
    VkDescriptorImageInfo dii = {smp, tv, VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
    VkWriteDescriptorSet wd = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET}; wd.dstSet = ds; wd.descriptorCount = 1; wd.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER; wd.pImageInfo = &dii;
    vkUpdateDescriptorSets(dev, 1, &wd, 0, NULL);
    VkShaderModule vs, fs;
    { VkShaderModuleCreateInfo smi = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO}; smi.codeSize = sizeof(vspv); smi.pCode = vspv; CK(vkCreateShaderModule(dev, &smi, NULL, &vs));
      smi.codeSize = sizeof(fspv); smi.pCode = fspv; CK(vkCreateShaderModule(dev, &smi, NULL, &fs)); }
    #define PRIV() ({ PROCESS_MEMORY_COUNTERS_EX pm = {sizeof(pm)}; GetProcessMemoryInfo(GetCurrentProcess(), (PROCESS_MEMORY_COUNTERS *)&pm, sizeof(pm)); (double)pm.PrivateUsage / 1048576.0; })
    const int NP = 400; VkPipeline *pipes = calloc(NP, sizeof(VkPipeline));
    VkFormat cf = VK_FORMAT_B8G8R8A8_UNORM;
    double m0 = PRIV(); LARGE_INTEGER fq, t0, t1; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t0);
    for (int k = 0; k < NP; k++) {
        VkSpecializationMapEntry me = {0, 0, 4}; int kv = k; VkSpecializationInfo spi = {1, &me, 4, &kv};
        VkPipelineShaderStageCreateInfo st[2] = {{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO}, {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO}};
        st[0].stage = VK_SHADER_STAGE_VERTEX_BIT; st[0].module = vs; st[0].pName = "main";
        st[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT; st[1].module = fs; st[1].pName = "main"; st[1].pSpecializationInfo = &spi;
        VkPipelineColorBlendAttachmentState ba = {0}; ba.colorWriteMask = 0xf; ba.blendEnable = VK_TRUE;
        ba.srcColorBlendFactor = VK_BLEND_FACTOR_SRC_ALPHA; ba.dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        ba.srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE; ba.dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
        VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO}; ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
        VkPipelineViewportStateCreateInfo vp = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO}; vp.viewportCount = 1; vp.scissorCount = 1;
        VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO}; rs.lineWidth = 1;
        VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO}; ms.rasterizationSamples = 1;
        VkPipelineColorBlendStateCreateInfo cbs = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO}; cbs.attachmentCount = 1; cbs.pAttachments = &ba;
        VkDynamicState dyns[2] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
        VkPipelineDynamicStateCreateInfo dy = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO}; dy.dynamicStateCount = 2; dy.pDynamicStates = dyns;
        VkPipelineRenderingCreateInfo pri = {VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO}; pri.colorAttachmentCount = 1; pri.pColorAttachmentFormats = &cf;
        VkGraphicsPipelineCreateInfo gp = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO}; gp.pNext = &pri; gp.stageCount = 2; gp.pStages = st;
        gp.pVertexInputState = &vi; gp.pInputAssemblyState = &ia; gp.pViewportState = &vp; gp.pRasterizationState = &rs; gp.pMultisampleState = &ms;
        gp.pColorBlendState = &cbs; gp.pDynamicState = &dy; gp.layout = pl;
        CK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gp, NULL, &pipes[k]));
        if (k == 99 || k == NP - 1) { QueryPerformanceCounter(&t1); double mm = PRIV();
            printf("pipelines=%d privado=%.1f MB (+%.1f MB, %.0f KB/pipeline) tiempo=%.0f ms (%.1f ms/pipeline)\n", k + 1, mm, mm - m0,
                   (mm - m0) * 1024.0 / (k + 1), (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart, (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart / (k + 1)); }
    }
    D(vkDestroyPipeline);
    for (int k = 0; k < NP; k++) vkDestroyPipeline(dev, pipes[k], NULL);
    printf("tras destruir: privado=%.1f MB (+%.1f MB sobre el inicio)\n", PRIV(), PRIV() - m0);
    int fallos = 0;
    puts(fallos ? "RESULTADO FALLO" : "RESULTADO FIN");
    return fallos ? 4 : 0;
}
