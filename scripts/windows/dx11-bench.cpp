// Banco D3D11: N dibujos por cuadro, cada uno con su buffer de constantes (Map DISCARD), sobre un RT fuera de pantalla.
// Uso: dx11-bench [dibujos=500] [cuadros=60] [modo: 0=sin cbuffer, 1=Map DISCARD, 2=UpdateSubresource] [tex=0|1]
#include <windows.h>
#include <dxgi1_2.h>
#include <d3d11.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>
#include <cstring>
#define CK(x) do { HRESULT _h = (x); if (FAILED(_h)) { printf("FALLO %s hr=0x%08lX\n", #x, (unsigned long)_h); return 2; } } while (0)
typedef HRESULT (WINAPI *PFN_COMPILE)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO *, ID3DInclude *, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob **, ID3DBlob **);
static const char *src =
 "cbuffer C : register(b0) { float4 off; float4 col; };\n"
 "Texture2D t : register(t0); SamplerState s : register(s0);\n"
 "struct V { float4 p : SV_Position; float2 uv : TEXCOORD; };\n"
 "V vs(uint id : SV_VertexID) { V o; float2 t2[3] = { float2(-0.05,-0.05), float2(-0.05,0.05), float2(0.05,-0.05) };\n"
 "  o.p = float4(t2[id] + off.xy, 0.5, 1); o.uv = t2[id] * 10 + 0.5; return o; }\n"
 "float4 ps(V i) : SV_Target { return col + t.Sample(s, i.uv) * off.z; }\n";
