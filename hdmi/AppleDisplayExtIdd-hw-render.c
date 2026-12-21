/* SPDX-License-Identifier: MIT */
/* Jackson Sparks was here.. */
/*
 * AppleDisplayExtIdd.c -- UMDF 2.33 + IddCx 1.8 Indirect Display Driver
 * for Apple Silicon external DisplayPort (dcpext0 / AppleDisplayExt.sys).
 *
 * One catalog-backed monitor for external DP or inherited J773g HDMI.
 * DWM frames reach AppleDisplayExt only after an active route commits.
 */

#define COBJMACROS
#define INITGUID
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wdf.h>
#include <IddCx.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <stdint.h>
#include <string.h>

#include "../AppleDisplayExt/AppleDisplayExtCore.h"

#pragma function(memset)
void * __cdecl memset(void *dst, int val, size_t len)
{
    unsigned char *p = (unsigned char *)dst;
    uint64_t v64 = (unsigned char)val;
    v64 |= v64 << 8;
    v64 |= v64 << 16;
    v64 |= v64 << 32;
    while (len >= 8u && (((uintptr_t)p) & 7u) == 0u) {
        *(uint64_t *)p = v64;
        p += 8u;
        len -= 8u;
    }
    while (len--) *p++ = (unsigned char)val;
    return dst;
}
#pragma function(memcpy)
void * __cdecl memcpy(void *dst, const void *src, size_t len)
{
    unsigned char *d = (unsigned char *)dst;
    const unsigned char *s = (const unsigned char *)src;
    if ((((uintptr_t)d | (uintptr_t)s) & 7u) == 0u) {
        while (len >= 8u) {
            *(uint64_t *)d = *(const uint64_t *)s;
            d += 8u;
            s += 8u;
            len -= 8u;
        }
    }
    while (len--) *d++ = *s++;
    return dst;
}

static volatile LONG g_ForceWarpFallback = 0;
static volatile LONG g_ConsecAccessLost = 0;

/* DualBootM4: optional trace. Lines are appended only if the log file already
 * exists (create it by hand to turn tracing on). */
static VOID IddTrace(_In_ const char *Msg)
{
    HANDLE h = CreateFileA("C:\\ProgramData\\DualBootM4\\idd.log", FILE_APPEND_DATA,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE, NULL,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h != INVALID_HANDLE_VALUE) {
        char line[160];
        DWORD n = 0, w = 0, t = GetTickCount();
        const char *hex = "0123456789ABCDEF";
        int i;
        for (i = 28; i >= 0; i -= 4) line[n++] = hex[(t >> i) & 0xF];
        line[n++] = ' ';
        while (*Msg && n < sizeof(line) - 3) line[n++] = *Msg++;
        line[n++] = '\r'; line[n++] = '\n';
        WriteFile(h, line, n, &w, NULL);
        CloseHandle(h);
    }
}

static VOID IddTraceHex(_In_ const char *Tag, UINT64 Val)
{
    char buf[128];
    const char *hex = "0123456789ABCDEF";
    int p = 0, i;
    while (Tag[p] && p < 90) { buf[p] = Tag[p]; p++; }
    buf[p++] = ' '; buf[p++] = '0'; buf[p++] = 'x';
    for (i = 60; i >= 0; i -= 4) buf[p++] = hex[(Val >> i) & 0xF];
    buf[p] = 0;
    IddTrace(buf);
}

typedef struct _IDD_ADAPTER_CTX {
    WDFDEVICE     WdfDevice;
    IDDCX_ADAPTER Adapter;
    IDDCX_MONITOR Monitor;
    UINT32        Generation;
    UINT32        ArrivalFailures;
    SRWLOCK       RouteLock;
    HANDLE        HotplugStopEvent;
    HANDLE        HotplugThread;
} IDD_ADAPTER_CTX, *PIDD_ADAPTER_CTX;

typedef struct _IDD_MONITOR_CTX {
    PIDD_ADAPTER_CTX     AdapterCtx;
    IDDCX_SWAPCHAIN      SwapChain;
    HANDLE               AvailableEvent;
    HANDLE               StopEvent;
    HANDLE               ThreadHandle;
    ID3D11Device        *D3dDevice;
    ID3D11DeviceContext *D3dCtx;
    ID3D11Texture2D     *StagingTex;
    UINT32               StagingW;
    UINT32               StagingH;
    DXGI_FORMAT          StagingFmt;
    HANDLE               DispExtHandle;
    DISPEXT_LIST         List;
    PVOID volatile       Active;
    IDDCX_MONITOR        Object;
    UINT8               *ScaleBuf;
    UINT32               ScaleBufBytes;
    LUID                 RenderLuid;
    BOOL                 UsingHardwareGpu;
} IDD_MONITOR_CTX, *PIDD_MONITOR_CTX;

WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(IDD_ADAPTER_CTX, IddGetAdapterCtx)
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(IDD_MONITOR_CTX, IddGetMonitorCtx)

/* Both lists use exactly the same snapshot. iBoot supplies no blanking.
 * These are indirect-display active-area rates, not measured pixel clocks. */
static VOID FillSignalInfo(_Out_ DISPLAYCONFIG_VIDEO_SIGNAL_INFO *Sig,
                           const APPLE_DISPEXT_SET_MODE_REQ *M, UINT32 VSyncDiv)
{
    uint32_t Num, Den;
    UINT64 HRate;
    DispExtRational(M->RefreshQ16, &Num, &Den);
    memset(Sig, 0, sizeof(*Sig));
    Sig->totalSize.cx = Sig->activeSize.cx = M->Width;
    Sig->totalSize.cy = Sig->activeSize.cy = M->Height;
    Sig->AdditionalSignalInfo.vSyncFreqDivider = VSyncDiv;
    Sig->AdditionalSignalInfo.videoStandard = 255;
    Sig->vSyncFreq.Numerator = Num;
    Sig->vSyncFreq.Denominator = Den;
    HRate = (UINT64)Num * M->Height;
    Sig->pixelRate = (HRate * M->Width + Den / 2u) / Den;
    while (HRate > UINT32_MAX && Den > 1u) {
        HRate = (HRate + 1u) / 2u;
        Den /= 2u;
    }
    Sig->hSyncFreq.Numerator = (UINT32)HRate;
    Sig->hSyncFreq.Denominator = Den;
    Sig->scanLineOrdering = DISPLAYCONFIG_SCANLINE_ORDERING_PROGRESSIVE;
}

typedef struct _IDD_KMT_ADAPTERINFO {
    UINT32 hAdapter;
    LUID   AdapterLuid;
    UINT32 NumOfSources;
    INT32  bPrecisePresentRegionsPreferred;
} IDD_KMT_ADAPTERINFO;

typedef struct _IDD_KMT_ENUMADAPTERS2 {
    UINT32               NumAdapters;
    IDD_KMT_ADAPTERINFO *pAdapters;
} IDD_KMT_ENUMADAPTERS2;

typedef struct _IDD_KMT_QUERYADAPTERINFO {
    UINT32 hAdapter;
    UINT32 Type;
    VOID  *pPrivateDriverData;
    UINT32 PrivateDriverDataSize;
} IDD_KMT_QUERYADAPTERINFO;

typedef struct _IDD_KMT_CLOSEADAPTER {
    UINT32 hAdapter;
} IDD_KMT_CLOSEADAPTER;

