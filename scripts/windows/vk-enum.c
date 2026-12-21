/* vk-enum: crea una instancia con VK_EXT_debug_utils y muestra por qué falla la enumeración. */
#include <stdio.h>
#include <string.h>
#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <windows.h>
static VKAPI_ATTR VkBool32 VKAPI_CALL cb(VkDebugUtilsMessageSeverityFlagBitsEXT s, VkDebugUtilsMessageTypeFlagsEXT t,
                                         const VkDebugUtilsMessengerCallbackDataEXT *d, void *u)
{ (void)s; (void)t; (void)u; printf("MSG: %s\n", d->pMessage); fflush(stdout); return VK_FALSE; }
int main(void)
{
   VkDebugUtilsMessengerCreateInfoEXT m = { VK_STRUCTURE_TYPE_DEBUG_UTILS_MESSENGER_CREATE_INFO_EXT };
   m.messageSeverity = 0x1111; m.messageType = 0x7; m.pfnUserCallback = cb;
   const char *ext[] = { "VK_EXT_debug_utils" };
   VkApplicationInfo ai = { VK_STRUCTURE_TYPE_APPLICATION_INFO }; ai.apiVersion = VK_API_VERSION_1_3;
   VkInstanceCreateInfo ci = { VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO };
   ci.pNext = &m; ci.pApplicationInfo = &ai; ci.enabledExtensionCount = 1; ci.ppEnabledExtensionNames = ext;
   HMODULE L = LoadLibraryA("vulkan-1.dll"); if (!L) { printf("sin vulkan-1.dll\n"); return 1; }
   PFN_vkGetInstanceProcAddr vkGetInstanceProcAddr = (PFN_vkGetInstanceProcAddr)(void *)GetProcAddress(L, "vkGetInstanceProcAddr");
   PFN_vkCreateInstance vkCreateInstance = (PFN_vkCreateInstance)vkGetInstanceProcAddr(NULL, "vkCreateInstance");
   VkInstance inst; VkResult r = vkCreateInstance(&ci, NULL, &inst);
   printf("vkCreateInstance r=%d\n", (int)r); if (r) return 1;
   VkDebugUtilsMessengerEXT h = 0;
   PFN_vkCreateDebugUtilsMessengerEXT mk = (PFN_vkCreateDebugUtilsMessengerEXT)vkGetInstanceProcAddr(inst, "vkCreateDebugUtilsMessengerEXT");
   if (mk) mk(inst, &m, NULL, &h);
   PFN_vkEnumeratePhysicalDevices vkEnumeratePhysicalDevices = (PFN_vkEnumeratePhysicalDevices)vkGetInstanceProcAddr(inst, "vkEnumeratePhysicalDevices");
   PFN_vkGetPhysicalDeviceProperties vkGetPhysicalDeviceProperties = (PFN_vkGetPhysicalDeviceProperties)vkGetInstanceProcAddr(inst, "vkGetPhysicalDeviceProperties");
   uint32_t n = 8; VkPhysicalDevice pd[8];
   r = vkEnumeratePhysicalDevices(inst, &n, pd);
   printf("vkEnumeratePhysicalDevices r=%d n=%u\n", (int)r, r ? 0u : n);
   for (uint32_t i = 0; !r && i < n; i++) { VkPhysicalDeviceProperties p; vkGetPhysicalDeviceProperties(pd[i], &p); printf("  %s\n", p.deviceName); }
   return r != 0;
}