int main(int argc, char **argv) {
    int N = argc > 1 ? atoi(argv[1]) : 500, F = argc > 2 ? atoi(argv[2]) : 60, modo = argc > 3 ? atoi(argv[3]) : 1, tex = argc > 4 ? atoi(argv[4]) : 0;
    HMODULE dc = LoadLibraryA("d3dcompiler_47.dll"); PFN_COMPILE comp = dc ? (PFN_COMPILE)GetProcAddress(dc, "D3DCompile") : nullptr; if (!comp) { puts("sin d3dcompiler"); return 2; }
    ID3DBlob *vsb = nullptr, *psb = nullptr, *err = nullptr;
    CK(comp(src, strlen(src), "t", nullptr, nullptr, "vs", "vs_5_0", 0, 0, &vsb, &err)); CK(comp(src, strlen(src), "t", nullptr, nullptr, "ps", "ps_5_0", 0, 0, &psb, &err));
    IDXGIFactory1 *f = nullptr; CK(CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void **)&f)); IDXGIAdapter1 *ad = nullptr, *a = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) { DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d); if (!ad && wcsstr(d.Description, L"Apple")) ad = a; else a->Release(); }
    if (!ad) { puts("sin adaptador Apple"); return 2; }
    D3D_FEATURE_LEVEL want[] = {D3D_FEATURE_LEVEL_11_0}, fl; ID3D11Device *dev = nullptr; ID3D11DeviceContext *ctx = nullptr;
    CK(D3D11CreateDevice(ad, D3D_DRIVER_TYPE_UNKNOWN, nullptr, 0, want, 1, D3D11_SDK_VERSION, &dev, &fl, &ctx));
    D3D11_TEXTURE2D_DESC td = {}; td.Width = 1280; td.Height = 960; td.MipLevels = 1; td.ArraySize = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1; td.BindFlags = D3D11_BIND_RENDER_TARGET;
    ID3D11Texture2D *rt = nullptr; CK(dev->CreateTexture2D(&td, nullptr, &rt)); ID3D11RenderTargetView *rtv = nullptr; CK(dev->CreateRenderTargetView(rt, nullptr, &rtv));
    td.Width = td.Height = 64; td.BindFlags = D3D11_BIND_SHADER_RESOURCE; static unsigned px[64 * 64]; for (int i = 0; i < 4096; i++) px[i] = 0xff000000u | (i * 2654435761u);
    D3D11_SUBRESOURCE_DATA sd = {px, 256, 0}; ID3D11Texture2D *tx = nullptr; CK(dev->CreateTexture2D(&td, &sd, &tx)); ID3D11ShaderResourceView *srv = nullptr; CK(dev->CreateShaderResourceView(tx, nullptr, &srv));
    D3D11_SAMPLER_DESC smd = {}; smd.Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR; smd.AddressU = smd.AddressV = smd.AddressW = D3D11_TEXTURE_ADDRESS_WRAP; smd.MaxLOD = 1000; ID3D11SamplerState *smp = nullptr; CK(dev->CreateSamplerState(&smd, &smp));
    ID3D11VertexShader *vs = nullptr; CK(dev->CreateVertexShader(vsb->GetBufferPointer(), vsb->GetBufferSize(), nullptr, &vs)); ID3D11PixelShader *ps = nullptr; CK(dev->CreatePixelShader(psb->GetBufferPointer(), psb->GetBufferSize(), nullptr, &ps));
    D3D11_BUFFER_DESC bd = {}; bd.ByteWidth = 32; bd.BindFlags = D3D11_BIND_CONSTANT_BUFFER; bd.Usage = modo == 1 ? D3D11_USAGE_DYNAMIC : D3D11_USAGE_DEFAULT; bd.CPUAccessFlags = modo == 1 ? D3D11_CPU_ACCESS_WRITE : 0;
    ID3D11Buffer *cb = nullptr; CK(dev->CreateBuffer(&bd, nullptr, &cb));
    D3D11_VIEWPORT vp = {0, 0, 1280, 960, 0, 1}; ctx->RSSetViewports(1, &vp); ctx->OMSetRenderTargets(1, &rtv, nullptr); ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
    ctx->VSSetShader(vs, nullptr, 0); ctx->PSSetShader(ps, nullptr, 0); ctx->VSSetConstantBuffers(0, 1, &cb); ctx->PSSetConstantBuffers(0, 1, &cb); ctx->PSSetShaderResources(0, 1, &srv); ctx->PSSetSamplers(0, 1, &smp);
    D3D11_QUERY_DESC qd = {D3D11_QUERY_EVENT, 0}; ID3D11Query *q = nullptr; CK(dev->CreateQuery(&qd, &q));
    LARGE_INTEGER fq, t0, t1, tc; QueryPerformanceFrequency(&fq); double cpu = 0;
    for (int fr = -5; fr < F; fr++) {
        if (fr == 0) QueryPerformanceCounter(&t0);
        LARGE_INTEGER a0; QueryPerformanceCounter(&a0);
        const float c[4] = {0, 0, 0, 1}; ctx->ClearRenderTargetView(rtv, c);
        for (int i = 0; i < N; i++) {
            float v[8] = {((i * 37) % 200) / 100.0f - 1.0f, ((i * 91 + fr) % 200) / 100.0f - 1.0f, tex ? 0.5f : 0.0f, 0, (i & 7) / 8.0f, 0.5f, 0.2f, 1};
            if (modo == 1) { D3D11_MAPPED_SUBRESOURCE m; if (SUCCEEDED(ctx->Map(cb, 0, D3D11_MAP_WRITE_DISCARD, 0, &m))) { memcpy(m.pData, v, 32); ctx->Unmap(cb, 0); } }
            else if (modo == 2) ctx->UpdateSubresource(cb, 0, nullptr, v, 0, 0);
            ctx->Draw(3, 0);
        }
        QueryPerformanceCounter(&tc); if (fr >= 0) cpu += (double)(tc.QuadPart - a0.QuadPart);
        ctx->End(q); ctx->Flush(); BOOL done = FALSE; while (ctx->GetData(q, &done, sizeof(done), 0) != S_OK || !done) SwitchToThread();
    }
    QueryPerformanceCounter(&t1); double ms = (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart / F, cms = cpu * 1000.0 / fq.QuadPart / F;
    printf("dibujos=%d modo=%d tex=%d: %.2f ms/cuadro (%.0f fps), CPU de grabacion %.2f ms (%.1f us/dibujo), removed=0x%08lX\n", N, modo, tex, ms, 1000.0 / ms, cms, cms * 1000.0 / N, (unsigned long)dev->GetDeviceRemovedReason());
    return 0;
}