typedef LONG (WINAPI *PFN_D3DKMTEnumAdapters2)(IDD_KMT_ENUMADAPTERS2 *);
typedef LONG (WINAPI *PFN_D3DKMTQueryAdapterInfo)(IDD_KMT_QUERYADAPTERINFO *);
typedef LONG (WINAPI *PFN_D3DKMTCloseAdapter)(IDD_KMT_CLOSEADAPTER *);

/*
 * Discover a real hardware render GPU LUID via D3DKMTEnumAdapters2 +
 * KMTQAITYPE_ADAPTERTYPE (15). Unlike DXGI EnumAdapters1, this explicitly
 * excludes display-only / IndirectDisplayDevice adapters (e.g. our own
 * IndirectKmd adapter) and software adapters (WARP).
 */
static BOOL FindHardwareAdapterLuid(_Out_ LUID *OutLuid)
{
    HMODULE hGdi;
    PFN_D3DKMTEnumAdapters2 pEnum;
    PFN_D3DKMTQueryAdapterInfo pQuery;
    PFN_D3DKMTCloseAdapter pClose;
    IDD_KMT_ENUMADAPTERS2 EnumInfo;
    IDD_KMT_ADAPTERINFO *Infos = NULL;
    UINT32 i;
    BOOL Found = FALSE;

    OutLuid->LowPart = 0;
    OutLuid->HighPart = 0;

    hGdi = LoadLibraryA("gdi32.dll");
    if (hGdi == NULL) {
        return FALSE;
    }
    pEnum  = (PFN_D3DKMTEnumAdapters2)(void *)GetProcAddress(hGdi, "D3DKMTEnumAdapters2");
    pQuery = (PFN_D3DKMTQueryAdapterInfo)(void *)GetProcAddress(hGdi, "D3DKMTQueryAdapterInfo");
    pClose = (PFN_D3DKMTCloseAdapter)(void *)GetProcAddress(hGdi, "D3DKMTCloseAdapter");
    if (pEnum == NULL || pQuery == NULL || pClose == NULL) {
        FreeLibrary(hGdi);
        return FALSE;
    }

    memset(&EnumInfo, 0, sizeof(EnumInfo));
    if (pEnum(&EnumInfo) < 0 || EnumInfo.NumAdapters == 0u || EnumInfo.NumAdapters > 64u) {
        FreeLibrary(hGdi);
        return FALSE;
    }

    Infos = (IDD_KMT_ADAPTERINFO *)HeapAlloc(
        GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(IDD_KMT_ADAPTERINFO) * EnumInfo.NumAdapters);
    if (Infos == NULL) {
        FreeLibrary(hGdi);
        return FALSE;
    }

    EnumInfo.pAdapters = Infos;
    if (pEnum(&EnumInfo) >= 0) {
        for (i = 0u; i < EnumInfo.NumAdapters; i++) {
            UINT32 TypeVal = 0u;
            IDD_KMT_QUERYADAPTERINFO Q;
            LONG qst;

            memset(&Q, 0, sizeof(Q));
            Q.hAdapter = Infos[i].hAdapter;
            Q.Type = 15u; /* KMTQAITYPE_ADAPTERTYPE */
            Q.pPrivateDriverData = &TypeVal;
            Q.PrivateDriverDataSize = sizeof(TypeVal);
            qst = pQuery(&Q);

            /* Require RenderSupported (bit 0) and exclude SoftwareDevice (bit 2)
             * and IndirectDisplayDevice (bit 6). */
            if (!Found && qst >= 0 &&
                (TypeVal & 0x01u) != 0u &&
                (TypeVal & 0x04u) == 0u &&
                (TypeVal & 0x40u) == 0u) {
                *OutLuid = Infos[i].AdapterLuid;
                Found = TRUE;
            }
        }
        for (i = 0u; i < EnumInfo.NumAdapters; i++) {
            if (Infos[i].hAdapter != 0u) {
                IDD_KMT_CLOSEADAPTER Ca;
                Ca.hAdapter = Infos[i].hAdapter;
                pClose(&Ca);
            }
        }
    }

    HeapFree(GetProcessHeap(), 0, Infos);
    FreeLibrary(hGdi);
    return Found;
}

static BOOL FindWarpAdapterLuid(_Out_ LUID *OutLuid)
{
    IDXGIFactory2 *Factory = NULL;
    IDXGIAdapter1 *Adapter = NULL;
    UINT i;
    BOOL Found = FALSE;

    OutLuid->LowPart = 0;
    OutLuid->HighPart = 0;

    if (FAILED(CreateDXGIFactory1(&IID_IDXGIFactory2, (void **)&Factory))) {
        return FALSE;
    }

    for (i = 0; ; i++) {
        DXGI_ADAPTER_DESC1 Desc;
        if (FAILED(IDXGIFactory2_EnumAdapters1(Factory, i, &Adapter))) {
            break;
        }
        memset(&Desc, 0, sizeof(Desc));
        IDXGIAdapter1_GetDesc1(Adapter, &Desc);
        if ((Desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) != 0) {
            *OutLuid = Desc.AdapterLuid;
            Found = TRUE;
            IDXGIAdapter1_Release(Adapter);
            break;
        }
        IDXGIAdapter1_Release(Adapter);
    }

    IDXGIFactory2_Release(Factory);
    return Found;
}

static HRESULT CreateD3dDeviceForLuid(LUID AdapterLuid, ID3D11Device **OutDev, ID3D11DeviceContext **OutCtx)
{
    IDXGIFactory2 *Factory = NULL;
    IDXGIAdapter1 *Adapter = NULL;
    HRESULT hr;
    UINT i;

    *OutDev = NULL;
    *OutCtx = NULL;

    hr = CreateDXGIFactory1(&IID_IDXGIFactory2, (void **)&Factory);
    if (FAILED(hr)) return hr;

    for (i = 0; ; i++) {
        DXGI_ADAPTER_DESC1 Desc;
        hr = IDXGIFactory2_EnumAdapters1(Factory, i, &Adapter);
        if (FAILED(hr)) break;
        memset(&Desc, 0, sizeof(Desc));
        IDXGIAdapter1_GetDesc1(Adapter, &Desc);
        if (Desc.AdapterLuid.LowPart == AdapterLuid.LowPart &&
            Desc.AdapterLuid.HighPart == AdapterLuid.HighPart) {
            break;
        }
        IDXGIAdapter1_Release(Adapter);
        Adapter = NULL;
    }

    if (Adapter != NULL) {
        D3D_FEATURE_LEVEL Fl;
        hr = D3D11CreateDevice(
            (IDXGIAdapter *)Adapter,
            D3D_DRIVER_TYPE_UNKNOWN,
            NULL,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            NULL, 0,
            D3D11_SDK_VERSION,
            OutDev, &Fl, OutCtx);
        IDXGIAdapter1_Release(Adapter);
    } else {
        D3D_FEATURE_LEVEL Fl;
        hr = D3D11CreateDevice(
            NULL,
            D3D_DRIVER_TYPE_HARDWARE,
            NULL,
            D3D11_CREATE_DEVICE_BGRA_SUPPORT,
            NULL, 0,
            D3D11_SDK_VERSION,
            OutDev, &Fl, OutCtx);
    }

    IDXGIFactory2_Release(Factory);
    return hr;
}

