// Lee contadores de sombras del KMD (agxw_paging_diagnostics) dos veces y da el ritmo de copia.
#include <windows.h>
#include <dxgi1_2.h>
#include <cstdio>
#include <cstring>
#include <cwchar>
#include <cstdlib>
struct KOA { LUID AdapterLuid; UINT hAdapter; }; struct KQA { UINT hAdapter; UINT Type; void *p; UINT n; }; struct KCA { UINT hAdapter; };
typedef LONG (APIENTRY *PFOA)(KOA *); typedef LONG (APIENTRY *PFQA)(KQA *); typedef LONG (APIENTRY *PFCA)(KCA *);
static unsigned char pd[14496];
static bool leer(LUID l, unsigned *u, unsigned long long *cin, unsigned long long *cout) {
    HMODULE g = LoadLibraryW(L"gdi32.dll"); PFOA oa = (PFOA)GetProcAddress(g, "D3DKMTOpenAdapterFromLuid"); PFQA qa = (PFQA)GetProcAddress(g, "D3DKMTQueryAdapterInfo"); PFCA ca = (PFCA)GetProcAddress(g, "D3DKMTCloseAdapter");
    KOA o = {}; o.AdapterLuid = l; if (oa(&o)) return false; memset(pd, 0, sizeof(pd)); KQA q = {o.hAdapter, 0, pd, sizeof(pd)}; LONG st = qa(&q); KCA c = {o.hAdapter}; ca(&c);
    memcpy(u, pd + 5760, 16); memcpy(cin, pd + 5776, 8); memcpy(cout, pd + 5784, 8); return st == 0;
}
int main(int argc, char **argv) {
    int seg = argc > 1 ? atoi(argv[1]) : 10;
    IDXGIFactory1 *f = nullptr; CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void **)&f); IDXGIAdapter1 *a = nullptr; LUID l = {}; bool ok = false;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) { DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d); unsigned u[4]; unsigned long long ci, co; if (wcsstr(d.Description, L"Apple") && leer(d.AdapterLuid, u, &ci, &co) && (u[0] || ci)) { l = d.AdapterLuid; ok = true; } a->Release(); if (ok) break; }
    if (!ok) { puts("sin adaptador Apple con datos"); return 2; }
    unsigned u0[4], u1[4]; unsigned long long i0, o0, i1, o1; leer(l, u0, &i0, &o0); Sleep(seg * 1000); leer(l, u1, &i1, &o1);
    printf("allocs=%u sombras_ligadas=%u paginas (%.0f MiB) sucias=%u fallos=%u | copia_in=%.1f MiB/s copia_out=%.1f MiB/s (total in=%.1f GiB)\n", u1[0], u1[1], u1[1] * 16384.0 / 1048576.0, u1[2], u1[3], (i1 - i0) / 1048576.0 / seg, (o1 - o0) / 1048576.0 / seg, i1 / 1073741824.0);
    return 0;
}
