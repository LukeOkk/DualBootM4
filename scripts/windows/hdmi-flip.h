#pragma once
#include <dxgi1_3.h>
#include <cstdint>

// Call before CreateSwapChainForHwnd. Keep the original dimensions for
// rendering, viewport, scissor, and SetSourceSize. Only for 32-bit color.
inline HRESULT PrepareM4Flip(DXGI_SWAP_CHAIN_DESC1& d) {
    if (!d.Width || !d.Height || d.Width > 16384 || d.Height > 16384 ||
        d.SampleDesc.Count != 1 || d.Scaling != DXGI_SCALING_STRETCH ||
        (d.Format != DXGI_FORMAT_R8G8B8A8_UNORM && d.Format != DXGI_FORMAT_B8G8R8A8_UNORM) ||
        (d.SwapEffect != DXGI_SWAP_EFFECT_FLIP_DISCARD && d.SwapEffect != DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL))
        return E_INVALIDARG;
    const UINT pitch = (d.Width * 4 + 127) & ~127u;
    UINT rows = (d.Height + 3) & ~3u;
    while (rows <= 16384 && (std::uint64_t(pitch) * rows) % 65536) rows += 4;
    if (rows > 16384) return DXGI_ERROR_UNSUPPORTED;
    d.Height = rows;
    return S_OK;
}

// Call after creation and again after each successful ResizeBuffers.
inline HRESULT SetM4VisibleArea(IDXGISwapChain1* chain, UINT width, UINT height) {
    if (!chain || !width || !height) return E_INVALIDARG;
    IDXGISwapChain2* chain2 = nullptr;
    HRESULT hr = chain->QueryInterface(IID_PPV_ARGS(&chain2));
    if (FAILED(hr)) return hr;
    hr = chain2->SetSourceSize(width, height);
    UINT w = 0, h = 0;
    if (SUCCEEDED(hr)) hr = chain2->GetSourceSize(&w, &h);
    chain2->Release();
    if (FAILED(hr)) return hr;
    return w == width && h == height ? S_OK : E_FAIL;
}