static VOID ScaleBgraAspectFit(
    _In_ const UINT8 *Src, UINT32 SrcW, UINT32 SrcH, UINT32 SrcPitch,
    _Out_ UINT8 *Dst, UINT32 DstW, UINT32 DstH)
{
    UINT32 dstStride = DstW * 4u;
    UINT32 fitW, fitH, offX, offY, y, x;

    /* Clear letterbox/pillarbox margins to opaque black */
    for (y = 0; y < DstH; y++) {
        UINT32 *Row = (UINT32 *)(Dst + (size_t)y * dstStride);
        for (x = 0; x < DstW; x++) Row[x] = 0xFF000000u;
    }

    if (SrcW == 0u || SrcH == 0u || DstW == 0u || DstH == 0u) return;

    if ((UINT64)SrcW * DstH >= (UINT64)DstW * SrcH) {
        fitW = DstW;
        fitH = (UINT32)(((UINT64)DstW * SrcH) / SrcW);
    } else {
        fitH = DstH;
        fitW = (UINT32)(((UINT64)DstH * SrcW) / SrcH);
    }
    if (fitW == 0u) fitW = 1u;
    if (fitH == 0u) fitH = 1u;
    offX = (DstW - fitW) / 2u;
    offY = (DstH - fitH) / 2u;

    for (y = 0; y < fitH; y++) {
        UINT64 fy = ((UINT64)y * ((UINT64)SrcH << 8)) / fitH;
        UINT32 sy0 = (UINT32)(fy >> 8);
        UINT32 sy1 = (sy0 + 1u < SrcH) ? (sy0 + 1u) : (SrcH - 1u);
        UINT32 wy = (UINT32)(fy & 0xFFu);
        UINT32 iwy = 256u - wy;
        const UINT32 *sRow0 = (const UINT32 *)(Src + (size_t)sy0 * SrcPitch);
        const UINT32 *sRow1 = (const UINT32 *)(Src + (size_t)sy1 * SrcPitch);
        UINT32 *dRow = (UINT32 *)(Dst + (size_t)(y + offY) * dstStride) + offX;
        for (x = 0; x < fitW; x++) {
            UINT64 fx = ((UINT64)x * ((UINT64)SrcW << 8)) / fitW;
            UINT32 sx0 = (UINT32)(fx >> 8);
            UINT32 sx1 = (sx0 + 1u < SrcW) ? (sx0 + 1u) : (SrcW - 1u);
            UINT32 wx = (UINT32)(fx & 0xFFu);
            UINT32 iwx = 256u - wx;
            UINT32 p00 = sRow0[sx0], p01 = sRow0[sx1];
            UINT32 p10 = sRow1[sx0], p11 = sRow1[sx1];
            UINT32 rb0 = ((((p00 & 0x00FF00FFu) * iwx) + ((p01 & 0x00FF00FFu) * wx)) >> 8) & 0x00FF00FFu;
            UINT32 rb1 = ((((p10 & 0x00FF00FFu) * iwx) + ((p11 & 0x00FF00FFu) * wx)) >> 8) & 0x00FF00FFu;
            UINT32 rb  = (((rb0 * iwy) + (rb1 * wy)) >> 8) & 0x00FF00FFu;
            UINT32 g0  = ((((p00 & 0x0000FF00u) * iwx) + ((p01 & 0x0000FF00u) * wx)) >> 8) & 0x0000FF00u;
            UINT32 g1  = ((((p10 & 0x0000FF00u) * iwx) + ((p11 & 0x0000FF00u) * wx)) >> 8) & 0x0000FF00u;
            UINT32 g   = (((g0 * iwy) + (g1 * wy)) >> 8) & 0x0000FF00u;
            dRow[x] = 0xFF000000u | rb | g;
        }
    }
}

