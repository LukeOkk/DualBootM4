// Prueba de ejecución real en la GPU: Clear + Copy en el adaptador Apple, lectura y comparación.
#include <windows.h>
#include <dxgi1_6.h>
#include <d3d12.h>
#include <cstdio>
#include <cwchar>
#define CK(x) do { HRESULT _h = (x); if (FAILED(_h)) { printf("FALLO %s hr=0x%08lX\n", #x, (unsigned long)_h); return 2; } } while (0)
int main() {
    IDXGIFactory1 *f = nullptr; CK(CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void **)&f));
    IDXGIAdapter1 *ad = nullptr, *a = nullptr;
    for (UINT i = 0; f->EnumAdapters1(i, &a) == S_OK; i++) {
        DXGI_ADAPTER_DESC1 d; a->GetDesc1(&d);
        wprintf(L"adaptador %u: %ls\n", i, d.Description);
        if (!ad && wcsstr(d.Description, L"Apple")) ad = a; else a->Release();
    }
    if (!ad) { printf("FALLO sin adaptador Apple\n"); return 2; }
    ID3D12Device *dev = nullptr; CK(D3D12CreateDevice(ad, D3D_FEATURE_LEVEL_11_0, __uuidof(ID3D12Device), (void **)&dev));
    D3D12_COMMAND_QUEUE_DESC qd = {}; qd.Type = D3D12_COMMAND_LIST_TYPE_DIRECT;
    ID3D12CommandQueue *q = nullptr; CK(dev->CreateCommandQueue(&qd, __uuidof(ID3D12CommandQueue), (void **)&q));
    ID3D12CommandAllocator *al = nullptr; CK(dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, __uuidof(ID3D12CommandAllocator), (void **)&al));
    ID3D12GraphicsCommandList *cl = nullptr; CK(dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, al, nullptr, __uuidof(ID3D12GraphicsCommandList), (void **)&cl));
    const UINT W = 64, H = 64, PITCH = 256;
    D3D12_HEAP_PROPERTIES hd = {}; hd.Type = D3D12_HEAP_TYPE_DEFAULT;
    D3D12_RESOURCE_DESC td = {}; td.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D; td.Width = W; td.Height = H;
    td.DepthOrArraySize = 1; td.MipLevels = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM; td.SampleDesc.Count = 1;
    td.Flags = D3D12_RESOURCE_FLAG_ALLOW_RENDER_TARGET;
    ID3D12Resource *rt = nullptr; CK(dev->CreateCommittedResource(&hd, D3D12_HEAP_FLAG_NONE, &td, D3D12_RESOURCE_STATE_RENDER_TARGET, nullptr, __uuidof(ID3D12Resource), (void **)&rt));
    D3D12_HEAP_PROPERTIES hr = {}; hr.Type = D3D12_HEAP_TYPE_READBACK;
    D3D12_RESOURCE_DESC bd = {}; bd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; bd.Width = PITCH * H; bd.Height = 1;
    bd.DepthOrArraySize = 1; bd.MipLevels = 1; bd.SampleDesc.Count = 1; bd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
    ID3D12Resource *rb = nullptr; CK(dev->CreateCommittedResource(&hr, D3D12_HEAP_FLAG_NONE, &bd, D3D12_RESOURCE_STATE_COPY_DEST, nullptr, __uuidof(ID3D12Resource), (void **)&rb));
    // Rellenar la lectura con un patrón para detectar una copia que no ocurrió.
    { void *p = nullptr; D3D12_RANGE r0 = {0, 0}; CK(rb->Map(0, &r0, &p)); memset(p, 0xA5, PITCH * H); rb->Unmap(0, nullptr); }
    D3D12_DESCRIPTOR_HEAP_DESC dh = {}; dh.Type = D3D12_DESCRIPTOR_HEAP_TYPE_RTV; dh.NumDescriptors = 1;
    ID3D12DescriptorHeap *heap = nullptr; CK(dev->CreateDescriptorHeap(&dh, __uuidof(ID3D12DescriptorHeap), (void **)&heap));
    D3D12_CPU_DESCRIPTOR_HANDLE rtv = heap->GetCPUDescriptorHandleForHeapStart();
    dev->CreateRenderTargetView(rt, nullptr, rtv);
    const float col[4] = {0.25f, 0.5f, 0.75f, 1.0f};
    cl->ClearRenderTargetView(rtv, col, 0, nullptr);
    D3D12_RESOURCE_BARRIER b = {}; b.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION; b.Transition.pResource = rt;
    b.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES;
    b.Transition.StateBefore = D3D12_RESOURCE_STATE_RENDER_TARGET; b.Transition.StateAfter = D3D12_RESOURCE_STATE_COPY_SOURCE;
    cl->ResourceBarrier(1, &b);
    D3D12_TEXTURE_COPY_LOCATION src = {}, dst = {};
    src.pResource = rt; src.Type = D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX; src.SubresourceIndex = 0;
    dst.pResource = rb; dst.Type = D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT;
    dst.PlacedFootprint.Footprint.Format = DXGI_FORMAT_R8G8B8A8_UNORM; dst.PlacedFootprint.Footprint.Width = W;
    dst.PlacedFootprint.Footprint.Height = H; dst.PlacedFootprint.Footprint.Depth = 1; dst.PlacedFootprint.Footprint.RowPitch = PITCH;
    cl->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
    CK(cl->Close());
    ID3D12Fence *fe = nullptr; CK(dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, __uuidof(ID3D12Fence), (void **)&fe));
    HANDLE ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    LARGE_INTEGER fq, t0, t1; QueryPerformanceFrequency(&fq); QueryPerformanceCounter(&t0);
    ID3D12CommandList *lists[] = {cl}; q->ExecuteCommandLists(1, lists);
    CK(q->Signal(fe, 1)); CK(fe->SetEventOnCompletion(1, ev));
    DWORD w = WaitForSingleObject(ev, 10000);
    QueryPerformanceCounter(&t1);
    printf("espera=%lu fence=%llu t=%.3f ms removed=0x%08lX\n", w, (unsigned long long)fe->GetCompletedValue(),
           (t1.QuadPart - t0.QuadPart) * 1000.0 / fq.QuadPart, (unsigned long)dev->GetDeviceRemovedReason());
    if (w != WAIT_OBJECT_0) { printf("FALLO la GPU no completó\n"); return 3; }
    unsigned char *p = nullptr; D3D12_RANGE rr = {0, PITCH * H}; CK(rb->Map(0, &rr, (void **)&p));
    unsigned bad = 0;
    for (UINT y = 0; y < H; y++) for (UINT x = 0; x < W; x++) {
        unsigned char *px = p + y * PITCH + x * 4;
        if (abs(px[0] - 64) > 1 || abs(px[1] - 128) > 1 || abs(px[2] - 191) > 1 || px[3] != 255) bad++;
    }
    printf("pixel0=%02x %02x %02x %02x malos=%u de %u\n", p[0], p[1], p[2], p[3], bad, W * H);
    puts(bad == 0 ? "RESULTADO OK: la GPU Apple M4 ejecutó Clear+Copy" : "RESULTADO FALLO: píxeles incorrectos");
    return bad == 0 ? 0 : 4;
}
