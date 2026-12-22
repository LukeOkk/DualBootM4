/* Minimal mman-win32 compatible shim (x86_64 build of the Aurora UMDs). */
#include <windows.h>
#include <errno.h>
#include <io.h>
#include <stdint.h>
#include "sys/mman.h"

static DWORD page_prot(int prot)
{
   if (prot == PROT_NONE) return PAGE_NOACCESS;
   if (prot & PROT_EXEC) return (prot & PROT_WRITE) ? PAGE_EXECUTE_READWRITE : PAGE_EXECUTE_READ;
   return (prot & PROT_WRITE) ? PAGE_READWRITE : PAGE_READONLY;
}
static DWORD file_access(int prot)
{
   DWORD a = 0;
   if (prot == PROT_NONE) return 0;
   if (prot & PROT_READ) a |= FILE_MAP_READ;
   if (prot & PROT_WRITE) a |= FILE_MAP_WRITE;
   if (prot & PROT_EXEC) a |= FILE_MAP_EXECUTE;
   return a;
}
void *mmap(void *addr, size_t len, int prot, int flags, int fildes, OffsetType off)
{
   (void)addr;
   if (len == 0 || prot == PROT_EXEC || (flags & MAP_FIXED)) { errno = EINVAL; return MAP_FAILED; }
   HANDLE h = INVALID_HANDLE_VALUE;
   if (!(flags & MAP_ANONYMOUS)) {
      h = (HANDLE)_get_osfhandle(fildes);
      if (h == INVALID_HANDLE_VALUE) { errno = EBADF; return MAP_FAILED; }
   }
   uint64_t max = (uint64_t)off + len;
   HANDLE m = CreateFileMappingW(h, NULL, page_prot(prot), (DWORD)(max >> 32), (DWORD)max, NULL);
   if (!m) { errno = EPERM; return MAP_FAILED; }
   void *p = MapViewOfFile(m, file_access(prot), (DWORD)((uint64_t)off >> 32), (DWORD)off, len);
   CloseHandle(m);
   if (!p) { errno = EPERM; return MAP_FAILED; }
   return p;
}
int munmap(void *addr, size_t len) { (void)len; if (UnmapViewOfFile(addr)) return 0; errno = EPERM; return -1; }
int _mprotect(void *addr, size_t len, int prot) { DWORD o; if (VirtualProtect(addr, len, page_prot(prot), &o)) return 0; errno = EPERM; return -1; }
int msync(void *addr, size_t len, int flags) { (void)flags; if (FlushViewOfFile(addr, len)) return 0; errno = EPERM; return -1; }
int mlock(const void *addr, size_t len) { if (VirtualLock((LPVOID)addr, len)) return 0; errno = EPERM; return -1; }
int munlock(const void *addr, size_t len) { if (VirtualUnlock((LPVOID)addr, len)) return 0; errno = EPERM; return -1; }