static DWORD WINAPI SwapChainThreadProc(LPVOID Param)
{
    PIDD_MONITOR_CTX MCtx = (PIDD_MONITOR_CTX)Param;
    HANDLE WaitHandles[2] = { MCtx->StopEvent, MCtx->AvailableEvent };
    UINT32 ConsecMapFail = 0u;

    SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_HIGHEST);

    for (;;) {
        DWORD w = WaitForMultipleObjects(2, WaitHandles, FALSE, 100);
        if (w == WAIT_OBJECT_0 || w == WAIT_FAILED) {
            break;
        }
        if (w != WAIT_OBJECT_0 + 1) {
            continue;
        }

        while (WaitForSingleObject(MCtx->StopEvent, 0) == WAIT_TIMEOUT) {
            IDARG_OUT_RELEASEANDACQUIREBUFFER AcqOut;
            memset(&AcqOut, 0, sizeof(AcqOut));
            HRESULT hr = IddCxSwapChainReleaseAndAcquireBuffer(MCtx->SwapChain, &AcqOut);
            if (hr == E_PENDING) {
                break;
            }
            if (FAILED(hr)) {
                IddTraceHex("SwapThread: Acquire FAILED=", (UINT32)hr);
                break;
            }
            static UINT32 sLoggedFrames = 0;
            if (sLoggedFrames < 3) {
                sLoggedFrames++;
                IddTraceHex("SwapThread: Frame #", sLoggedFrames);
            }

            if (AcqOut.MetaData.pSurface != NULL && MCtx->D3dDevice != NULL && MCtx->D3dCtx != NULL) {
                ID3D11Texture2D *SrcTex = NULL;
                if (SUCCEEDED(IDXGIResource_QueryInterface(AcqOut.MetaData.pSurface, &IID_ID3D11Texture2D, (void **)&SrcTex))) {
                    D3D11_TEXTURE2D_DESC Desc;
                    ID3D11Texture2D_GetDesc(SrcTex, &Desc);

                    if (MCtx->StagingTex == NULL || MCtx->StagingW != Desc.Width ||
                        MCtx->StagingH != Desc.Height || MCtx->StagingFmt != Desc.Format) {
                        if (MCtx->StagingTex != NULL) {
                            ID3D11Texture2D_Release(MCtx->StagingTex);
                            MCtx->StagingTex = NULL;
                        }
                        D3D11_TEXTURE2D_DESC SDesc = Desc;
                        SDesc.Usage = D3D11_USAGE_STAGING;
                        SDesc.BindFlags = 0;
                        SDesc.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
                        SDesc.MiscFlags = 0;
                        SDesc.MipLevels = 1;
                        SDesc.ArraySize = 1;
                        if (SUCCEEDED(ID3D11Device_CreateTexture2D(MCtx->D3dDevice, &SDesc, NULL, &MCtx->StagingTex))) {
                            MCtx->StagingW = Desc.Width;
                            MCtx->StagingH = Desc.Height;
                            MCtx->StagingFmt = Desc.Format;
                        }
                    }

                    /* B's race fix: CopyResource -> Map(D3D11_MAP_READ) completes BEFORE SrcTex
                     * is released and IddCxSwapChainFinishedProcessingFrame is signalled, so DWM
                     * cannot overwrite SrcTex while the copy is still in flight. */
                    D3D11_MAPPED_SUBRESOURCE Mapped;
                    BOOL MappedOk = FALSE;
                    if (MCtx->StagingTex != NULL) {
                        ID3D11DeviceContext_CopyResource(
                            MCtx->D3dCtx,
                            (ID3D11Resource *)MCtx->StagingTex,
                            (ID3D11Resource *)SrcTex);
                        MappedOk = SUCCEEDED(ID3D11DeviceContext_Map(
                            MCtx->D3dCtx, (ID3D11Resource *)MCtx->StagingTex, 0, D3D11_MAP_READ, 0, &Mapped));
                    }
                    ID3D11Texture2D_Release(SrcTex);
                    IddCxSwapChainFinishedProcessingFrame(MCtx->SwapChain);

                    if (MappedOk) {
                        {
                            const APPLE_DISPEXT_SET_MODE_REQ *Mode =
                                InterlockedCompareExchangePointer(&MCtx->Active, NULL, NULL);
                            if (Mode != NULL) {
                                UINT32 DstW = Mode->Width;
                                UINT32 DstH = Mode->Height;
                                APPLE_DISPEXT_PRESENT_REQ Req;
                                DWORD br = 0;

                                if (Desc.Width == DstW && Desc.Height == DstH &&
                                    Mapped.RowPitch <= UINT32_MAX / Desc.Height) {
                                    Req.Width  = Desc.Width;
                                    Req.Height = Desc.Height;
                                    Req.Pitch  = Mapped.RowPitch;
                                    Req.Flags  = 0;
                                    DeviceIoControl(
                                        MCtx->DispExtHandle,
                                        IOCTL_APPLE_DISPEXT_PRESENT_FRAME,
                                        &Req, sizeof(Req),
                                        Mapped.pData, Mapped.RowPitch * Desc.Height,
                                        &br, NULL);
                                } else {
                                    UINT32 Needed = DstW * DstH * 4u;
                                    if (MCtx->ScaleBuf == NULL || MCtx->ScaleBufBytes < Needed) {
                                        if (MCtx->ScaleBuf != NULL) {
                                            HeapFree(GetProcessHeap(), 0, MCtx->ScaleBuf);
                                        }
                                        MCtx->ScaleBuf = (UINT8 *)HeapAlloc(GetProcessHeap(), 0, Needed);
                                        MCtx->ScaleBufBytes = (MCtx->ScaleBuf != NULL) ? Needed : 0u;
                                    }
                                    if (MCtx->ScaleBuf != NULL) {
                                        ScaleBgraAspectFit(
                                            (const UINT8 *)Mapped.pData, Desc.Width, Desc.Height, Mapped.RowPitch,
                                            MCtx->ScaleBuf, DstW, DstH);
                                        Req.Width  = DstW;
                                        Req.Height = DstH;
                                        Req.Pitch  = DstW * 4u;
                                        Req.Flags  = 0;
                                        DeviceIoControl(
                                            MCtx->DispExtHandle,
                                            IOCTL_APPLE_DISPEXT_PRESENT_FRAME,
                                            &Req, sizeof(Req),
                                            MCtx->ScaleBuf, Needed,
                                            &br, NULL);
                                    }
                                }
                            }
                            ID3D11DeviceContext_Unmap(MCtx->D3dCtx, (ID3D11Resource *)MCtx->StagingTex, 0);
                            ConsecMapFail = 0u;
                        }
                    } else {
                        ConsecMapFail++;
                        if (ConsecMapFail == 1u) IddTrace("SwapThread: Map FAILED");
                        if (MCtx->UsingHardwareGpu && ConsecMapFail == 3u) {
                            LUID WarpLuid;
                            if (FindWarpAdapterLuid(&WarpLuid)) {
                                IDARG_IN_ADAPTERSETRENDERADAPTER SetRender;
                                memset(&SetRender, 0, sizeof(SetRender));
                                SetRender.PreferredRenderAdapter = WarpLuid;
                                InterlockedExchange(&g_ForceWarpFallback, 1);
                                IddCxAdapterSetRenderAdapter(MCtx->AdapterCtx->Adapter, &SetRender);
                                IddTrace("SwapThread: 3 Map failures -> WARP");
                            }
                        }
                    }
                    continue;
                }
            }

            IddCxSwapChainFinishedProcessingFrame(MCtx->SwapChain);
        }
    }

    WdfObjectDereference(MCtx->Object);
    return 0;
}

static VOID IddMonitorCleanup(WDFOBJECT Object)
{
    PIDD_MONITOR_CTX MCtx = IddGetMonitorCtx(Object);
    if (MCtx->StopEvent) SetEvent(MCtx->StopEvent);
}

/* One file object per monitor. The kernel releases its lease on last close,
 * including failed arrival and abrupt UMDF termination. */
static BOOL StopSwapChainLocked(_Inout_ PIDD_MONITOR_CTX MCtx);

static VOID IddMonitorDestroy(WDFOBJECT Object)
{
    PIDD_MONITOR_CTX MCtx = IddGetMonitorCtx(Object);
    (VOID)StopSwapChainLocked(MCtx);
    if (MCtx->DispExtHandle && MCtx->DispExtHandle != INVALID_HANDLE_VALUE)
        CloseHandle(MCtx->DispExtHandle);
}

static NTSTATUS CreateAndArriveMonitor(PIDD_ADAPTER_CTX ACtx, const APPLE_DISPEXT_STATUS *Snapshot,
                                       const DISPEXT_LIST *List)
{
    WDF_OBJECT_ATTRIBUTES Attr;
    IDDCX_MONITOR_INFO MonInfo;
    IDARG_IN_MONITORCREATE MonCreate;
    IDARG_OUT_MONITORCREATE MonOut;
    IDARG_OUT_MONITORARRIVAL ArrOut;
    PIDD_MONITOR_CTX MCtx;
    NTSTATUS Status;

    if (ACtx->Monitor != NULL) {
        return STATUS_SUCCESS;
    }

    memset(&MonInfo, 0, sizeof(MonInfo));
    MonInfo.Size = sizeof(MonInfo);
    MonInfo.MonitorType = Snapshot->Board == DISPEXT_BOARD_J773G ?
        DISPLAYCONFIG_OUTPUT_TECHNOLOGY_HDMI : DISPLAYCONFIG_OUTPUT_TECHNOLOGY_DISPLAYPORT_EXTERNAL;
    MonInfo.ConnectorIndex = 0;
    /* No measured EDID: IddCx asks GetDefaultDescriptionModes for the list. */
    MonInfo.MonitorDescription.Size = sizeof(MonInfo.MonitorDescription);
    MonInfo.MonitorDescription.Type = IDDCX_MONITOR_DESCRIPTION_TYPE_EDID;
    /* Deterministic ContainerID so Windows remembers Win+P layout across reboots */
    static const GUID kMonitorContainerId = {
        0xA8181D00u, 0x5054u, 0x414Cu, { 0x54, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01 }
    };
    MonInfo.MonitorContainerId = kMonitorContainerId;

    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&Attr, IDD_MONITOR_CTX);
    Attr.EvtCleanupCallback = IddMonitorCleanup;
    Attr.EvtDestroyCallback = IddMonitorDestroy;
    memset(&MonCreate, 0, sizeof(MonCreate));
    MonCreate.ObjectAttributes = &Attr;
    MonCreate.pMonitorInfo = &MonInfo;

    memset(&MonOut, 0, sizeof(MonOut));
    Status = IddCxMonitorCreate(ACtx->Adapter, &MonCreate, &MonOut);
    IddTraceHex("MonitorCreate=", (UINT32)Status);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    MCtx = IddGetMonitorCtx(MonOut.MonitorObject);
    memset(MCtx, 0, sizeof(*MCtx));
    MCtx->AdapterCtx = ACtx;
    MCtx->Object = MonOut.MonitorObject;
    MCtx->List = *List;
    MCtx->DispExtHandle = CreateFileA(APPLE_DISPEXT_WIN32_DEVICE_NAME, GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
    if (MCtx->DispExtHandle == INVALID_HANDLE_VALUE) {
        WdfObjectDelete(MonOut.MonitorObject);
        return STATUS_DEVICE_NOT_CONNECTED;
    }
    AcquireSRWLockExclusive(&ACtx->RouteLock);
    ACtx->Monitor = MonOut.MonitorObject;
    ACtx->Generation = Snapshot->Generation;
    ReleaseSRWLockExclusive(&ACtx->RouteLock);
    memset(&ArrOut, 0, sizeof(ArrOut));
    Status = IddCxMonitorArrival(MonOut.MonitorObject, &ArrOut);
    IddTraceHex("MonitorArrival=", (UINT32)Status);
    if (!NT_SUCCESS(Status)) {
        AcquireSRWLockExclusive(&ACtx->RouteLock);
        ACtx->Monitor = NULL;
        ReleaseSRWLockExclusive(&ACtx->RouteLock);
        WdfObjectDelete(MonOut.MonitorObject);
    }
    return Status;
}

