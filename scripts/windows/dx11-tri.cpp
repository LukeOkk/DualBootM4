// Real 3D draw on the GPU via D3D11: VS+PS triangle with per-vertex colour, depth-free, read back and check.
#include <windows.h>
#include <dxgi1_2.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>
#define CK(x) do { HRESULT _h = (x); if (FAILED(_h)) { printf("FALLO %s hr=0x%08lX\n", #x, (unsigned long)_h); return 2; } } while (0)
typedef HRESULT (WINAPI *PFN_COMPILE)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO *, ID3DInclude *, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob **, ID3DBlob **);
static const char *src =
 "struct V { float4 p : SV_Position; float4 c : COLOR; };\n"
 "V vs(uint id : SV_VertexID) { V o; float2 t[3] = { float2(-1,-1), float2(-1,3), float2(3,-1) };\n"
 "  o.p = float4(t[id], 0.5, 1); o.c = float4(0.2, 0.6, 0.9, 1); return o; }\n"
 "float4 ps(V i) : SV_Target { return i.c * float4(1, 1, 1, 1) + float4(0.05, 0, -0.1, 0); }\n";
int main() {
    HMODULE dc = LoadLibraryA("d3dcompiler_47.dll"); PFN_COMPILE comp = dc ? (PFN_COMPILE)GetProcAddress(dc, "D3DCompile") : nullptr;
    if (!comp) { puts("FALLO sin d3dcompiler_47"); return 2; }
    ID3DBlob *vsb = nullptr, *psb = nullptr, *err = nullptr;
    CK(comp(src, strlen(src), "t", nullptr, nullptr, "vs", "vs_5_0", 0, 0, &vsb, &err));
    CK(comp(src, strlen(src), "t", nullptr, nullptr, "ps", "ps_5_0", 0, 0, &psb, &err));
    IDXGIFactory1 *f = nullptr; CK(CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void **)&f));
    IDXGIAdapter1 *ad = nullptr, *a = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) {
        DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d);
        if (!ad && wcsstr(d.Description, L"Apple")) { ad = a; wprintf(L"adaptador: %ls\n", d.Description); } else a->Release();
    }
    if (!ad) { puts("FALLO sin adaptador Apple"); return 2; }
    D3D_FEATURE_LEVEL want[] = {D3D_FEATURE_LEVEL_11_1, D3D_FEATURE_LEVEL_11_0};
    ID3D11Device *dev = nullptr; ID3D11DeviceContext *ctx = nullptr; D3D_FEATURE_LEVEL fl = (D3D_FEATURE_LEVEL)0;
    CK(D3D11CreateDevice(ad, D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, want, 2, D3D11_SDK_VERSION, &dev, &fl, &ctx));
    printf("D3D11 FL=0x%x\n", (unsigned)fl);
    D3D11_TEXTURE2D_DESC td = {}; td.Width = 256; td.Height = 256; td.MipLevels = 1; td.ArraySize = 1;
    td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT; td.BindFlags = D3D11_BIND_RENDER_TARGET;
    ID3D11Texture2D *rt = nullptr; CK(dev->CreateTexture2D(&td, nullptr, &rt));
    td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
    ID3D11Texture2D *st = nullptr; CK(dev->CreateTexture2D(&td, nullptr, &st));
    ID3D11RenderTargetView *rtv = nullptr; CK(dev->CreateRenderTargetView(rt, nullptr, &rtv));
    ID3D11VertexShader *vs = nullptr; CK(dev->CreateVertexShader(vsb->GetBufferPointer(), vsb->GetBufferSize(), nullptr, &vs));
    ID3D11PixelShader *ps = nullptr; CK(dev->CreatePixelShader(psb->GetBufferPointer(), psb->GetBufferSize(), nullptr, &ps));
    const float black[4] = {0, 0, 0, 1};
    LARGE_INTEGER fq, t0, t1; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t0);
    const int frames = 200;
    for (int n = 0; n < frames; n++) {
        ctx->ClearRenderTargetView(rtv, black);
        ctx->OMSetRenderTargets(1, &rtv, nullptr);
        D3D11_VIEWPORT vp = {0, 0, 256, 256, 0, 1}; ctx->RSSetViewports(1, &vp);
        ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ctx->VSSetShader(vs, nullptr, 0); ctx->PSSetShader(ps, nullptr, 0);
        ctx->Draw(3, 0);
    }
    ctx->CopyResource(st, rt);
    D3D11_MAPPED_SUBRESOURCE m = {}; CK(ctx->Map(st, 0, D3D11_MAP_READ, 0, &m));
    QueryPerformanceCounter(&t1);
    double ms = (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart;
    printf("%d frames en %.1f ms (%.0f fps) removed=0x%08lX\n", frames, ms, frames * 1000.0 / ms, (unsigned long)dev->GetDeviceRemovedReason());
    unsigned bad = 0; unsigned char *p = (unsigned char *)m.pData;
    for (UINT y = 0; y < 256; y++) for (UINT x = 0; x < 256; x++) {
        unsigned char *px = p + y * m.RowPitch + x * 4;
        if (abs(px[0] - 64) > 2 || abs(px[1] - 153) > 2 || abs(px[2] - 204) > 2 || px[3] != 255) bad++;
    }
    printf("pixel0=%02x %02x %02x %02x malos=%u de 65536\n", p[0], p[1], p[2], p[3], bad);
    puts(bad == 0 ? "RESULTADO OK: la GPU Apple M4 dibujó con shaders (D3D11 Draw)" : "RESULTADO FALLO: píxeles incorrectos");
    return bad == 0 ? 0 : 4;
}
