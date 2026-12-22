// vmscan <pid>: memoria comprometida de un proceso por tipo de región.
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    DWORD pid = argc > 1 ? (DWORD)atoi(argv[1]) : GetCurrentProcessId();
    HANDLE h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, FALSE, pid);
    if (!h) { printf("OpenProcess err=%lu\n", GetLastError()); return 1; }
    unsigned long long priv = 0, privw = 0, mapf = 0, mapp = 0, img = 0, nmapp = 0, big[8] = {0}, bigs[8] = {0};
    unsigned char *a = 0; MEMORY_BASIC_INFORMATION m; WCHAR name[512];
    while (VirtualQueryEx(h, a, &m, sizeof(m)) == sizeof(m)) {
        if (m.State == MEM_COMMIT) {
            if (m.Type == MEM_PRIVATE) { priv += m.RegionSize; if (m.Protect & (PAGE_READWRITE | PAGE_EXECUTE_READWRITE)) privw += m.RegionSize; }
            else if (m.Type == MEM_IMAGE) img += m.RegionSize;
            else if (m.Type == MEM_MAPPED) {
                if (GetMappedFileNameW(h, m.BaseAddress, name, 512)) mapf += m.RegionSize;
                else { mapp += m.RegionSize; nmapp++;
                    for (int i = 0; i < 8; i++) if (m.RegionSize > bigs[i]) { for (int j = 7; j > i; j--) { bigs[j] = bigs[j-1]; big[j] = big[j-1]; } bigs[i] = m.RegionSize; big[i] = (unsigned long long)m.BaseAddress; break; } }
            }
        }
        unsigned char *n = (unsigned char *)m.BaseAddress + m.RegionSize;
        if (n <= a) break; a = n;
    }
    PROCESS_MEMORY_COUNTERS_EX pm = {sizeof(pm)}; GetProcessMemoryInfo(h, (PROCESS_MEMORY_COUNTERS *)&pm, sizeof(pm));
    printf("pid=%lu PrivateUsage=%llu MB | MEM_PRIVATE commit=%llu MB (rw %llu) | MAPPED pagefile=%llu MB en %llu regiones | MAPPED archivo=%llu MB | IMAGE=%llu MB\n",
           pid, (unsigned long long)pm.PrivateUsage >> 20, priv >> 20, privw >> 20, mapp >> 20, nmapp, mapf >> 20, img >> 20);
    for (int i = 0; i < 8 && bigs[i]; i++) printf("   seccion pagefile %d: %llu KB\n", i, bigs[i] >> 10);
    return 0;
}