static NTSTATUS ReleaseRoute(PIDD_MONITOR_CTX MCtx)
{
    DWORD br;
    PVOID Old = InterlockedExchangePointer(&MCtx->Active, NULL);
    if (Old && !DeviceIoControl(MCtx->DispExtHandle, IOCTL_APPLE_DISPEXT_RELEASE_MODE,
                                NULL, 0, NULL, 0, &br, NULL)) {
        InterlockedExchangePointer(&MCtx->Active, Old);
        return STATUS_DEVICE_NOT_CONNECTED;
    }
    return STATUS_SUCCESS;
}

/* Sole arrival/departure writer. A missed low pulse still changes Generation. */
static VOID UpdateMonitor(PIDD_ADAPTER_CTX ACtx, const APPLE_DISPEXT_STATUS *Snapshot)
{
    DISPEXT_LIST List = {0};
    DispExtBuildList(&List, Snapshot);
    if (ACtx->Monitor && (!List.Count || Snapshot->Generation != ACtx->Generation)) {
        IDDCX_MONITOR Old = ACtx->Monitor;
        AcquireSRWLockExclusive(&ACtx->RouteLock);
        ACtx->Monitor = NULL;
        (VOID)ReleaseRoute(IddGetMonitorCtx(Old));
        ReleaseSRWLockExclusive(&ACtx->RouteLock);
        (VOID)IddCxMonitorDeparture(Old);
    }
    if (!List.Count || Snapshot->Generation != ACtx->Generation) {
        ACtx->Generation = Snapshot->Generation;
        ACtx->ArrivalFailures = 0;
    }
    if (!ACtx->Monitor && List.Count && ACtx->ArrivalFailures < 3u) {
        if (!NT_SUCCESS(CreateAndArriveMonitor(ACtx, Snapshot, &List)))
            ACtx->ArrivalFailures++;
    }
}

static DWORD WINAPI HotplugThreadProc(LPVOID Param)
{
    PIDD_ADAPTER_CTX ACtx = (PIDD_ADAPTER_CTX)Param;
    HANDLE h = INVALID_HANDLE_VALUE;
    APPLE_DISPEXT_STATUS Snapshot;
    do {
        DWORD br = 0;
        if (h == INVALID_HANDLE_VALUE)
            h = CreateFileA(APPLE_DISPEXT_WIN32_DEVICE_NAME, GENERIC_READ | GENERIC_WRITE,
                FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_EXISTING, 0, NULL);
        if (h == INVALID_HANDLE_VALUE ||
            !DeviceIoControl(h, IOCTL_APPLE_DISPEXT_GET_STATUS, NULL, 0,
                             &Snapshot, sizeof(Snapshot), &br, NULL) || br != sizeof(Snapshot)) {
            if (h != INVALID_HANDLE_VALUE && br == 0 && GetLastError() == ERROR_BUSY)
                continue;
            if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
            h = INVALID_HANDLE_VALUE;
            memset(&Snapshot, 0, sizeof(Snapshot));
        }
        UpdateMonitor(ACtx, &Snapshot);
    } while (WaitForSingleObject(ACtx->HotplugStopEvent, 20) == WAIT_TIMEOUT);
    memset(&Snapshot, 0, sizeof(Snapshot));
    UpdateMonitor(ACtx, &Snapshot);
    if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
    WdfObjectDereference(ACtx->Adapter);
    return 0;
}

static VOID StartHotplugThread(_Inout_ PIDD_ADAPTER_CTX ACtx)
{
    if (ACtx == NULL) return;
    if (ACtx->HotplugThread) {
        if (WaitForSingleObject(ACtx->HotplugThread, 0) != WAIT_OBJECT_0) return;
        CloseHandle(ACtx->HotplugThread);
        ACtx->HotplugThread = NULL;
    }
    if (ACtx->HotplugStopEvent == NULL) {
        ACtx->HotplugStopEvent = CreateEventW(NULL, TRUE, FALSE, NULL);
    } else {
        ResetEvent(ACtx->HotplugStopEvent);
    }
    if (ACtx->HotplugStopEvent != NULL) {
        WdfObjectReference(ACtx->Adapter);
        ACtx->HotplugThread = CreateThread(NULL, 0, HotplugThreadProc, ACtx, 0, NULL);
        if (!ACtx->HotplugThread) WdfObjectDereference(ACtx->Adapter);
    }
}

static NTSTATUS IddEvtAdapterInitFinished(
    _In_ IDDCX_ADAPTER AdapterObject,
    _In_ const IDARG_IN_ADAPTER_INIT_FINISHED *pInArgs)
{
    PIDD_ADAPTER_CTX ACtx;

    if (!NT_SUCCESS(pInArgs->AdapterInitStatus)) {
        return pInArgs->AdapterInitStatus;
    }

    ACtx = IddGetAdapterCtx(AdapterObject);
    ACtx->Adapter = AdapterObject;

    {
        LUID PrefLuid;
        BOOL HavePref = FALSE;
        /* DualBootM4: hardware composition is opt-in (flag file) until the M4
         * render-only adapter is proven as the indirect display's render GPU. */
        if (InterlockedCompareExchange(&g_ForceWarpFallback, 0, 0) == 0 &&
            GetFileAttributesA("C:\\ProgramData\\DualBootM4\\idd-hw-render") != INVALID_FILE_ATTRIBUTES &&
            FindHardwareAdapterLuid(&PrefLuid)) {
            IddTraceHex("AdapterInitFinished: prefer HW LUID.Low=", PrefLuid.LowPart);
            HavePref = TRUE;
        } else if (FindWarpAdapterLuid(&PrefLuid)) {
            IddTraceHex("AdapterInitFinished: prefer WARP LUID.Low=", PrefLuid.LowPart);
            HavePref = TRUE;
        }
        if (HavePref) {
            IDARG_IN_ADAPTERSETRENDERADAPTER SetRender;
            memset(&SetRender, 0, sizeof(SetRender));
            SetRender.PreferredRenderAdapter = PrefLuid;
            IddCxAdapterSetRenderAdapter(AdapterObject, &SetRender);
        }
    }

    StartHotplugThread(ACtx);
    return ACtx->HotplugThread ? STATUS_SUCCESS : STATUS_INSUFFICIENT_RESOURCES;
}

