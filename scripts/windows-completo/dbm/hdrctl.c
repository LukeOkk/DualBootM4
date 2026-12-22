/* hdrctl [on|off]: estado de color avanzado (HDR) de cada pantalla activa y, opcionalmente, lo cambia. */
#include <windows.h>
#include <stdio.h>
#include <string.h>
int main(int argc, char **argv)
{
   UINT32 np = 0, nm = 0;
   if (GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, &np, &nm) != ERROR_SUCCESS) { printf("sin rutas\n"); return 1; }
   DISPLAYCONFIG_PATH_INFO *p = calloc(np, sizeof(*p)); DISPLAYCONFIG_MODE_INFO *m = calloc(nm, sizeof(*m));
   if (QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, &np, p, &nm, m, NULL) != ERROR_SUCCESS) { printf("QueryDisplayConfig fallo\n"); return 1; }
   for (UINT32 i = 0; i < np; i++) {
      DISPLAYCONFIG_TARGET_DEVICE_NAME n; memset(&n, 0, sizeof(n));
      n.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_TARGET_NAME; n.header.size = sizeof(n);
      n.header.adapterId = p[i].targetInfo.adapterId; n.header.id = p[i].targetInfo.id;
      DisplayConfigGetDeviceInfo(&n.header);
      if (argc > 1) {
         DISPLAYCONFIG_SET_ADVANCED_COLOR_STATE s; memset(&s, 0, sizeof(s));
         s.header.type = DISPLAYCONFIG_DEVICE_INFO_SET_ADVANCED_COLOR_STATE; s.header.size = sizeof(s);
         s.header.adapterId = p[i].targetInfo.adapterId; s.header.id = p[i].targetInfo.id;
         s.enableAdvancedColor = strcmp(argv[1], "on") == 0;
         printf("  cambio a %s -> %ld\n", argv[1], (long)DisplayConfigSetDeviceInfo(&s.header));
         Sleep(4000);
      }
      DISPLAYCONFIG_GET_ADVANCED_COLOR_INFO a; memset(&a, 0, sizeof(a));
      a.header.type = DISPLAYCONFIG_DEVICE_INFO_GET_ADVANCED_COLOR_INFO; a.header.size = sizeof(a);
      a.header.adapterId = p[i].targetInfo.adapterId; a.header.id = p[i].targetInfo.id;
      LONG r = DisplayConfigGetDeviceInfo(&a.header);
      printf("%ls | salida=%u | r=%ld soportado=%u activo=%u forzado-off=%u bits=%u codificacion=%u\n", n.monitorFriendlyDeviceName,
             (unsigned)n.outputTechnology, (long)r, a.advancedColorSupported, a.advancedColorEnabled, a.advancedColorForceDisabled,
             (unsigned)a.bitsPerColorChannel, (unsigned)a.colorEncoding);
   }
   return 0;
}
