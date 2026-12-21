// vk-atlas: el atlas de glifos de CS2. R8 WxW (1024), uso TRANSFER_SRC|TRANSFER_DST|SAMPLED|COLOR_ATTACHMENT
// (0x17, comprimido en G16), rellenado por render / copia / copia+render / ClearColorImage, en layout OPTIMAL
// o GENERAL; se comprueba (a) su contenido via vkCmdCopyImageToBuffer y (b) muestreado con vista (0,0,0,R)
// como alfa de un quad blanco sobre RGBA8 negro (lo que hace el texto de Panorama).
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define CK(x) do { VkResult _r = (x); if (_r != VK_SUCCESS) { printf("FALLO %s r=%d\n", #x, _r); exit(2); } } while (0)
static const uint32_t vspv[] = {
#include "vk-blend.vert.h"
};
static const uint32_t fspv[] = {
#include "vk-atlas.frag.h"
};
#define FN(n) static PFN_##n n;
FN(vkGetDeviceQueue) FN(vkCreateBuffer) FN(vkGetBufferMemoryRequirements) FN(vkAllocateMemory) FN(vkBindBufferMemory)
FN(vkMapMemory) FN(vkCreateCommandPool) FN(vkAllocateCommandBuffers) FN(vkBeginCommandBuffer) FN(vkEndCommandBuffer)
FN(vkCreateFence) FN(vkResetFences) FN(vkQueueSubmit) FN(vkWaitForFences) FN(vkCreateImage) FN(vkGetImageMemoryRequirements)
FN(vkBindImageMemory) FN(vkCreateImageView) FN(vkCreateSampler) FN(vkCreateDescriptorSetLayout) FN(vkCreatePipelineLayout)
FN(vkCreateShaderModule) FN(vkCreateGraphicsPipelines) FN(vkCreateDescriptorPool) FN(vkAllocateDescriptorSets)
FN(vkUpdateDescriptorSets) FN(vkCmdPipelineBarrier) FN(vkCmdCopyBufferToImage) FN(vkCmdCopyImageToBuffer) FN(vkCmdBindPipeline)
FN(vkCmdBindDescriptorSets) FN(vkCmdDraw) FN(vkResetCommandBuffer) FN(vkCmdBeginRendering) FN(vkCmdEndRendering)
FN(vkCmdPushConstants) FN(vkCmdClearColorImage) FN(vkCmdSetViewport) FN(vkCmdSetScissor) FN(vkDestroyImage) FN(vkDestroyImageView) FN(vkFreeMemory)
static VkDevice dev; static VkQueue q; static VkCommandBuffer cb; static VkFence fe; static VkPhysicalDeviceMemoryProperties mp;
static uint32_t W; static VkMemoryPropertyFlags img_mem = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT;
static uint32_t mt(uint32_t bits, VkMemoryPropertyFlags want) {
    for (uint32_t i = 0; i < mp.memoryTypeCount; i++) if ((bits & (1u << i)) && (mp.memoryTypes[i].propertyFlags & want) == want) return i;
    return UINT32_MAX; }
static void begin(void) { VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; CK(vkResetCommandBuffer(cb, 0)); CK(vkBeginCommandBuffer(cb, &bi)); }
static void submit(void) { VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb;
    CK(vkEndCommandBuffer(cb)); CK(vkResetFences(dev, 1, &fe)); CK(vkQueueSubmit(q, 1, &si, fe)); CK(vkWaitForFences(dev, 1, &fe, VK_TRUE, 10000000000ull)); }
static const VkImageSubresourceRange SR = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
static void barrier(VkImage im, VkImageLayout o, VkImageLayout n, VkAccessFlags sa, VkAccessFlags da, VkPipelineStageFlags ss, VkPipelineStageFlags ds) {
    VkImageMemoryBarrier b = {VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER}; b.image = im; b.subresourceRange = SR; b.oldLayout = o; b.newLayout = n;
    b.srcAccessMask = sa; b.dstAccessMask = da; b.srcQueueFamilyIndex = b.dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED;
    vkCmdPipelineBarrier(cb, ss, ds, 0, 0, NULL, 0, NULL, 1, &b); }
static VkImage mkimg(VkFormat f, VkImageUsageFlags u, VkDeviceMemory *m) {
    VkImageCreateInfo ii = {VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO}; ii.imageType = VK_IMAGE_TYPE_2D; ii.format = f; ii.extent.width = W; ii.extent.height = W;
    ii.extent.depth = 1; ii.mipLevels = 1; ii.arrayLayers = 1; ii.samples = 1; ii.tiling = VK_IMAGE_TILING_OPTIMAL; ii.usage = u;
    VkImage im; CK(vkCreateImage(dev, &ii, NULL, &im)); VkMemoryRequirements mr; vkGetImageMemoryRequirements(dev, im, &mr);
    VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size; mai.memoryTypeIndex = mt(mr.memoryTypeBits, img_mem);
    if (mai.memoryTypeIndex == UINT32_MAX) { printf("sin tipo de memoria 0x%x para la imagen (bits 0x%x)\n", img_mem, mr.memoryTypeBits); exit(2); }
    static int dicho; if (!dicho++) printf("imagenes: tipo %u flags=0x%x\n", mai.memoryTypeIndex, mp.memoryTypes[mai.memoryTypeIndex].propertyFlags);
    CK(vkAllocateMemory(dev, &mai, NULL, m)); CK(vkBindImageMemory(dev, im, *m, 0)); return im; }
static VkImageView mkview(VkImage im, VkFormat f, int swz) {
    VkImageViewCreateInfo vi = {VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO}; vi.image = im; vi.viewType = VK_IMAGE_VIEW_TYPE_2D; vi.format = f; vi.subresourceRange = SR;
    if (swz) { vi.components.r = vi.components.g = vi.components.b = VK_COMPONENT_SWIZZLE_ZERO; vi.components.a = VK_COMPONENT_SWIZZLE_R; }
    VkImageView v; CK(vkCreateImageView(dev, &vi, NULL, &v)); return v; }
static VkPipeline pipe_r8, pipe_rgba; static VkPipelineLayout pl; static VkDescriptorSet ds; static VkSampler smp;
static void draw(VkImageView v, VkImageLayout lay, VkAttachmentLoadOp load, float clr, VkRect2D sc, float col, int mode, VkPipeline p) {
    VkRenderingAttachmentInfo ra = {VK_STRUCTURE_TYPE_RENDERING_ATTACHMENT_INFO}; ra.imageView = v; ra.imageLayout = lay; ra.loadOp = load; ra.storeOp = VK_ATTACHMENT_STORE_OP_STORE;
    ra.clearValue.color.float32[0] = ra.clearValue.color.float32[1] = ra.clearValue.color.float32[2] = clr; ra.clearValue.color.float32[3] = 1;
    VkRenderingInfo ri = {VK_STRUCTURE_TYPE_RENDERING_INFO}; ri.renderArea.extent.width = W; ri.renderArea.extent.height = W; ri.layerCount = 1; ri.colorAttachmentCount = 1; ri.pColorAttachments = &ra;
    vkCmdBeginRendering(cb, &ri); vkCmdBindPipeline(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, p);
    VkViewport vp = {0, 0, (float)W, (float)W, 0, 1}; vkCmdSetViewport(cb, 0, 1, &vp); vkCmdSetScissor(cb, 0, 1, &sc);
    if (mode) vkCmdBindDescriptorSets(cb, VK_PIPELINE_BIND_POINT_GRAPHICS, pl, 0, 1, &ds, 0, NULL);
    struct { float c[4]; int mode; float size; } pc = {{col, col, col, 1}, mode, (float)W}; vkCmdPushConstants(cb, pl, VK_SHADER_STAGE_FRAGMENT_BIT, 0, 24, &pc);
    if (sc.extent.width) vkCmdDraw(cb, 3, 1, 0, 0);
    vkCmdEndRendering(cb); }
static VkPipeline mkpipe(VkShaderModule vs, VkShaderModule fs, VkFormat f, int blend) {
    VkPipelineColorBlendAttachmentState ba = {0}; ba.colorWriteMask = 0xf;
    if (blend) { ba.blendEnable = VK_TRUE; ba.srcColorBlendFactor = VK_BLEND_FACTOR_SRC_ALPHA; ba.dstColorBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA;
        ba.srcAlphaBlendFactor = VK_BLEND_FACTOR_ONE; ba.dstAlphaBlendFactor = VK_BLEND_FACTOR_ONE_MINUS_SRC_ALPHA; }
    VkPipelineShaderStageCreateInfo st[2] = {{VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO}, {VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO}};
    st[0].stage = VK_SHADER_STAGE_VERTEX_BIT; st[0].module = vs; st[0].pName = "main"; st[1].stage = VK_SHADER_STAGE_FRAGMENT_BIT; st[1].module = fs; st[1].pName = "main";
    VkPipelineVertexInputStateCreateInfo vi = {VK_STRUCTURE_TYPE_PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO};
    VkPipelineInputAssemblyStateCreateInfo ia = {VK_STRUCTURE_TYPE_PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO}; ia.topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST;
    VkPipelineViewportStateCreateInfo vp = {VK_STRUCTURE_TYPE_PIPELINE_VIEWPORT_STATE_CREATE_INFO}; vp.viewportCount = 1; vp.scissorCount = 1;
    VkPipelineRasterizationStateCreateInfo rs = {VK_STRUCTURE_TYPE_PIPELINE_RASTERIZATION_STATE_CREATE_INFO}; rs.lineWidth = 1;
    VkPipelineMultisampleStateCreateInfo ms = {VK_STRUCTURE_TYPE_PIPELINE_MULTISAMPLE_STATE_CREATE_INFO}; ms.rasterizationSamples = 1;
    VkPipelineColorBlendStateCreateInfo cbs = {VK_STRUCTURE_TYPE_PIPELINE_COLOR_BLEND_STATE_CREATE_INFO}; cbs.attachmentCount = 1; cbs.pAttachments = &ba;
    VkDynamicState dyns[2] = {VK_DYNAMIC_STATE_VIEWPORT, VK_DYNAMIC_STATE_SCISSOR};
    VkPipelineDynamicStateCreateInfo dy = {VK_STRUCTURE_TYPE_PIPELINE_DYNAMIC_STATE_CREATE_INFO}; dy.dynamicStateCount = 2; dy.pDynamicStates = dyns;
    VkPipelineRenderingCreateInfo pri = {VK_STRUCTURE_TYPE_PIPELINE_RENDERING_CREATE_INFO}; pri.colorAttachmentCount = 1; pri.pColorAttachmentFormats = &f;
    VkGraphicsPipelineCreateInfo gp = {VK_STRUCTURE_TYPE_GRAPHICS_PIPELINE_CREATE_INFO}; gp.pNext = &pri; gp.stageCount = 2; gp.pStages = st;
    gp.pVertexInputState = &vi; gp.pInputAssemblyState = &ia; gp.pViewportState = &vp; gp.pRasterizationState = &rs; gp.pMultisampleState = &ms;
    gp.pColorBlendState = &cbs; gp.pDynamicState = &dy; gp.layout = pl;
    VkPipeline p; CK(vkCreateGraphicsPipelines(dev, VK_NULL_HANDLE, 1, &gp, NULL, &p)); return p; }
static uint8_t patron(uint32_t x, uint32_t y) { return (uint8_t)(x * 7 + y * 13); }
/* subrectangulos de glifos tal como los copia CS2 (filas compactas de ancho impar) */
static const int RC[][4] = {{0,0,50,12},{50,0,161,12},{0,12,33,14},{0,26,111,18},{211,0,156,12},{111,26,26,15},{501,0,36,10},{33,12,15,14},{429,44,146,12},{167,13,20,10}};
#define NRC (int)(sizeof(RC) / sizeof(RC[0]))
static uint64_t rc_off[NRC];
static int glifo(int r, int x, int y) { return (r * 37 + x * 3 + y * 5 + 1) & 255; }
static int esperado(int me, uint32_t x, uint32_t y) {
    if (me == 0) return x < W / 2 ? 255 : 0;
    if (me == 1) return patron(x, y);
    if (me == 2) return (x < W / 2 && y < W / 2) ? 255 : patron(x, y);
    if (me == 3) return 128;
    for (int r = NRC - 1; r >= 0; r--)
        if ((int)x >= RC[r][0] && (int)x < RC[r][0] + RC[r][2] && (int)y >= RC[r][1] && (int)y < RC[r][1] + RC[r][3]) return glifo(r, x - RC[r][0], y - RC[r][1]);
    return -1; }
#define LASTRE     for (int i = 0; i < lastre; i++) { \
        VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = 32u << 20; bci.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_VERTEX_BUFFER_BIT; \
        VkBuffer b; CK(vkCreateBuffer(dev, &bci, NULL, &b)); VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, b, &mr); \
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size; \
        mai.memoryTypeIndex = mt(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT | (cached ? VK_MEMORY_PROPERTY_HOST_CACHED_BIT : 0)); \
        VkDeviceMemory mm; CK(vkAllocateMemory(dev, &mai, NULL, &mm)); CK(vkBindBufferMemory(dev, b, mm, 0)); \
        void *pp; CK(vkMapMemory(dev, mm, 0, VK_WHOLE_SIZE, 0, &pp)); memset(pp, i, 32u << 20); } \
    if (lastre) printf("lastre: %d x 32 MiB %s mapeados (%d MiB), reservados %s del buffer de subida\n", lastre, cached ? "WB (HOST_CACHED)" : "WC", lastre * 32, antes ? "ANTES" : "despues");
int main(int argc, char **argv) {
    W = argc > 1 ? (uint32_t)atoi(argv[1]) : 1024;
    const int cached = argc > 2 && !strcmp(argv[2], "cached");
    const char *im_env = getenv("ATLAS_IMG");
    if (im_env && !strcmp(im_env, "hv")) img_mem = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT | VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT;
    if (im_env && !strcmp(im_env, "wb")) img_mem = VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_CACHED_BIT;
    HMODULE m = LoadLibraryA("vulkan-1.dll"); if (!m) { puts("FALLO sin vulkan-1.dll"); return 2; }
    PFN_vkGetInstanceProcAddr gi = (PFN_vkGetInstanceProcAddr)GetProcAddress(m, "vkGetInstanceProcAddr");
    VkInstance inst; PFN_vkCreateInstance ci = (PFN_vkCreateInstance)gi(NULL, "vkCreateInstance");
    VkApplicationInfo ai = {VK_STRUCTURE_TYPE_APPLICATION_INFO}; ai.apiVersion = VK_API_VERSION_1_3;
    VkInstanceCreateInfo ici = {VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO}; ici.pApplicationInfo = &ai; CK(ci(&ici, NULL, &inst));
    #define L(n) PFN_##n n = (PFN_##n)gi(inst, #n)
    L(vkEnumeratePhysicalDevices); L(vkGetPhysicalDeviceProperties); L(vkGetPhysicalDeviceQueueFamilyProperties);
    L(vkGetPhysicalDeviceMemoryProperties); L(vkCreateDevice); L(vkGetDeviceProcAddr);
    uint32_t n = 8; VkPhysicalDevice pds[8], pd = VK_NULL_HANDLE; CK(vkEnumeratePhysicalDevices(inst, &n, pds));
    for (uint32_t i = 0; i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pds[i], &p);
        if (!pd && strstr(p.deviceName, "Apple")) { pd = pds[i]; printf("dispositivo: %s  atlas R8 %ux%u uso 0x17\n", p.deviceName, W, W); } }
    if (!pd) { puts("FALLO sin dispositivo Apple"); return 2; }
    vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    uint32_t qn = 8; VkQueueFamilyProperties qf[8]; vkGetPhysicalDeviceQueueFamilyProperties(pd, &qn, qf);
    uint32_t fam = 0; for (uint32_t i = 0; i < qn; i++) if (qf[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { fam = i; break; }
    float pr = 1; VkDeviceQueueCreateInfo qci = {VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO}; qci.queueFamilyIndex = fam; qci.queueCount = 1; qci.pQueuePriorities = &pr;
    VkPhysicalDeviceVulkan13Features f13 = {VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES}; f13.dynamicRendering = VK_TRUE;
    VkDeviceCreateInfo dci = {VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO}; dci.pNext = &f13; dci.queueCreateInfoCount = 1; dci.pQueueCreateInfos = &qci;
    CK(vkCreateDevice(pd, &dci, NULL, &dev));
    #define D(nm) nm = (PFN_##nm)vkGetDeviceProcAddr(dev, #nm)
    D(vkGetDeviceQueue); D(vkCreateBuffer); D(vkGetBufferMemoryRequirements); D(vkAllocateMemory); D(vkBindBufferMemory);
    D(vkMapMemory); D(vkCreateCommandPool); D(vkAllocateCommandBuffers); D(vkBeginCommandBuffer); D(vkEndCommandBuffer);
    D(vkCreateFence); D(vkResetFences); D(vkQueueSubmit); D(vkWaitForFences); D(vkCreateImage); D(vkGetImageMemoryRequirements);
    D(vkBindImageMemory); D(vkCreateImageView); D(vkCreateSampler); D(vkCreateDescriptorSetLayout); D(vkCreatePipelineLayout);
    D(vkCreateShaderModule); D(vkCreateGraphicsPipelines); D(vkCreateDescriptorPool); D(vkAllocateDescriptorSets);
    D(vkUpdateDescriptorSets); D(vkCmdPipelineBarrier); D(vkCmdCopyBufferToImage); D(vkCmdCopyImageToBuffer); D(vkCmdBindPipeline);
    D(vkCmdBindDescriptorSets); D(vkCmdDraw); D(vkResetCommandBuffer); D(vkCmdBeginRendering); D(vkCmdEndRendering);
    D(vkCmdPushConstants); D(vkCmdClearColorImage); D(vkCmdSetViewport); D(vkCmdSetScissor); D(vkDestroyImage); D(vkDestroyImageView); D(vkFreeMemory);
    vkGetDeviceQueue(dev, fam, 0, &q);
    const int lastre = argc > 3 ? atoi(argv[3]) : 0, antes = argc > 4 && !strcmp(argv[4], "antes");
    if (antes) { LASTRE }
    const size_t NB = (size_t)W * W * 4; VkBuffer bu[2]; uint8_t *ptr[2];
    for (int b = 0; b < 2; b++) { VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = NB; bci.usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT;
        CK(vkCreateBuffer(dev, &bci, NULL, &bu[b])); VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, bu[b], &mr);
        VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size;
        mai.memoryTypeIndex = mt(mr.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT | (cached ? VK_MEMORY_PROPERTY_HOST_CACHED_BIT : 0));
        if (b == 0) printf("buffer de subida: tipo %u flags=0x%x\n", mai.memoryTypeIndex, mp.memoryTypes[mai.memoryTypeIndex].propertyFlags);
        VkDeviceMemory mm; CK(vkAllocateMemory(dev, &mai, NULL, &mm)); CK(vkBindBufferMemory(dev, bu[b], mm, 0)); CK(vkMapMemory(dev, mm, 0, NB, 0, (void **)&ptr[b])); }
    for (uint32_t y = 0; y < W; y++) for (uint32_t x = 0; x < W; x++) ptr[0][y * W + x] = patron(x, y);
    { uint64_t o = (uint64_t)W * W; for (int r = 0; r < NRC; r++) { rc_off[r] = o;
        for (int y = 0; y < RC[r][3]; y++) for (int x = 0; x < RC[r][2]; x++) ptr[0][o + y * RC[r][2] + x] = (uint8_t)glifo(r, x, y);
        o += (uint64_t)RC[r][2] * RC[r][3]; o = (o + 15) & ~15ull; } }
    if (!antes) { LASTRE }
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; pci.queueFamilyIndex = fam; pci.flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT;
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cai.commandPool = pool; cai.commandBufferCount = 1; CK(vkAllocateCommandBuffers(dev, &cai, &cb));
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; CK(vkCreateFence(dev, &fci, NULL, &fe));
    VkSamplerCreateInfo sci = {VK_STRUCTURE_TYPE_SAMPLER_CREATE_INFO}; sci.magFilter = sci.minFilter = VK_FILTER_NEAREST; sci.maxLod = 0.25f;
    sci.addressModeU = sci.addressModeV = sci.addressModeW = VK_SAMPLER_ADDRESS_MODE_CLAMP_TO_EDGE; CK(vkCreateSampler(dev, &sci, NULL, &smp));
    VkDescriptorSetLayoutBinding lb = {0, VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1, VK_SHADER_STAGE_FRAGMENT_BIT, NULL};
    VkDescriptorSetLayoutCreateInfo dli = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO}; dli.bindingCount = 1; dli.pBindings = &lb;
    VkDescriptorSetLayout dsl; CK(vkCreateDescriptorSetLayout(dev, &dli, NULL, &dsl));
    VkPushConstantRange pcr = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 24};
    VkPipelineLayoutCreateInfo pli = {VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO}; pli.setLayoutCount = 1; pli.pSetLayouts = &dsl; pli.pushConstantRangeCount = 1; pli.pPushConstantRanges = &pcr;
    CK(vkCreatePipelineLayout(dev, &pli, NULL, &pl));
    VkDescriptorPoolSize ps = {VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER, 1};
    VkDescriptorPoolCreateInfo dpi = {VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO}; dpi.maxSets = 1; dpi.poolSizeCount = 1; dpi.pPoolSizes = &ps;
    VkDescriptorPool dp; CK(vkCreateDescriptorPool(dev, &dpi, NULL, &dp));
    VkDescriptorSetAllocateInfo dai = {VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO}; dai.descriptorPool = dp; dai.descriptorSetCount = 1; dai.pSetLayouts = &dsl;
    CK(vkAllocateDescriptorSets(dev, &dai, &ds));
    VkShaderModule vs, fs; { VkShaderModuleCreateInfo smi = {VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO}; smi.codeSize = sizeof(vspv); smi.pCode = vspv; CK(vkCreateShaderModule(dev, &smi, NULL, &vs));
        smi.codeSize = sizeof(fspv); smi.pCode = fspv; CK(vkCreateShaderModule(dev, &smi, NULL, &fs)); }
    pipe_r8 = mkpipe(vs, fs, VK_FORMAT_R8_UNORM, 0); pipe_rgba = mkpipe(vs, fs, VK_FORMAT_R8G8B8A8_UNORM, 1);
    const VkImageUsageFlags U17 = VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT;
    const char *metodo[] = {"render (CLEAR 0 + quad R=1 en x<W/2)", "copia buffer->imagen (patron)", "copia + render LOAD (cuadrante R=1)", "ClearColorImage 0.5", "copias parciales tipo CS2 (10 glifos)"};
    int fallos = 0;
    for (int general = 0; general < 2; general++) for (int me = 0; me < 5; me++) {
        VkDeviceMemory am, tm; VkImage at = mkimg(VK_FORMAT_R8_UNORM, U17, &am); VkImageView atv = mkview(at, VK_FORMAT_R8_UNORM, 0), ats = mkview(at, VK_FORMAT_R8_UNORM, 1);
        VkImage tg = mkimg(VK_FORMAT_R8G8B8A8_UNORM, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_SRC_BIT, &tm); VkImageView tgv = mkview(tg, VK_FORMAT_R8G8B8A8_UNORM, 0);
        VkImageLayout LCA = general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, LTD = general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        VkImageLayout LRO = general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL, LTS = general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL;
        const VkPipelineStageFlags CAO = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT, TR = VK_PIPELINE_STAGE_TRANSFER_BIT, FS = VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT;
        const VkAccessFlags CAW = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_COLOR_ATTACHMENT_READ_BIT, TW = VK_ACCESS_TRANSFER_WRITE_BIT, SRd = VK_ACCESS_SHADER_READ_BIT;
        VkBufferImageCopy bic = {0}; bic.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; bic.imageSubresource.layerCount = 1; bic.imageExtent.width = W; bic.imageExtent.height = W; bic.imageExtent.depth = 1;
        VkRect2D full = {{0, 0}, {W, W}}, mitad = {{0, 0}, {W / 2, W}}, cuarto = {{0, 0}, {W / 2, W / 2}};
        { VkDescriptorImageInfo d0 = {smp, ats, general ? VK_IMAGE_LAYOUT_GENERAL : VK_IMAGE_LAYOUT_SHADER_READ_ONLY_OPTIMAL};
          VkWriteDescriptorSet w0 = {VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET}; w0.dstSet = ds; w0.descriptorCount = 1;
          w0.descriptorType = VK_DESCRIPTOR_TYPE_COMBINED_IMAGE_SAMPLER; w0.pImageInfo = &d0; vkUpdateDescriptorSets(dev, 1, &w0, 0, NULL); }
        begin();
        VkImageLayout cur;
        if (me == 4) { /* como CS2: UNDEFINED -> SHADER_READ_ONLY sin limpiar; luego por glifo RO->DST, copia parcial, DST->RO */
            barrier(at, VK_IMAGE_LAYOUT_UNDEFINED, LRO, 0, SRd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, FS);
            for (int r = 0; r < NRC; r++) {
                barrier(at, LRO, LTD, SRd, TW, FS, TR);
                VkBufferImageCopy g = {0}; g.bufferOffset = rc_off[r]; g.imageSubresource.aspectMask = VK_IMAGE_ASPECT_COLOR_BIT; g.imageSubresource.layerCount = 1;
                g.imageOffset.x = RC[r][0]; g.imageOffset.y = RC[r][1]; g.imageExtent.width = RC[r][2]; g.imageExtent.height = RC[r][3]; g.imageExtent.depth = 1;
                vkCmdCopyBufferToImage(cb, bu[0], at, LTD, 1, &g);
                barrier(at, LTD, LRO, TW, SRd, TR, FS); }
            cur = LRO; }
        else if (me == 0) { barrier(at, VK_IMAGE_LAYOUT_UNDEFINED, LCA, 0, CAW, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, CAO);
            draw(atv, LCA, VK_ATTACHMENT_LOAD_OP_CLEAR, 0, mitad, 1, 0, pipe_r8); cur = LCA; }
        else { barrier(at, VK_IMAGE_LAYOUT_UNDEFINED, LTD, 0, TW, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, TR);
            if (me == 3) { VkClearColorValue cv = {{.5f, .5f, .5f, 1}}; vkCmdClearColorImage(cb, at, LTD, &cv, 1, &SR); }
            else vkCmdCopyBufferToImage(cb, bu[0], at, LTD, 1, &bic);
            cur = LTD;
            if (me == 2) { barrier(at, LTD, LCA, TW, CAW, TR, CAO); draw(atv, LCA, VK_ATTACHMENT_LOAD_OP_LOAD, 0, cuarto, 1, 0, pipe_r8); cur = LCA; } }
        /* muestrear el atlas como alfa de un quad blanco sobre RGBA8 negro */
        if (cur != LRO || general == 0 && me != 4) barrier(at, cur, LRO, cur == LCA ? CAW : TW, SRd, cur == LCA ? CAO : TR, FS);
        barrier(tg, VK_IMAGE_LAYOUT_UNDEFINED, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, 0, CAW, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, CAO);
        draw(tgv, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_ATTACHMENT_LOAD_OP_CLEAR, 0, full, 1, 1, pipe_rgba);
        barrier(tg, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, CAW, VK_ACCESS_TRANSFER_READ_BIT, CAO, TR);
        barrier(at, LRO, LTS, SRd, VK_ACCESS_TRANSFER_READ_BIT, FS, TR);
        memset(ptr[1], 0xEE, NB);
        VkBufferImageCopy b2 = bic; b2.bufferOffset = 0; vkCmdCopyImageToBuffer(cb, tg, VK_IMAGE_LAYOUT_TRANSFER_SRC_OPTIMAL, bu[1], 1, &b2);
        submit();
        /* (b) texto */
        unsigned mb = 0; int bx = -1, by = -1; uint8_t got[4] = {0}, exp0 = 0;
        for (uint32_t y = 0; y < W; y++) for (uint32_t x = 0; x < W; x++) {
            int ee = esperado(me, x, y); if (ee < 0) continue; uint8_t e = (uint8_t)ee;
            const uint8_t *p = ptr[1] + ((size_t)y * W + x) * 4;
            if (abs(p[0] - e) > 2 || abs(p[1] - e) > 2 || abs(p[2] - e) > 2 || abs(p[3] - 255) > 2) { if (!mb) { bx = x; by = y; memcpy(got, p, 4); exp0 = e; } mb++; } }
        /* (a) contenido del atlas */
        begin(); memset(ptr[1], 0xEE, NB); vkCmdCopyImageToBuffer(cb, at, LTS, bu[1], 1, &bic); submit();
        unsigned ma = 0; int ax = -1, ay = -1; uint8_t ag = 0, ae = 0;
        for (uint32_t y = 0; y < W; y++) for (uint32_t x = 0; x < W; x++) {
            int ee = esperado(me, x, y); if (ee < 0) continue; uint8_t e = (uint8_t)ee;
            uint8_t g = ptr[1][(size_t)y * W + x]; if (abs(g - e) > 1) { if (!ma) { ax = x; ay = y; ag = g; ae = e; } ma++; } }
        printf("%-8s %-40s atlas: %s", general ? "GENERAL" : "OPTIMAL", metodo[me], ma ? "MAL" : "ok ");
        if (ma) printf(" (%u px; (%d,%d)=%u esperado %u)", ma, ax, ay, ag, ae);
        printf(" | texto: %s", mb ? "MAL" : "ok");
        if (mb) printf(" (%u px; (%d,%d)=%u,%u,%u,%u esperado %u,%u,%u,255)", mb, bx, by, got[0], got[1], got[2], got[3], exp0, exp0, exp0);
        printf("\n"); if (ma || mb) fallos++;
        vkDestroyImageView(dev, atv, NULL); vkDestroyImageView(dev, ats, NULL); vkDestroyImageView(dev, tgv, NULL);
        vkDestroyImage(dev, at, NULL); vkDestroyImage(dev, tg, NULL); vkFreeMemory(dev, am, NULL); vkFreeMemory(dev, tm, NULL);
    }
    puts(fallos ? "RESULTADO FALLO" : "RESULTADO OK");
    return fallos ? 4 : 0;
}