static NTSTATUS IddEvtAdapterCommitModes(
    _In_ IDDCX_ADAPTER AdapterObject,
    _In_ const IDARG_IN_COMMITMODES *pInArgs)
{
    IddTrace("AdapterCommitModes: enter");
    PIDD_ADAPTER_CTX ACtx = IddGetAdapterCtx(AdapterObject);
    const IDDCX_PATH *Path = NULL;
    UINT32 i;
    NTSTATUS Status = STATUS_SUCCESS;

    for (i = 0; i < pInArgs->PathCount; i++) {
        if (pInArgs->pPaths[i].Flags & IDDCX_PATH_FLAGS_ACTIVE) {
            if (Path) return STATUS_INVALID_PARAMETER;
            Path = &pInArgs->pPaths[i];
        }
    }
    AcquireSRWLockExclusive(&ACtx->RouteLock);
    if (!Path) {
        if (ACtx->Monitor) Status = ReleaseRoute(IddGetMonitorCtx(ACtx->Monitor));
    } else if (!ACtx->Monitor || Path->MonitorObject != ACtx->Monitor) {
        Status = STATUS_DEVICE_NOT_CONNECTED;
    } else {
        PIDD_MONITOR_CTX MCtx = IddGetMonitorCtx(ACtx->Monitor);
        const DISPLAYCONFIG_VIDEO_SIGNAL_INFO *Sig = &Path->TargetVideoSignalInfo;
        const APPLE_DISPEXT_SET_MODE_REQ *Mode = DispExtFind(&MCtx->List,
            Sig->activeSize.cx, Sig->activeSize.cy, Sig->vSyncFreq.Numerator, Sig->vSyncFreq.Denominator);
        DWORD br;
        if (!Mode) {
            Status = STATUS_NOT_SUPPORTED;
        } else if (!DeviceIoControl(MCtx->DispExtHandle, IOCTL_APPLE_DISPEXT_SET_MODE,
                                    (PVOID)Mode, sizeof(*Mode), NULL, 0, &br, NULL)) {
            Status = STATUS_DEVICE_NOT_CONNECTED;
        } else {
            InterlockedExchangePointer(&MCtx->Active, (PVOID)Mode);
        }
    }
    ReleaseSRWLockExclusive(&ACtx->RouteLock);
    return Status;
}

static NTSTATUS IddEvtParseMonitorDescription(
    _In_ const IDARG_IN_PARSEMONITORDESCRIPTION *pInArgs,
    _Out_ IDARG_OUT_PARSEMONITORDESCRIPTION *pOutArgs)
{
    UNREFERENCED_PARAMETER(pInArgs);
    pOutArgs->MonitorModeBufferOutputCount = 0;
    return STATUS_NOT_SUPPORTED;
}

static NTSTATUS IddEvtMonitorGetDefaultModes(
    _In_ IDDCX_MONITOR MonitorObject,
    _In_ const IDARG_IN_GETDEFAULTDESCRIPTIONMODES *pInArgs,
    _Out_ IDARG_OUT_GETDEFAULTDESCRIPTIONMODES *pOutArgs)
{
    const DISPEXT_LIST *L = &IddGetMonitorCtx(MonitorObject)->List;
    UINT32 i;
    pOutArgs->DefaultMonitorModeBufferOutputCount = L->Count;
    pOutArgs->PreferredMonitorModeIdx = L->Preferred;
    if (pInArgs->DefaultMonitorModeBufferInputCount < L->Count)
        return pInArgs->DefaultMonitorModeBufferInputCount ? STATUS_BUFFER_TOO_SMALL : STATUS_SUCCESS;
    for (i = 0; i < L->Count; i++) {
        IDDCX_MONITOR_MODE *M = &pInArgs->pDefaultMonitorModes[i];
        memset(M, 0, sizeof(*M));
        M->Size = sizeof(*M);
        M->Origin = IDDCX_MONITOR_MODE_ORIGIN_DRIVER;
        FillSignalInfo(&M->MonitorVideoSignalInfo, &L->Modes[i], 0u);
    }
    return STATUS_SUCCESS;
}

static NTSTATUS IddEvtMonitorQueryTargetModes(
    _In_ IDDCX_MONITOR MonitorObject,
    _In_ const IDARG_IN_QUERYTARGETMODES *pInArgs,
    _Out_ IDARG_OUT_QUERYTARGETMODES *pOutArgs)
{
    const DISPEXT_LIST *L = &IddGetMonitorCtx(MonitorObject)->List;
    UINT32 i;
    pOutArgs->TargetModeBufferOutputCount = L->Count;
    if (pInArgs->TargetModeBufferInputCount < L->Count)
        return pInArgs->TargetModeBufferInputCount ? STATUS_BUFFER_TOO_SMALL : STATUS_SUCCESS;
    for (i = 0; i < L->Count; i++) {
        IDDCX_TARGET_MODE *M = &pInArgs->pTargetModes[i];
        memset(M, 0, sizeof(*M));
        M->Size = sizeof(*M);
        FillSignalInfo(&M->TargetVideoSignalInfo.targetVideoSignalInfo, &L->Modes[i], 1u);
    }
    return STATUS_SUCCESS;
}

static BOOL StopSwapChainLocked(_Inout_ PIDD_MONITOR_CTX MCtx)
{
    if (MCtx->StopEvent != NULL) {
        SetEvent(MCtx->StopEvent);
    }
    if (MCtx->ThreadHandle != NULL) {
        if (GetThreadId(MCtx->ThreadHandle) != GetCurrentThreadId()) {
            CancelSynchronousIo(MCtx->ThreadHandle);
            if (WaitForSingleObject(MCtx->ThreadHandle, 3000) != WAIT_OBJECT_0)
                return FALSE;
        }
        CloseHandle(MCtx->ThreadHandle);
        MCtx->ThreadHandle = NULL;
    }
    if (MCtx->StopEvent != NULL) {
        CloseHandle(MCtx->StopEvent);
        MCtx->StopEvent = NULL;
    }
    if (MCtx->StagingTex != NULL) {
        ID3D11Texture2D_Release(MCtx->StagingTex);
        MCtx->StagingTex = NULL;
    }
    if (MCtx->D3dCtx != NULL) {
        ID3D11DeviceContext_Release(MCtx->D3dCtx);
        MCtx->D3dCtx = NULL;
    }
    if (MCtx->D3dDevice != NULL) {
        ID3D11Device_Release(MCtx->D3dDevice);
        MCtx->D3dDevice = NULL;
    }
    if (MCtx->ScaleBuf != NULL) {
        HeapFree(GetProcessHeap(), 0, MCtx->ScaleBuf);
        MCtx->ScaleBuf = NULL;
        MCtx->ScaleBufBytes = 0;
    }
    MCtx->SwapChain = NULL;
    return TRUE;
}

