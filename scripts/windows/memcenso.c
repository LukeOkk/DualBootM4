// memcenso: censo de la memoria virtual de un proceso (por tipo y por tamaño de reserva). Uso: memcenso <pid>
#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <stdlib.h>
typedef struct { SIZE_T reserva; unsigned n; SIZE_T commit; SIZE_T resid; } G;
static G g[4096]; static unsigned ng;
static int cmp(const void *a, const void *b) { SIZE_T x = ((const G *)a)->commit, y = ((const G *)b)->commit; return x < y ? 1 : x > y ? -1 : 0; }
int main(int argc, char **argv) {
    DWORD pid = argc > 1 ? (DWORD)atoi(argv[1]) : 0;
    HANDLE h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, FALSE, pid);
    if (!h) { printf("FALLO OpenProcess %lu\n", GetLastError()); return 1; }
    MEMORY_BASIC_INFORMATION mi; unsigned char *p = 0;
    SIZE_T priv = 0, privRW = 0, privRX = 0, mapped = 0, image = 0, reservado = 0;
    void *base = 0; SIZE_T tam = 0, com = 0, res = 0, privRes = 0; DWORD tipo = 0;
    static PSAPI_WORKING_SET_EX_INFORMATION ws[8192];
    while (VirtualQueryEx(h, p, &mi, sizeof(mi)) == sizeof(mi)) {
        if (mi.AllocationBase != base) {
            if (base && tipo == MEM_PRIVATE && com) { unsigned i; for (i = 0; i < ng; i++) if (g[i].reserva == tam) break;
                if (i == ng && ng < 4096) { g[ng].reserva = tam; g[ng].n = 0; g[ng].commit = 0; g[ng].resid = 0; ng++; }
                if (i < 4096) { g[i].n++; g[i].commit += com; g[i].resid += res; } }
            base = mi.AllocationBase; tam = 0; com = 0; res = 0; tipo = 0;
        }
        if (mi.State != MEM_FREE) { tam += mi.RegionSize; tipo = mi.Type; }
        if (mi.State == MEM_COMMIT) {
            if (mi.Type == MEM_PRIVATE) { priv += mi.RegionSize; com += mi.RegionSize;
                for (SIZE_T o = 0; o < mi.RegionSize; ) { unsigned k = 0; for (; k < 8192 && o < mi.RegionSize; k++, o += 4096) ws[k].VirtualAddress = (unsigned char *)mi.BaseAddress + o;
                    if (QueryWorkingSetEx(h, ws, k * sizeof(ws[0]))) for (unsigned j = 0; j < k; j++) if (ws[j].VirtualAttributes.Valid) { res += 4096; privRes += 4096; } }
                if (mi.Protect & (PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY)) privRX += mi.RegionSize; else privRW += mi.RegionSize; }
            else if (mi.Type == MEM_MAPPED) mapped += mi.RegionSize; else image += mi.RegionSize;
        } else if (mi.State == MEM_RESERVE) reservado += mi.RegionSize;
        p = (unsigned char *)mi.BaseAddress + mi.RegionSize;
        if ((ULONG_PTR)p < (ULONG_PTR)mi.BaseAddress) break;
    }
    PROCESS_MEMORY_COUNTERS_EX pc; pc.cb = sizeof(pc); GetProcessMemoryInfo(h, (PROCESS_MEMORY_COUNTERS *)&pc, sizeof(pc));
    printf("privado residente %zu MiB | privado comprometido %zu MiB (datos %zu, ejecutable %zu) | mapeado %zu | imagenes %zu | solo reservado %zu | working set %zu | private usage %zu\n",
           privRes >> 20, priv >> 20, privRW >> 20, privRX >> 20, mapped >> 20, image >> 20, reservado >> 20, (SIZE_T)pc.WorkingSetSize >> 20, (SIZE_T)pc.PrivateUsage >> 20);
    qsort(g, ng, sizeof(g[0]), cmp);
    for (unsigned i = 0; i < ng && i < 22; i++) printf("  reservas de %9.2f MiB: %5u, comprometido %6zu MiB, residente %6zu MiB\n", g[i].reserva / 1048576.0, g[i].n, g[i].commit >> 20, g[i].resid >> 20);
    return 0;
}
