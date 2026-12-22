/* SPDX-License-Identifier: MIT */

#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "util/disk_cache.h"

#define CHECK(expr) do {                                      \
   if (!(expr)) {                                             \
      fprintf(stderr, "Line %d: %s failed\n", __LINE__, #expr); \
      return 1;                                               \
   }                                                          \
} while (0)

static bool
matches(struct disk_cache *cache, const cache_key key, const void *expected,
        size_t len)
{
   size_t size;
   void *data = disk_cache_get(cache, key, &size);
   bool ok = data && size == len && !memcmp(data, expected, len);
   free(data);
   return ok;
}

int
main(void)
{
   WCHAR temp[MAX_PATH], base[MAX_PATH], root[MAX_PATH], path[MAX_PATH];
   DWORD len = GetTempPathW(MAX_PATH, temp);
   CHECK(len && len < MAX_PATH - 140);
   swprintf(base, MAX_PATH, L"%lsmesa-\u00f1-%lu-%llu", temp,
            GetCurrentProcessId(), (unsigned long long)GetTickCount64());
   CHECK(CreateDirectoryW(base, NULL));
   swprintf(root, MAX_PATH, L"%ls\\mesa_shader_cache", base);
   CHECK(SetEnvironmentVariableW(L"LOCALAPPDATA", base));
   SetEnvironmentVariableW(L"MESA_SHADER_CACHE_DIR", NULL);
   CHECK(SetEnvironmentVariableW(L"MESA_SHADER_CACHE_MAX_SIZE", L"1K"));
   CHECK(SetEnvironmentVariableW(L"MESA_DISK_CACHE_MULTI_FILE", L"1"));
   CHECK(SetEnvironmentVariableW(L"MESA_GLSL_DISABLE_IO_OPT", L"0"));
   CHECK(SetEnvironmentVariableW(L"MESA_SHADER_CACHE_DISABLE", L"true"));
   CHECK(!disk_cache_create("gpu", "id", 0));
   CHECK(GetFileAttributesW(root) == INVALID_FILE_ATTRIBUTES);

   CHECK(SetEnvironmentVariableW(L"MESA_SHADER_CACHE_DISABLE", L"false"));
   struct disk_cache *cache = disk_cache_create("gpu", "id", 0);
   CHECK(cache);
   cache_key a, b;
   disk_cache_compute_key(cache, "a", 1, a);
   disk_cache_compute_key(cache, "b", 1, b);
   unsigned char data[960] = { 42 };
   disk_cache_put(cache, a, data, sizeof(data), NULL);
   CHECK(matches(cache, a, data, sizeof(data)));
   disk_cache_destroy(cache);

   /* Reopen via the override, with an unusable fallback. */
   CHECK(SetEnvironmentVariableW(L"MESA_SHADER_CACHE_DIR", root));
   CHECK(SetEnvironmentVariableW(L"LOCALAPPDATA", NULL));
   cache = disk_cache_create("gpu", "id", 0);
   CHECK(cache && matches(cache, a, data, sizeof(data)));
   CHECK(!disk_cache_has_key(cache, a));
   struct disk_cache *other = disk_cache_create("gpu", "other", 0);
   CHECK(other && !disk_cache_get(other, a, NULL));
   disk_cache_destroy(other);

   /* A corrupt payload must miss and be replaceable. */
   char hex[BLAKE3_HEX_LEN];
   _mesa_blake3_format(hex, a);
   swprintf(path, MAX_PATH, L"%ls\\%02x\\%hs.bin", root, (unsigned)a[0], hex + 2);
   HANDLE file = CreateFileW(path, GENERIC_WRITE, 0, NULL, OPEN_EXISTING, 0, NULL);
   CHECK(file != INVALID_HANDLE_VALUE);
   DWORD written;
   CHECK(SetFilePointer(file, -1, NULL, FILE_END) != INVALID_SET_FILE_POINTER);
   CHECK(WriteFile(file, "!", 1, &written, NULL) && written == 1);
   CloseHandle(file);
   size_t size = 1;
   CHECK(!disk_cache_get(cache, a, &size) && !size);
   disk_cache_put(cache, a, data, 16, NULL);
   disk_cache_wait_for_idle(cache);
   disk_cache_put_key(cache, a);
   CHECK(disk_cache_has_key(cache, a) && matches(cache, a, data, 16));

   /* The new entry fits alone. Its header and payload leave less room
    * than either the old entry or the key-only marker needs. */
   disk_cache_put(cache, b, data, sizeof(data), NULL);
   disk_cache_wait_for_idle(cache);
   CHECK(matches(cache, b, data, sizeof(data)));
   CHECK(!disk_cache_get(cache, a, NULL) && !disk_cache_has_key(cache, a));
   disk_cache_remove(cache, b);
   CHECK(!disk_cache_get(cache, b, NULL));
   disk_cache_destroy(cache);

   for (unsigned i = 0; i < 256; i++) {
      swprintf(path, MAX_PATH, L"%ls\\%02x", root, i);
      RemoveDirectoryW(path);
   }
   swprintf(path, MAX_PATH, L"%ls\\mesa_cache_size.v1", root);
   CHECK(DeleteFileW(path));
   CHECK(RemoveDirectoryW(root));
   CHECK(RemoveDirectoryW(base));
   return 0;
}