static NTSTATUS IddEvtMonitorAssignSwapChain(
    _In_ IDDCX_MONITOR MonitorObject,
    _In_ const IDARG_IN_SETSWAPCHAIN *pInArgs)
{
    PIDD_MONITOR_CTX MCtx = IddGetMonitorCtx(MonitorObject);
    IDXGIDevice *DxgiDev = NULL;
    IDARG_IN_SWAPCHAINSETDEVICE SetDev;
    LUID WarpLuid;
    BOOL IsWarp = FALSE;
    HRESULT hr;

    IddTraceHex("AssignSwapChain: RenderLuid.Low=", pInArgs->RenderAdapterLuid.LowPart);
    if (!StopSwapChainLocked(MCtx)) return STATUS_GRAPHICS_INDIRECT_DISPLAY_ABANDON_SWAPCHAIN;

    memset(&WarpLuid, 0, sizeof(WarpLuid));
    if (FindWarpAdapterLuid(&WarpLuid) &&
        WarpLuid.LowPart == pInArgs->RenderAdapterLuid.LowPart &&
        WarpLuid.HighPart == pInArgs->RenderAdapterLuid.HighPart) {
        IsWarp = TRUE;
    }
    MCtx->RenderLuid = pInArgs->RenderAdapterLuid;
    MCtx->UsingHardwareGpu = !IsWarp;
    IddTraceHex("AssignSwapChain: IsWarp=", (UINT32)IsWarp);

    hr = CreateD3dDeviceForLuid(pInArgs->RenderAdapterLuid, &MCtx->D3dDevice, &MCtx->D3dCtx);
    IddTraceHex("AssignSwapChain: CreateD3d=", (UINT32)hr);
    if (FAILED(hr)) {
        if (!IsWarp && (WarpLuid.LowPart != 0 || WarpLuid.HighPart != 0)) {
            IDARG_IN_ADAPTERSETRENDERADAPTER SetRender;
            memset(&SetRender, 0, sizeof(SetRender));
            SetRender.PreferredRenderAdapter = WarpLuid;
            InterlockedExchange(&g_ForceWarpFallback, 1);
            IddCxAdapterSetRenderAdapter(MCtx->AdapterCtx->Adapter, &SetRender);
            return STATUS_GRAPHICS_INDIRECT_DISPLAY_ABANDON_SWAPCHAIN;
        }
        return STATUS_SUCCESS;
    }

    hr = ID3D11Device_QueryInterface(MCtx->D3dDevice, &IID_IDXGIDevice, (void **)&DxgiDev);
    IddTraceHex("AssignSwapChain: QI DxgiDev=", (UINT32)hr);
    if (FAILED(hr)) {
        StopSwapChainLocked(MCtx);
        if (!IsWarp && (WarpLuid.LowPart != 0 || WarpLuid.HighPart != 0)) {
            IDARG_IN_ADAPTERSETRENDERADAPTER SetRender;
            memset(&SetRender, 0, sizeof(SetRender));
            SetRender.PreferredRenderAdapter = WarpLuid;
            InterlockedExchange(&g_ForceWarpFallback, 1);
            IddCxAdapterSetRenderAdapter(MCtx->AdapterCtx->Adapter, &SetRender);
            return STATUS_GRAPHICS_INDIRECT_DISPLAY_ABANDON_SWAPCHAIN;
        }
        return STATUS_SUCCESS;
    }

    memset(&SetDev, 0, sizeof(SetDev));
    SetDev.pDevice = DxgiDev;
    hr = IddCxSwapChainSetDevice(pInArgs->hSwapChain, &SetDev);
    IddTraceHex("AssignSwapChain: SetDevice=", (UINT32)hr);
    IDXGIDevice_Release(DxgiDev);
    if (FAILED(hr)) {
        StopSwapChainLocked(MCtx);
        /* DXGI_ERROR_ACCESS_LOST (0x887A0026) is normal when DWM replaces a
         * transient swapchain during initial mode/topology setup. Do not abandon
         * the hardware GPU on transient ACCESS_LOST unless it persists. */
        BOOL ShouldFallback = (hr != (HRESULT)0x887A0026u);
        if (!ShouldFallback && !IsWarp) {
            if (InterlockedIncrement(&g_ConsecAccessLost) >= 16) {
                ShouldFallback = TRUE;
            }
        }
        if (ShouldFallback && !IsWarp && (WarpLuid.LowPart != 0 || WarpLuid.HighPart != 0)) {
            IDARG_IN_ADAPTERSETRENDERADAPTER SetRender;
            memset(&SetRender, 0, sizeof(SetRender));
            SetRender.PreferredRenderAdapter = WarpLuid;
            InterlockedExchange(&g_ForceWarpFallback, 1);
            IddCxAdapterSetRenderAdapter(MCtx->AdapterCtx->Adapter, &SetRender);
            return STATUS_GRAPHICS_INDIRECT_DISPLAY_ABANDON_SWAPCHAIN;
        }
        /* Per Microsoft IddCx docs, return STATUS_SUCCESS on stale/disconnected swapchain */
        return STATUS_SUCCESS;
    }
    InterlockedExchange(&g_ConsecAccessLost, 0);

    MCtx->SwapChain = pInArgs->hSwapChain;
    MCtx->AvailableEvent = pInArgs->hNextSurfaceAvailable;
    MCtx->StopEvent = CreateEventW(NULL, TRUE, FALSE, NULL);
    if (!MCtx->StopEvent) return STATUS_INSUFFICIENT_RESOURCES;
    WdfObjectReference(MonitorObject);
    MCtx->ThreadHandle = CreateThread(NULL, 0, SwapChainThreadProc, MCtx, 0, NULL);
    if (!MCtx->ThreadHandle) WdfObjectDereference(MonitorObject);
    IddTraceHex("AssignSwapChain: Thread=", (UINT64)MCtx->ThreadHandle);
    return (MCtx->ThreadHandle != NULL) ? STATUS_SUCCESS : STATUS_INSUFFICIENT_RESOURCES;
}

static NTSTATUS IddEvtMonitorUnassignSwapChain(_In_ IDDCX_MONITOR MonitorObject)
{
    IddTrace("MonitorUnassignSwapChain: enter");
    PIDD_MONITOR_CTX MCtx = IddGetMonitorCtx(MonitorObject);
    StopSwapChainLocked(MCtx);
    return STATUS_SUCCESS;
}

static VOID StopHotplugThread(_Inout_ PIDD_ADAPTER_CTX ACtx)
{
    if (ACtx->HotplugStopEvent != NULL) {
        SetEvent(ACtx->HotplugStopEvent);
    }
    if (ACtx->HotplugThread != NULL) {
        CancelSynchronousIo(ACtx->HotplugThread);
        if (WaitForSingleObject(ACtx->HotplugThread, 3000) != WAIT_OBJECT_0)
            return; /* Worker holds a reference; do not start a second one. */
        CloseHandle(ACtx->HotplugThread);
        ACtx->HotplugThread = NULL;
    }
    if (ACtx->HotplugStopEvent != NULL) {
        CloseHandle(ACtx->HotplugStopEvent);
        ACtx->HotplugStopEvent = NULL;
    }
}

static NTSTATUS IddEvtDeviceD0Exit(
    _In_ WDFDEVICE Device,
    _In_ WDF_POWER_DEVICE_STATE TargetState)
{
    PIDD_ADAPTER_CTX ACtx = IddGetAdapterCtx(Device);
    UNREFERENCED_PARAMETER(TargetState);
    if (ACtx != NULL) {
        if (ACtx->Adapter != NULL) {
            PIDD_ADAPTER_CTX AdapterObjCtx = IddGetAdapterCtx(ACtx->Adapter);
            if (AdapterObjCtx != NULL) {
                StopHotplugThread(AdapterObjCtx);
            }
        }
        StopHotplugThread(ACtx);
    }
    return STATUS_SUCCESS;
}

