// Prueba de swapchain D3D11 en el adaptador Apple (render-only): obliga a DXGI a crear recursos cross-adapter.
// Lee contadores del KMD (agxw_paging_diagnostics) antes y después.
#include <cstdint>
#include <windows.h>
#include "hdmi-flip.h"
#include <d3d11.h>
typedef UINT D3DKMT_HANDLE;
struct KOA { LUID AdapterLuid; D3DKMT_HANDLE hAdapter; };
struct KQA { D3DKMT_HANDLE hAdapter; UINT Type; void *pPrivateDriverData; UINT PrivateDriverDataSize; };
struct KCA { D3DKMT_HANDLE hAdapter; };
typedef LONG (APIENTRY *PFOA)(KOA *); typedef LONG (APIENTRY *PFQA)(KQA *); typedef LONG (APIENTRY *PFCA)(KCA *);
#include <cstdio>
#include <cwchar>
#include <cstring>
#include <cstdlib>
static FILE *o;
#define P(...) do { fprintf(o, __VA_ARGS__); fflush(o); } while (0)
static LUID g_luid;
static void diag(const char *tag) {
    HMODULE g = LoadLibraryW(L"gdi32.dll");
    PFOA pOA = (PFOA)GetProcAddress(g, "D3DKMTOpenAdapterFromLuid"); PFQA pQA = (PFQA)GetProcAddress(g, "D3DKMTQueryAdapterInfo"); PFCA pCA = (PFCA)GetProcAddress(g, "D3DKMTCloseAdapter");
    KOA oa = {}; oa.AdapterLuid = g_luid;
    if (!pOA || pOA(&oa)) { P("%s: OpenAdapterFromLuid falló\n", tag); return; }
    static unsigned char pd[14496]; memset(pd, 0, sizeof(pd));
    KQA q = {}; q.hAdapter = oa.hAdapter; q.Type = 0 /* KMTQAITYPE_UMDRIVERPRIVATE */;
    q.pPrivateDriverData = pd; q.PrivateDriverDataSize = sizeof(pd);
    LONG st = pQA(&q);
    unsigned u[4]; memcpy(u, pd + 7872, 16); unsigned fl, er, allocs; memcpy(&fl, pd + 7924, 4); memcpy(&er, pd + 8068, 4); memcpy(&allocs, pd + 5760, 4);
    P("%s: st=0x%lx allocs=%u fallos_create=%u etapa=%u status=0x%08x tam=%u ultimas_flags=0x%x entry=0x%x\n", tag, (unsigned long)st, allocs, u[0], u[1], u[2], u[3], fl, er);
    KCA ca = {}; ca.hAdapter = oa.hAdapter; pCA(&ca);
}
static LRESULT CALLBACK wp(HWND h, UINT m, WPARAM w, LPARAM l) { return DefWindowProcW(h, m, w, l); }
int main(int argc, char **argv) {
    o = fopen(argc > 1 ? argv[1] : "dx11-swap.txt", "w"); if (!o) o = stdout;
    IDXGIFactory2 *f = nullptr; HRESULT hr = CreateDXGIFactory1(__uuidof(IDXGIFactory2), (void **)&f);
    if (FAILED(hr)) { P("FALLO factory 0x%08lx\n", hr); return 2; }
    IDXGIAdapter1 *ad = nullptr, *a = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) {
        DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d);
        P("adaptador %u: %ls flags=0x%x\n", i, d.Description, d.Flags);
        if (!ad && wcsstr(d.Description, L"Apple")) { ad = a; g_luid = d.AdapterLuid; } else a->Release();
    }
    if (!ad) { P("FALLO sin adaptador Apple\n"); return 2; }
    diag("antes");
    D3D_FEATURE_LEVEL want[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
    ID3D11Device *dev = nullptr; ID3D11DeviceContext *ctx = nullptr; D3D_FEATURE_LEVEL fl;
    hr = D3D11CreateDevice(ad, D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, want, 2, D3D11_SDK_VERSION, &dev, &fl, &ctx);
    P("D3D11CreateDevice hr=0x%08lx fl=0x%x\n", hr, fl); if (FAILED(hr)) return 2;
    SetProcessDPIAware();
    DEVMODEW dm={}; dm.dmSize=sizeof(dm);
    if(EnumDisplaySettingsW(nullptr,ENUM_CURRENT_SETTINGS,&dm))
        P("Windows desktop %lux%lu %lu Hz %lu bpp\n",dm.dmPelsWidth,dm.dmPelsHeight,dm.dmDisplayFrequency,dm.dmBitsPerPel);
    WNDCLASSW wc = {}; wc.lpfnWndProc = wp; wc.hInstance = GetModuleHandleW(nullptr); wc.lpszClassName = L"dbmswap"; RegisterClassW(&wc);
    HWND w = CreateWindowW(L"dbmswap", L"dx11-swap", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 50, 50, (argc > 4 ? atoi(argv[4]) : 1280) + 16, (argc > 5 ? atoi(argv[5]) : 720) + 39, nullptr, nullptr, wc.hInstance, nullptr);
    P("ventana %p\n", (void *)w);
    const DXGI_SWAP_EFFECT efs[] = {DXGI_SWAP_EFFECT_FLIP_DISCARD, DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL, DXGI_SWAP_EFFECT_DISCARD};
    const char *nom[] = {"FLIP_DISCARD", "FLIP_SEQUENTIAL", "DISCARD(blt)"};
    int okn = 0;
    int segs = argc > 2 ? atoi(argv[2]) : 2;      // segundos presentando por swapchain
    int mask = argc > 3 ? atoi(argv[3]) : 7;      // bit0 FLIP_DISCARD, bit1 FLIP_SEQUENTIAL, bit2 DISCARD(blt)
    int total = segs * 60;
    int SW = argc > 4 ? atoi(argv[4]) : 1280, SH = argc > 5 ? atoi(argv[5]) : 720;
    if (!w || SW<=64 || SW>8192 || SH<128 || SH>8192 || mask<1 || mask>7 || total<=0) return 5;
    RECT bounds={0,0,SW,SH};
    AdjustWindowRect(&bounds,WS_OVERLAPPEDWINDOW,FALSE);
    SetWindowPos(w,HWND_TOP,0,0,bounds.right-bounds.left,bounds.bottom-bounds.top,SWP_NOMOVE);
    P("tamano %dx%d: exacto=%d bytes, %s multiplo de 64K\n", SW, SH, ((SW * 4 + 127) & ~127) * ((SH + 3) & ~3),
      ((((SW * 4 + 127) & ~127) * ((SH + 3) & ~3)) & 0xffff) ? "NO" : "SI");
    for (int e = 0; e < 3; e++) {
        if (!(mask & (1 << e))) continue;
        DXGI_SWAP_CHAIN_DESC1 sd = {}; sd.Width = SW; sd.Height = SH;
        sd.Format = e == 2 ? DXGI_FORMAT_B8G8R8A8_UNORM : DXGI_FORMAT_R8G8B8A8_UNORM; sd.SampleDesc.Count = 1;
        sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; sd.BufferCount = e == 2 ? 1 : 2; sd.SwapEffect = efs[e];
        if (e != 2 && FAILED(PrepareM4Flip(sd))) continue;
        IDXGISwapChain1 *sc = nullptr;
        hr = f->CreateSwapChainForHwnd(dev, w, &sd, nullptr, nullptr, &sc);
        P("[%s] CreateSwapChainForHwnd hr=0x%08lx removed=0x%08lx\n", nom[e], hr, (unsigned long)dev->GetDeviceRemovedReason());
        diag(nom[e]);
        if (FAILED(hr)) continue;
        if (e != 2) {
            hr = SetM4VisibleArea(sc, SW, SH);
            P("Buffer %ux%u source %dx%d hr=%08lx\n",sd.Width,sd.Height,SW,SH,hr);
            if (FAILED(hr)) { sc->Release(); continue; }
        }
        ID3D11Texture2D *bb = nullptr; ID3D11RenderTargetView *rtv = nullptr;
        hr = sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&bb);
        if (SUCCEEDED(hr)) hr = dev->CreateRenderTargetView(bb, nullptr, &rtv);
        P("[%s] backbuffer/RTV hr=0x%08lx\n", nom[e], hr);
        HRESULT ph = S_OK; int n = 0;
        ID3D11Texture2D *half = nullptr; ID3D11RenderTargetView *hrtv = nullptr;
        for (; rtv && n < total; n++) {
            MSG m; while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&m);
            // Patron verificable por captura: fondo #4080BF fijo y una franja vertical que avanza (color #FFD700).
            float c[4] = {0.25f, 0.5f, 0.75f, 1.0f};
            ctx->ClearRenderTargetView(rtv, c);
            D3D11_TEXTURE2D_DESC td = {}; td.Width = 64; td.Height = SH; td.MipLevels = 1; td.ArraySize = 1; td.Format = sd.Format;
            td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_RENDER_TARGET;
            if (!half) { dev->CreateTexture2D(&td, nullptr, &half); if (half) dev->CreateRenderTargetView(half, nullptr, &hrtv); }
            if (hrtv) { float g[4] = {1.0f, 0.843f, 0.0f, 1.0f}; ctx->ClearRenderTargetView(hrtv, g);
                D3D11_BOX b = {0, 0, 0, 64, (UINT)SH, 1}; ctx->CopySubresourceRegion(bb, 0, (n * 8) % (SW - 64), 0, 0, half, 0, &b); }
            ph = sc->Present(1, 0); if (FAILED(ph)) break;
        }
        if (hrtv) hrtv->Release(); if (half) half->Release();
        P("[%s] Present x%d ultimo=0x%08lx removed=0x%08lx\n", nom[e], n, ph, (unsigned long)dev->GetDeviceRemovedReason());
        if (ph == S_OK && n == total && dev->GetDeviceRemovedReason()==S_OK) {
            Sleep(150);
            HDC dc=GetDC(w);
            COLORREF pixel=GetPixel(dc,90,90);
            ReleaseDC(w,dc);
            P("Desktop RGB %d %d %d\n",GetRValue(pixel),GetGValue(pixel),GetBValue(pixel));
            if (pixel == RGB(64,128,191)) okn++;
        }
        if (rtv) rtv->Release(); if (bb) bb->Release(); ctx->ClearState(); ctx->Flush(); sc->Release();
        if (FAILED(dev->GetDeviceRemovedReason())) break;
    }
    diag("despues");
    int required=(mask&1)+((mask>>1)&1)+((mask>>2)&1);
    P("RESULTADO %d/%d\n",okn,required);
    return okn==required?0:4;
}
