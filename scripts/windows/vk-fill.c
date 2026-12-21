// Prueba de ejecución real en la GPU por Vulkan: vkCmdFillBuffer + lectura.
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
    D(vkMapMemory); D(vkCreateCommandPool); D(vkAllocateCommandBuffers); D(vkBeginCommandBuffer); D(vkCmdFillBuffer);
    D(vkEndCommandBuffer); D(vkCreateFence); D(vkQueueSubmit); D(vkWaitForFences); D(vkInvalidateMappedMemoryRanges);
    VkQueue q; vkGetDeviceQueue(dev, fam, 0, &q);
    const VkDeviceSize SZ = 65536;
    VkBufferCreateInfo bci = {VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO}; bci.size = SZ; bci.usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT;
    VkBuffer buf; CK(vkCreateBuffer(dev, &bci, NULL, &buf));
    VkMemoryRequirements mr; vkGetBufferMemoryRequirements(dev, buf, &mr);
    VkPhysicalDeviceMemoryProperties mp; vkGetPhysicalDeviceMemoryProperties(pd, &mp);
    uint32_t mt = UINT32_MAX; for (uint32_t i = 0; i < mp.memoryTypeCount; i++)
        if ((mr.memoryTypeBits & (1u << i)) && (mp.memoryTypes[i].propertyFlags & (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) == (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) { mt = i; break; }
    VkMemoryAllocateInfo mai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO}; mai.allocationSize = mr.size; mai.memoryTypeIndex = mt;
    VkDeviceMemory mem; CK(vkAllocateMemory(dev, &mai, NULL, &mem)); CK(vkBindBufferMemory(dev, buf, mem, 0));
    uint32_t *p; CK(vkMapMemory(dev, mem, 0, SZ, 0, (void **)&p)); memset(p, 0xA5, SZ);
    VkCommandPoolCreateInfo pci = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO}; pci.queueFamilyIndex = fam;
    VkCommandPool pool; CK(vkCreateCommandPool(dev, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO}; cai.commandPool = pool; cai.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY; cai.commandBufferCount = 1;
    VkCommandBuffer cb; CK(vkAllocateCommandBuffers(dev, &cai, &cb));
    VkCommandBufferBeginInfo cbi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO}; CK(vkBeginCommandBuffer(cb, &cbi));
    vkCmdFillBuffer(cb, buf, 0, SZ, 0xC0FFEE42u); CK(vkEndCommandBuffer(cb));
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO}; VkFence fe; CK(vkCreateFence(dev, &fci, NULL, &fe));
    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO}; si.commandBufferCount = 1; si.pCommandBuffers = &cb;
    LARGE_INTEGER fq, t0, t1; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t0);
    VkResult r = vkQueueSubmit(q, 1, &si, fe); printf("submit r=%d\n", r);
    if (r != VK_SUCCESS) { puts("RESULTADO FALLO: envío rechazado"); return 3; }
    r = vkWaitForFences(dev, 1, &fe, VK_TRUE, 10000000000ull); QueryPerformanceCounter(&t1);
    printf("espera r=%d t=%.3f ms\n", r, (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart);
    if (r != VK_SUCCESS) { puts("RESULTADO FALLO: la GPU no completó"); return 3; }
    VkMappedMemoryRange rg = {VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE}; rg.memory = mem; rg.size = VK_WHOLE_SIZE; vkInvalidateMappedMemoryRanges(dev, 1, &rg);
    unsigned bad = 0; for (unsigned i = 0; i < SZ / 4; i++) if (p[i] != 0xC0FFEE42u) bad++;
    printf("p[0]=%08x p[last]=%08x malos=%u de %u\n", p[0], p[SZ / 4 - 1], bad, (unsigned)(SZ / 4));
    puts(bad == 0 ? "RESULTADO OK: la GPU Apple M4 ejecutó FillBuffer" : "RESULTADO FALLO: datos incorrectos");
    return bad == 0 ? 0 : 4;
}