static VOID IddEvtAdapterCleanup(_In_ WDFOBJECT Object)
{
    PIDD_ADAPTER_CTX ACtx = IddGetAdapterCtx(Object);
    if (ACtx != NULL) {
        StopHotplugThread(ACtx);
    }
}

static NTSTATUS IddEvtDeviceD0Entry(
    _In_ WDFDEVICE Device,
    _In_ WDF_POWER_DEVICE_STATE PreviousState)
{
    PIDD_ADAPTER_CTX ACtx = IddGetAdapterCtx(Device);
    IDDCX_ADAPTER_CAPS Caps;
    IDARG_IN_ADAPTER_INIT InitIn;
    IDARG_OUT_ADAPTER_INIT InitOut;
    WDF_OBJECT_ATTRIBUTES Attr;
    NTSTATUS Status;

    UNREFERENCED_PARAMETER(PreviousState);

    IddTrace("D0Entry: enter");
    if (ACtx->Adapter != NULL) {
        PIDD_ADAPTER_CTX AdapterObjCtx = IddGetAdapterCtx(ACtx->Adapter);
        if (AdapterObjCtx != NULL) {
            StartHotplugThread(AdapterObjCtx);
        }
        return STATUS_SUCCESS;
    }

    memset(&Caps, 0, sizeof(Caps));
    Caps.Size = sizeof(Caps);
    Caps.MaxMonitorsSupported = 1;
    Caps.EndPointDiagnostics.Size = sizeof(Caps.EndPointDiagnostics);
    Caps.EndPointDiagnostics.GammaSupport = IDDCX_FEATURE_IMPLEMENTATION_NONE;
    Caps.EndPointDiagnostics.TransmissionType = IDDCX_TRANSMISSION_TYPE_WIRED_OTHER;
    Caps.EndPointDiagnostics.pEndPointFriendlyName = L"Display 2";
    Caps.EndPointDiagnostics.pEndPointManufacturerName = L"Aurora Silicon";
    Caps.EndPointDiagnostics.pEndPointModelName = L"Display 2";
    static IDDCX_ENDPOINT_VERSION kEpVer = { sizeof(IDDCX_ENDPOINT_VERSION), 1, 0, 0, 0 };
    Caps.EndPointDiagnostics.pFirmwareVersion = &kEpVer;
    Caps.EndPointDiagnostics.pHardwareVersion = &kEpVer;

    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&Attr, IDD_ADAPTER_CTX);
    Attr.EvtCleanupCallback = IddEvtAdapterCleanup;
    memset(&InitIn, 0, sizeof(InitIn));
    InitIn.WdfDevice = Device;
    InitIn.pCaps = &Caps;
    InitIn.ObjectAttributes = &Attr;

    memset(&InitOut, 0, sizeof(InitOut));
    Status = IddCxAdapterInitAsync(&InitIn, &InitOut);
    IddTraceHex("D0Entry: IddCxAdapterInitAsync=", (UINT32)Status);
    if (NT_SUCCESS(Status)) {
        PIDD_ADAPTER_CTX AdapterObjCtx = IddGetAdapterCtx(InitOut.AdapterObject);
        AdapterObjCtx->WdfDevice = Device;
        AdapterObjCtx->Adapter = InitOut.AdapterObject;
        ACtx->Adapter = InitOut.AdapterObject;
    }
    return Status;
}

static NTSTATUS IddEvtDeviceAdd(
    _In_ WDFDRIVER Driver,
    _Inout_ PWDFDEVICE_INIT DeviceInit)
{
    WDF_PNPPOWER_EVENT_CALLBACKS PnpCallbacks;
    IDD_CX_CLIENT_CONFIG IddConfig;
    WDF_OBJECT_ATTRIBUTES Attr;
    WDFDEVICE Device;
    PIDD_ADAPTER_CTX ACtx;
    NTSTATUS Status;

    UNREFERENCED_PARAMETER(Driver);

    IddTrace("EvtDeviceAdd: enter");
    WDF_PNPPOWER_EVENT_CALLBACKS_INIT(&PnpCallbacks);
    PnpCallbacks.EvtDeviceD0Entry = IddEvtDeviceD0Entry;
    PnpCallbacks.EvtDeviceD0Exit = IddEvtDeviceD0Exit;
    WdfDeviceInitSetPnpPowerEventCallbacks(DeviceInit, &PnpCallbacks);

    IDD_CX_CLIENT_CONFIG_INIT(&IddConfig);
    IddConfig.EvtIddCxAdapterInitFinished = IddEvtAdapterInitFinished;
    IddConfig.EvtIddCxParseMonitorDescription = IddEvtParseMonitorDescription;
    IddConfig.EvtIddCxMonitorGetDefaultDescriptionModes = IddEvtMonitorGetDefaultModes;
    IddConfig.EvtIddCxMonitorQueryTargetModes = IddEvtMonitorQueryTargetModes;
    IddConfig.EvtIddCxAdapterCommitModes = IddEvtAdapterCommitModes;
    IddConfig.EvtIddCxMonitorAssignSwapChain = IddEvtMonitorAssignSwapChain;
    IddConfig.EvtIddCxMonitorUnassignSwapChain = IddEvtMonitorUnassignSwapChain;

    Status = IddCxDeviceInitConfig(DeviceInit, &IddConfig);
    if (!NT_SUCCESS(Status)) {
        IddTrace("EvtDeviceAdd: IddCxDeviceInitConfig FAILED");
        return Status;
    }

    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&Attr, IDD_ADAPTER_CTX);
    Status = WdfDeviceCreate(&DeviceInit, &Attr, &Device);
    if (!NT_SUCCESS(Status)) {
        IddTrace("EvtDeviceAdd: WdfDeviceCreate FAILED");
        return Status;
    }

    ACtx = IddGetAdapterCtx(Device);
    memset(ACtx, 0, sizeof(*ACtx));
    ACtx->WdfDevice = Device;
    Status = IddCxDeviceInitialize(Device);
    IddTrace(NT_SUCCESS(Status) ? "EvtDeviceAdd: OK" : "EvtDeviceAdd: IddCxDeviceInitialize FAILED");
    return Status;
}

NTSTATUS DriverEntry(
    _In_ PDRIVER_OBJECT DriverObject,
    _In_ PUNICODE_STRING RegistryPath)
{
    WDF_DRIVER_CONFIG Config;
    IddTrace("DriverEntry: enter");
    WDF_DRIVER_CONFIG_INIT(&Config, IddEvtDeviceAdd);
    return WdfDriverCreate(DriverObject, RegistryPath, WDF_NO_OBJECT_ATTRIBUTES, &Config, WDF_NO_HANDLE);
}

BOOL WINAPI DllMain(HINSTANCE hInst, DWORD Reason, LPVOID Reserved)
{
    UNREFERENCED_PARAMETER(hInst);
    UNREFERENCED_PARAMETER(Reason);
    UNREFERENCED_PARAMETER(Reserved);
    return TRUE;
}
