/* adaptadores: lo que dxgkrnl dice de cada adaptador (LUID, tipo, versiones). */
#include <windows.h>
#include <stdio.h>
typedef struct { UINT32 hAdapter; LUID Luid; UINT32 NumOfSources; INT32 Precise; } AINFO;
typedef struct { UINT32 Num; AINFO *p; } ENUM2;
typedef struct { UINT32 hAdapter; UINT32 Type; void *p; UINT32 Size; } QAI;
typedef struct { UINT32 hAdapter; } CLOSEA;
typedef LONG (WINAPI *F_ENUM)(ENUM2 *); typedef LONG (WINAPI *F_QAI)(QAI *); typedef LONG (WINAPI *F_CLOSE)(CLOSEA *);
static F_QAI q;
static LONG Q(UINT32 h, UINT32 type, void *buf, UINT32 size) { QAI a = { h, type, buf, size }; return q(&a); }
int main(void)
{
   HMODULE g = LoadLibraryA("gdi32.dll");
   F_ENUM e = (F_ENUM)(void *)GetProcAddress(g, "D3DKMTEnumAdapters2"); q = (F_QAI)(void *)GetProcAddress(g, "D3DKMTQueryAdapterInfo");
   F_CLOSE c = (F_CLOSE)(void *)GetProcAddress(g, "D3DKMTCloseAdapter");
   ENUM2 en = { 0, NULL }; e(&en); AINFO *a = calloc(en.Num, sizeof(*a)); en.p = a; if (e(&en) < 0) { printf("enum fallo\n"); return 1; }
   for (UINT32 i = 0; i < en.Num; i++) {
      UINT32 type = 0; LONG st = Q(a[i].hAdapter, 15, &type, sizeof(type));
      struct { WCHAR Adapter[260], Bios[260], Dac[260], Chip[260]; } reg; memset(&reg, 0, sizeof(reg)); Q(a[i].hAdapter, 8, &reg, sizeof(reg));
      UINT32 model = 0; LONG sm = Q(a[i].hAdapter, 13, &model, sizeof(model));          /* KMTQAITYPE_DRIVERVERSION */
      LARGE_INTEGER umd; umd.QuadPart = 0; LONG su = Q(a[i].hAdapter, 14, &umd, sizeof(umd)); /* KMTQAITYPE_UMD_DRIVER_VERSION */
      UINT32 mp[2] = { 0, 0 }; LONG sp = Q(a[i].hAdapter, 6, mp, sizeof(mp));            /* KMTQAITYPE_MODELPARAMS */
      UINT8 caps[64]; memset(caps, 0, sizeof(caps)); LONG sc = Q(a[i].hAdapter, 28, caps, 8); /* KMTQAITYPE_WDDM_2_0_CAPS? (informativo) */
      printf("%08lx:%08lx fuentes=%u tipo=0x%04x(st=%lx)%s%s%s%s%s%s%s | %ls | kmd-modelo=%u(st=%lx) umd-ver=%llx(st=%lx) modelparams=%u/%u(st=%lx)\n",
             (unsigned long)a[i].Luid.HighPart, (unsigned long)a[i].Luid.LowPart, a[i].NumOfSources, type, (unsigned long)st,
             (type & 1) ? " render" : "", (type & 2) ? " display" : "", (type & 4) ? " SOFT" : "", (type & 8) ? " post" : "",
             (type & 0x40) ? " IDD" : "", (type & 0x800) ? " COMPUTE-ONLY" : "", (type & 0x1000) ? " prototype" : "",
             reg.Adapter, model, (unsigned long)sm, (unsigned long long)umd.QuadPart, (unsigned long)su, mp[0], mp[1], (unsigned long)sp);
      CLOSEA ca = { a[i].hAdapter }; c(&ca);
   }
   return 0;
}
