/* Solo lleva la versión: dxgkrnl lee de aquí la «versión del driver de usuario» (KMTQAITYPE_UMD_DRIVER_VERSION). */
#include <windows.h>
BOOL WINAPI DllMain(HINSTANCE h, DWORD r, LPVOID p) { (void)h; (void)r; (void)p; return TRUE; }
