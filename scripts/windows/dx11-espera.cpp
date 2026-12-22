// dx11-espera: swapchain flip con objeto de espera de latencia (como hacen los motores modernos).
// Uso: dx11-espera salida.txt segundos intervalo(0|1) usar_espera(0|1) ancho alto
// Mide cuadros/s, tiempo medio de espera, esperas agotadas y si avanzan las estadísticas de presentación.
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_4.h>
#include <stdio.h>
#include <dwmapi.h>
static FILE *out;
#define P(...) do { fprintf(out, __VA_ARGS__); fflush(out); } while (0)
static LRESULT CALLBACK wp(HWND h, UINT m, WPARAM w, LPARAM l) { return DefWindowProcW(h, m, w, l); }
int main(int argc, char **argv)
{
    out = fopen(argc > 1 ? argv[1] : "dx11-espera.txt", "w"); if (!out) return 1;
    int segs = argc > 2 ? atoi(argv[2]) : 6, sync = argc > 3 ? atoi(argv[3]) : 0, usar = argc > 4 ? atoi(argv[4]) : 1;
    int SW = argc > 5 ? atoi(argv[5]) : 1280, SH = argc > 6 ? atoi(argv[6]) : 960;
    IDXGIFactory2 *f = nullptr; HRESULT hr = CreateDXGIFactory1(__uuidof(IDXGIFactory2), (void **)&f); if (FAILED(hr)) return 2;
    IDXGIAdapter1 *ad = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &ad) == S_OK; i++) { DXGI_ADAPTER_DESC1 d; ad->GetDesc1(&d); if (wcsstr(d.Description, L"Apple")) break; ad->Release(); ad = nullptr; }
    if (!ad) { P("FALLO sin adaptador Apple\n"); return 3; }
    ID3D11Device *dev = nullptr; ID3D11DeviceContext *ctx = nullptr; D3D_FEATURE_LEVEL fl;
    hr = D3D11CreateDevice(ad, D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION, &dev, &fl, &ctx);
    if (FAILED(hr)) { P("FALLO D3D11CreateDevice 0x%08lx\n", hr); return 4; }
    WNDCLASSW wc = {}; wc.lpfnWndProc = wp; wc.hInstance = GetModuleHandleW(nullptr); wc.lpszClassName = L"dbmespera"; RegisterClassW(&wc);
    HWND w = CreateWindowW(L"dbmespera", L"dx11-espera", WS_OVERLAPPEDWINDOW | WS_VISIBLE, 60, 60, SW + 16, SH + 39, nullptr, nullptr, wc.hInstance, nullptr);
    DXGI_SWAP_CHAIN_DESC1 sd = {}; sd.Width = SW; sd.Height = SH; sd.Format = DXGI_FORMAT_R8G8B8A8_UNORM; sd.SampleDesc.Count = 1;
    sd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT; sd.BufferCount = 2; sd.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD;
    sd.Flags = usar ? DXGI_SWAP_CHAIN_FLAG_FRAME_LATENCY_WAITABLE_OBJECT : 0;
    IDXGISwapChain1 *sc = nullptr; hr = f->CreateSwapChainForHwnd(dev, w, &sd, nullptr, nullptr, &sc);
    P("CreateSwapChainForHwnd hr=0x%08lx (%dx%d, intervalo %d, espera %d)\n", hr, SW, SH, sync, usar); if (FAILED(hr)) return 5;
    HANDLE h = nullptr; IDXGISwapChain2 *sc2 = nullptr;
    if (usar && SUCCEEDED(sc->QueryInterface(__uuidof(IDXGISwapChain2), (void **)&sc2))) { sc2->SetMaximumFrameLatency(1); h = sc2->GetFrameLatencyWaitableObject(); }
    P("objeto de espera=%p\n", (void *)h);
    ID3D11Texture2D *bb = nullptr; ID3D11RenderTargetView *rtv = nullptr;
    sc->GetBuffer(0, __uuidof(ID3D11Texture2D), (void **)&bb); dev->CreateRenderTargetView(bb, nullptr, &rtv);
    LARGE_INTEGER q, t0, a, b; QueryPerformanceFrequency(&q); QueryPerformanceCounter(&t0);
    long n = 0, agotadas = 0; double espera = 0, pres = 0; HRESULT ph = S_OK;
    DXGI_FRAME_STATISTICS s0 = {}, s1 = {}; HRESULT hs0 = sc->GetFrameStatistics(&s0);
    for (;;) {
        MSG m; while (PeekMessageW(&m, nullptr, 0, 0, PM_REMOVE)) DispatchMessageW(&m);
        QueryPerformanceCounter(&a);
        if ((double)(a.QuadPart - t0.QuadPart) / q.QuadPart >= segs) break;
        if (h) { DWORD r = WaitForSingleObjectEx(h, 100, TRUE); if (r != WAIT_OBJECT_0) agotadas++; }
        QueryPerformanceCounter(&b); espera += (double)(b.QuadPart - a.QuadPart) / q.QuadPart;
        float c[4] = {(n % 120) / 120.0f, 0.5f, 0.75f, 1.0f}; ctx->ClearRenderTargetView(rtv, c);
        ph = sc->Present(sync, 0); if (FAILED(ph)) break;
        QueryPerformanceCounter(&a); pres += (double)(a.QuadPart - b.QuadPart) / q.QuadPart; n++;
    }
    QueryPerformanceCounter(&a); double dt = (double)(a.QuadPart - t0.QuadPart) / q.QuadPart;
    HRESULT hs1 = sc->GetFrameStatistics(&s1);
    P("cuadros=%ld en %.1f s -> %.1f fps | espera media %.1f ms, agotadas %ld | Present medio %.1f ms | ultimo=0x%08lx removed=0x%08lx\n",
      n, dt, n / dt, n ? espera * 1000 / n : 0, agotadas, n ? pres * 1000 / n : 0, ph, (unsigned long)dev->GetDeviceRemovedReason());
    P("estadisticas: hr %08lx/%08lx PresentCount %u->%u PresentRefreshCount %u->%u SyncRefreshCount %u->%u\n", hs0, hs1,
      s0.PresentCount, s1.PresentCount, s0.PresentRefreshCount, s1.PresentRefreshCount, s0.SyncRefreshCount, s1.SyncRefreshCount);
    // Otras fuentes de "evento de presentación" que usan los motores
    IDXGIOutput *o = nullptr; hr = sc->GetContainingOutput(&o);
    P("GetContainingOutput hr=0x%08lx\n", hr);
    if (o) {
        DXGI_OUTPUT_DESC od; o->GetDesc(&od); P("  salida %ls adjunta=%d\n", od.DeviceName, (int)od.AttachedToDesktop);
        QueryPerformanceCounter(&a); HRESULT hv = S_OK; int k = 0;
        for (; k < 30; k++) { hv = o->WaitForVBlank(); if (FAILED(hv)) break; }
        QueryPerformanceCounter(&b);
        P("  WaitForVBlank x%d: hr=0x%08lx, %.2f ms por llamada\n", k, hv, (double)(b.QuadPart - a.QuadPart) * 1000 / q.QuadPart / (k ? k : 1));
    }
    QueryPerformanceCounter(&a); HRESULT hd = S_OK; for (int k = 0; k < 30; k++) hd = DwmFlush(); QueryPerformanceCounter(&b);
    P("DwmFlush x30: hr=0x%08lx, %.2f ms por llamada\n", hd, (double)(b.QuadPart - a.QuadPart) * 1000 / q.QuadPart / 30);
    DWM_TIMING_INFO ti = {}; ti.cbSize = sizeof(ti); HRESULT ht = DwmGetCompositionTimingInfo(nullptr, &ti);
    unsigned long long v0 = ti.qpcVBlank, f0 = ti.cRefresh; Sleep(500); ti.cbSize = sizeof(ti); DwmGetCompositionTimingInfo(nullptr, &ti);
    P("DwmGetCompositionTimingInfo hr=0x%08lx refresco=%u/%u periodo=%llu qpcVBlank avanza=%d cRefresh %llu->%llu\n", ht,
      ti.rateRefresh.uiNumerator, ti.rateRefresh.uiDenominator, (unsigned long long)ti.qpcRefreshPeriod, (int)(ti.qpcVBlank != v0), f0, (unsigned long long)ti.cRefresh);
    DXGI_FRAME_STATISTICS s2 = {}; HRESULT hs2 = sc->GetFrameStatistics(&s2);
    P("GetFrameStatistics final hr=0x%08lx SyncQPCTime=%lld SyncGPUTime=%lld\n", hs2, (long long)s2.SyncQPCTime.QuadPart, (long long)s2.SyncGPUTime.QuadPart);
    return 0;
}
