// Prueba de ejecución real en la GPU por D3D11: ClearRenderTargetView + CopyResource a staging + lectura.
#include <windows.h>
#include <dxgi1_2.h>
#include <d3d11.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>
#define CK(x) do { HRESULT _h = (x); if (FAILED(_h)) { printf("FALLO %s hr=0x%08lX\n", #x, (unsigned long)_h); return 2; } } while (0)
int main() {
    IDXGIFactory1 *f = nullptr; CK(CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void **)&f));
    IDXGIAdapter1 *ad = nullptr, *a = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) {
        DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d);
        if (!ad && wcsstr(d.Description, L"Apple")) { ad = a; wprintf(L"adaptador: %ls\n", d.Description); } else a->Release();
    }
    if (!ad) { puts("FALLO sin adaptador Apple"); return 2; }
    D3D_FEATURE_LEVEL want[] = {D3D_FEATURE_LEVEL_12_1, D3D_FEATURE_LEVEL_12_0, D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0, D3D_FEATURE_LEVEL_10_1, D3D_FEATURE_LEVEL_10_0};
    ID3D11Device *dev = nullptr; ID3D11DeviceContext *ctx = nullptr; D3D_FEATURE_LEVEL fl = (D3D_FEATURE_LEVEL)0;
    CK(D3D11CreateDevice(ad, D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, want, 6, D3D11_SDK_VERSION, &dev, &fl, &ctx));
    printf("D3D11 FL=0x%x\n", (unsigned)fl);
    D3D11_TEXTURE2D_DESC td = {}; td.Width = 64; td.Height = 64; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_RENDER_TARGET;
    ID3D11Texture2D *rt = nullptr; CK(dev->CreateTexture2D(&td, nullptr, &rt));
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    ID3D11Texture2D *st = nullptr; CK(dev->CreateTexture2D(&td, nullptr, &st));
    ID3D11RenderTargetView *rtv = nullptr; CK(dev->CreateRenderTargetView(rt, nullptr, &rtv));
    const float col[4] = {0.25f, 0.5f, 0.75f, 1.0f};
    ctx->ClearRenderTargetView(rtv, col);
    ctx->CopyResource(st, rt);
    LARGE_INTEGER fq, t0, t1; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t0);
    D3D11_MAPPED_SUBRESOURCE m = {}; CK(ctx->Map(st, 0, D3D11_MAP_READ, 0, &m));
    QueryPerformanceCounter(&t1);
    printf("map t=%.3f ms removed=0x%08lX\n", (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart, (unsigned long)dev->GetDeviceRemovedReason());
    unsigned bad = 0; unsigned char *p = (unsigned char *)m.pData;
    for (UINT y = 0; y < 64; y++) for (UINT x = 0; x < 64; x++) {
        unsigned char *px = p + y * m.RowPitch + x * 4;
        if (abs(px[0] - 64) > 1 || abs(px[1] - 128) > 1 || abs(px[2] - 191) > 1 || px[3] != 255) bad++;
    }
    printf("pixel0=%02x %02x %02x %02x malos=%u de 4096\n", p[0], p[1], p[2], p[3], bad);
    puts(bad == 0 ? "RESULTADO OK: la GPU Apple M4 ejecutó Clear+Copy (D3D11)" : "RESULTADO FALLO: píxeles incorrectos");
    return bad == 0 ? 0 : 4;
}
