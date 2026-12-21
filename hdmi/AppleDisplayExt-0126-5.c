/* SPDX-License-Identifier: MIT */
/* Jackson Sparks was here.. */
/*
 * AppleDisplayExt.c -- External DisplayPort (dcpext) KMDF driver for Apple Silicon.
 *
 * Drives an external Display Coprocessor (e.g. dcpext1 on T8142 / J813 Port 1)
 * over RTKit + AFK/EPIC (EP 0x23 disp0-service + EP 0x2a dcpdptx-port-epic:0),
 * coordinating DP Alt Mode PHY/AUX/AUSPLL/DPXBAR state with \Device\AppleTypeC
 * and exposing scanout/mode IOCTLs for the IddCx indirect display driver.
 *
 * Board J773G (T8132, Mac mini M4, ACPI\AURA8182): dcpext0 drives the HDMI port through
 * dispext0, the LPDPTX PHY (T6050 layout) and a PS190 DP-to-HDMI converter; there is no
 * AppleTypeC. The DP link the boot chain trained before Windows (aura in the current chain,
 * HBR3 x4 on this unit) is inherited: the PHY core (AppleDcpDptxPhyT6050Core, INHERIT policy)
 * answers the firmware's link calls without a register write and refuses a change of rate or
 * lane count, 0 lanes included; HPD is AOP GPIO 41. The board comes from the PnP hardware ID
 * of a device the ACPI bus enumerated (a root devnode is refused whatever its ID).
 * ADOPT mode (H1, AppleDisplayExtAdoptCore.h, CONTRATO-ADOPCION.md): the boot owner leaves
 * RTKit and the AFK endpoints running on dcpext0 and its picture on screen; Ext takes that
 * session over from the descriptor it publishes in DCX0's _DSD and never sends WAKE, an
 * IOP/AP power state, a HELLO/EPMAP reply, start_endpoint or AFK INIT/START/SHUTDOWN to it (nor
 * the DPTX connect/request_display/set_hpd of the T8142 path). Without a valid descriptor
 * the device starts inert: no worker, no mapping, no MMIO, GET_STATUS only (fail closed).
 * No mode is set at start (the boot picture stays until the IddCx monitor commits one), modes
 * are the DCP catalog minus what needs DSC or HDMI FRL (AppleDcpModeCatalogCore); the first
 * commit takes the descriptor's surface as the one to give back, and failure, release or
 * disable gives it back with SET_MODE + SET_SURFACE (DX-05). The boot owner publishes no such
 * descriptor yet (PROPUESTA-AURA-MU.md), so on the current chain the device stays inert.
 */

#include <ntddk.h>
#include <wdf.h>
#include <acpiioct.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

/* Exported by ntoskrnl and declared in ntifs.h, which this driver does not include (ntddk.h only).
 * The host shim (tests/e2e/ntddk.h) provides it as a macro. */
#ifndef ZwWaitForSingleObject
NTSYSAPI NTSTATUS NTAPI ZwWaitForSingleObject(_In_ HANDLE Handle, _In_ BOOLEAN Alertable,
                                              _In_opt_ PLARGE_INTEGER Timeout);
#endif

#include "AppleDisplayExtCore.h"
#include "AppleDisplayExtHandoff.h"
#include "AppleDisplayExtAdoptCore.h"
#include "../AppleTypeC/AppleTypeCIoctl.h"
#include "../AppleDisplay/AppleDisplayDartPlatform.h"
#include "../AppleRtkit/AppleAscCore.h"
#include "../AppleRtkit/AppleRtkitCore.h"
#include "../AppleRtkit/AppleRtkitRuntimeCore.h"
#include "../AppleRtkit/AppleAfkCore.h"
#include "../AppleRtkit/AppleAfkRuntimeCore.h"
#include "../AppleDcp/AppleDcpRtkitTransportCore.h"
#include "../AppleDcp/AppleDcpAfkTransportCore.h"
#include "../AppleDcp/AppleDcpServiceCore.h"
#include "../AppleDcp/AppleDcpIbootCore.h"
#include "../AppleDcp/AppleDcpIbootRuntimeCore.h"
#include "../AppleDcp/AppleDcpDptxCore.h"
#include "../AppleDcp/AppleDcpDptxPhyT6050Core.h"
#include "../AppleDcp/AppleDcpModeCatalogCore.h"

#define DISPEXT_TAG 'txED'

/* T8142 (J813) dcpext0 (Port 0 / ATC0) & dcpext1 (Port 1 / ATC1) physical addresses */
#define T8142_DCPEXT0_COPROC_PA     UINT64_C(0x506e00000)
#define T8142_DCPEXT0_COPROC_SIZE   0x10000u
#define T8142_DCPEXT0_MBOX_OFF      0x08000u
#define T8142_DART_DCPEXT0_PA       UINT64_C(0x506340000)
#define T8142_DART_DCPEXT0_SIZE     0x20000u
#define T8142_DART_DCPEXT0_SID      23u
#define T8142_DART_DISPEXT0_PA      UINT64_C(0x506300000)
#define T8142_DART_DISPEXT0_SIZE    0x0c000u
#define T8142_DART_DISPEXT0_SID     0u

#define T8142_DCPEXT1_COPROC_PA     UINT64_C(0x3aae00000)
#define T8142_DCPEXT1_COPROC_SIZE   0x10000u
#define T8142_DCPEXT1_MBOX_OFF      0x08000u
#define T8142_DART_DCPEXT1_PA       UINT64_C(0x3aa340000)
#define T8142_DART_DCPEXT1_SIZE     0x20000u
#define T8142_DART_DCPEXT1_SID      23u
#define T8142_DART_DISPEXT1_PA      UINT64_C(0x3aa300000)
#define T8142_DART_DISPEXT1_SIZE    0x0c000u
#define T8142_DART_DISPEXT1_SID     0u

/*
 * T8132 (J773g) dcpext0 -> dispext0 -> LPDPTX -> PS190 -> HDMI. Live ADT (macOS 27.2.1):
 * dcpext0 reg[0] 0x286E00000 (ASC, mailbox +0x8000), dart-dcpext0 0x286340000/0x20000 SID 23,
 * dart-dispext0 0x286300000/0xC000 SID 0, disp-3 0x286800000/0x800000 (the _CRS window that
 * holds the ASC), dptx-phy reg[1] core 0x39A700000/0x4000 and reg[0] dptx 0x39A740000/0x10000,
 * dp2hdmi-gpio0 function-hdmi_hpd = aop-gpio (0x390824000) pin 41, active high.
 */
#define T8132_DCPEXT0_COPROC_PA     UINT64_C(0x286e00000)
#define T8132_DCPEXT0_COPROC_SIZE   0x10000u
#define T8132_DCPEXT0_MBOX_OFF      0x08000u
#define T8132_DART_DCPEXT0_PA       UINT64_C(0x286340000)
#define T8132_DART_DCPEXT0_SIZE     0x20000u
#define T8132_DART_DCPEXT0_SID      23u
#define T8132_DART_DISPEXT0_PA      UINT64_C(0x286300000)
#define T8132_DART_DISPEXT0_SIZE    0x0c000u
#define T8132_DART_DISPEXT0_SID     0u
#define T8132_DISP3_PA              UINT64_C(0x286800000)
#define T8132_DISP3_SIZE            0x800000u
#define T8132_PHY_CORE_PA           UINT64_C(0x39a700000)
#define T8132_PHY_CORE_SIZE         0x4000u
#define T8132_PHY_DPTX_PA           UINT64_C(0x39a740000)
#define T8132_PHY_DPTX_SIZE         0x10000u
#define T8132_HPD_GPIO_PA           UINT64_C(0x3908240a4)
#define T8132_LPDPTX_DFP            4u     /* display-crossbar0 dfp-endpoint 4 (lpdptx) */
#define T8132_PCON_MAX_TMDS_MHZ     600u   /* PS190 TMDS limit; FRL modes are not offered */
#define DISPEXT_HPD_UNPLUG_MS       1500u  /* HPD read low this long before an unplug is believed
                                              * (an HDMI monitor waking or switching inputs drops
                                              * HPD for a second or so: Linux dcp-hdmi.h) */
#define DISPEXT_KIO_UNSUPPORTED     0xe00002c7u

#define DISPEXT_EP_SYSTEM           0x20u
#define DISPEXT_EP_IBOOT            0x23u
#define DISPEXT_EP_DPTX_CTRL        0x24u
#define DISPEXT_EP_DPTX             0x2au
#define DISPEXT_EP_REMOTE_ALLOC     0x2du
#define DISPEXT_EP_DPTX_V27         0x2cu  /* firmware 27: dptx-port on 0x2c (aura dptx_port_ep.c) */

#define DISPEXT_DART_PAGE_SIZE      0x4000u
#define DISPEXT_OOL_BUF_SIZE        0x4000u
/* Software bounds (not hardware values). A command waits for its own reply for at most
 * DISPEXT_CMD_DEADLINE_MS of interrupt time as well as the poll count, so a coarse timer
 * tick cannot stretch it; the worker gives up a failing bring-up after
 * DISPEXT_BRINGUP_MAX_TRIES tries until HPD is seen low or a RECONNECT arrives. */
#define DISPEXT_CMD_DEADLINE_MS     2000u
#define DISPEXT_BRINGUP_MAX_TRIES   3u
#define DISPEXT_ERR_CRASHED         (-999)
/* Checked between bring-up steps: a stop request or a firmware crash ends it (DX-06, DX-07). */
#define DISPEXT_ABORTED(Ctx)        ((Ctx)->Stopping || (Ctx)->Crashed)
/* Bringup step markers for telemetry */
#define STEP_NONE                   0u
#define STEP_MAP_MMIO               1u
#define STEP_ATTACH_DARTS           2u
#define STEP_RTKIT_BOOT             3u
#define STEP_START_AFK              4u
#define STEP_DISCOVER_SERVICES      5u
#define STEP_DPTX_CONNECT           6u
#define STEP_DPTX_REQUEST_DISP      7u
#define STEP_DPTX_SET_HPD           8u
#define STEP_IBOOT_SET_POWER        9u
#define STEP_IBOOT_WAIT_HPD         10u
#define STEP_IBOOT_GET_MODES        11u
#define STEP_IBOOT_SET_MODE         12u
#define STEP_ALLOC_FB               13u
#define STEP_INITIAL_SWAP           14u
#define STEP_STREAMING              15u

typedef struct _DISPEXT_DMA_BUF {
    uint8_t  *CpuVa;
    uint64_t *PhysPages;
    size_t    PageCount;
    size_t    Size;
    uint64_t  Iova;
    uint64_t  MappedLength;
    BOOLEAN   Mapped;
} DISPEXT_DMA_BUF;

typedef struct _DISPEXT_CONTEXT {
    WDFDEVICE Device;
    KMUTEX Lock;

    /* Board and its extra windows (J773G: PHY banks and the HPD pin register) */
    DISPEXT_BOARD Board;
    uint32_t MboxOff;
    PUCHAR PhyCore;
    PUCHAR PhyDptx;
    PULONG HpdReg;
    struct asi_t6050_phy Phy;
    BOOLEAN PhyAdopted;
    ULONGLONG HpdLowSince;   /* KeQueryInterruptTime() of the first low HPD read, 0 = high */
    uint32_t LinkRefusals;
    DISPEXT_HANDOFF Handoff;
    DISPEXT_SCANOUT Boot;
    WDFFILEOBJECT Owner;
    BOOLEAN BootHeld;
    BOOLEAN Crashed;          /* sticky: the firmware reported a crash; nothing is sent again */
    BOOLEAN Retired;          /* ReleaseHardware unmapped the windows: no restart on this context */
    uint32_t BringupFailures; /* consecutive failed bring-ups (DISPEXT_BRINGUP_MAX_TRIES) */
    struct asi_dcp_catalog Catalog;
    struct asi_dcp_sink_caps PconSink;
    struct asi_dcp_afk_transport AfkDptxAlt;   /* the other of 0x2a/0x2c, when both exist */
    struct asi_dcp_afk_transport *DptxSvc;     /* the endpoint that announced the port */
    uint8_t DptxSvcEp;
    /* H1: the boot owner's live session as its descriptor gave it */
    DISPEXT_ADOPT_DESC Adopt;
    PUCHAR AdoptView[DISPEXT_ADOPT_MAX_AFK];   /* CPU views of the live AFK buffers */
    SIZE_T AdoptViewSize[DISPEXT_ADOPT_MAX_AFK];

    /* Mapped MMIO regions */
    PUCHAR CoprocBase;
    SIZE_T CoprocSize;
    PUCHAR DcpDartBase;
    SIZE_T DcpDartSize;
    PUCHAR DispDartBase;
    SIZE_T DispDartSize;

    /* DART platforms */
    APPLE_DISPLAY_DART_PLATFORM DcpDart;
    APPLE_DISPLAY_DART_PLATFORM DispDart;

    /* RTKit + AFK + iBoot runtimes */
    struct ntasi_asc_transport Asc;
    struct asi_dcp_rtkit_transport Rtkit;
    struct asi_dcp_afk_transport AfkSystem;
    struct asi_dcp_afk_transport AfkIboot;
    struct asi_dcp_afk_transport AfkDptxCtrl;
    struct asi_dcp_afk_transport AfkDptx;
    struct asi_dcp_iboot_runtime Iboot;

    /* Diagnostic RX counters & headers */
    uint32_t SysRxCount;
    uint32_t CtrlRxCount;
    uint32_t DptxRxCount;
    uint64_t FirstDptxHdr;
    uint64_t FirstCtrlHdr;

    /* EP 0x23 iBoot AFKV2 state */
    BOOLEAN  IbootAnnounced;
    BOOLEAN  IbootWireV2;
    uint32_t IbootChannel;
    uint16_t IbootSeq;
    uint8_t  IbootCmdId;
    DISPEXT_DMA_BUF IbootTxBuf;
    DISPEXT_DMA_BUF IbootRxBuf;
    BOOLEAN  IbootReplyReceived;
    uint32_t IbootReplyRetcode;
    uint32_t IbootReplyLen;

    /* EP 0x2a DPTX state */
    BOOLEAN  DptxAnnounced;
    BOOLEAN  DptxWireV2;
    uint32_t DptxChannel;
    uint16_t DptxSeq;
    uint16_t CtrlSeq;
    uint8_t  DptxCmdId;
    DISPEXT_DMA_BUF DptxTxBuf;
    DISPEXT_DMA_BUF DptxRxBuf;
    BOOLEAN  DptxReplyReceived;
    uint32_t DptxReplyRetcode;
    uint32_t DptxReplyLen;
    uint8_t  DptxReplyData[256];

    /* Cached DP link settings */
    uint32_t PortIndex;
    uint32_t LinkRateEnum;    /* ASI_DCPDPTX_LINK_RATE_* */
    uint32_t LinkRateMbps;
    uint32_t ActiveLanes;
    uint32_t MaxLanes;
    uint8_t  DriveVolt[4];
    uint8_t  DrivePre[4];
    BOOLEAN  DownSpread;

    /* Raw timing/color modes from disp0-service */
    uint8_t  RawTimingModes[APPLE_DISPEXT_MAX_MODES][ASI_DCP_TIMING_MODE_SIZE];
    uint32_t TimingModeCount;
    uint8_t  RawColorModes[APPLE_DISPEXT_MAX_COLORS][ASI_DCP_COLOR_MODE_SIZE];
    uint32_t ColorModeCount;
    uint32_t ActiveTimingIdx;
    uint32_t ActiveColorIdx;
    uint32_t LayerFmt;
    uint32_t LayerColorspace;
    uint32_t LayerEotf;
    uint32_t UseSetSurface;
    /* DualBootM4 (J773G): colour selection asked for over SET_COLOR_CFG. */
    uint32_t ColorOverride;      /* explicit colour index, valid when ColorOverrideSet */
    BOOLEAN  ColorOverrideSet;
    BOOLEAN  HdrWanted;          /* prefer a 10-bit HDR colour mode for the timing */

    /* Double-buffered linear BGRA scanout in the board's dispext DART, SID 0 */
    DISPEXT_DMA_BUF Fb[DISPEXT_FB_COUNT];
    uint32_t FrontFb;

    /* Background worker thread */
    HANDLE   WorkerThread;
    KEVENT   StopEvent;
    KEVENT   ReconnectEvent;
    volatile LONG Stopping;

    /* Public telemetry snapshot */
    APPLE_DISPEXT_STATUS Status;
} DISPEXT_CONTEXT, *PDISPEXT_CONTEXT;

WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(DISPEXT_CONTEXT, DispExtGetContext)

typedef struct _DISPEXT_FILE {
    volatile LONG Closing;
} DISPEXT_FILE;
WDF_DECLARE_CONTEXT_TYPE_WITH_NAME(DISPEXT_FILE, DispExtGetFile)

static BOOLEAN DispExtLock(PDISPEXT_CONTEXT Ctx, ULONG Ms)
{
    LARGE_INTEGER Timeout;
    Timeout.QuadPart = -(LONGLONG)Ms * 10000;
    return KeWaitForSingleObject(&Ctx->Lock, Executive, KernelMode, FALSE, &Timeout) == STATUS_SUCCESS;
}

/* -------------------------------------------------------------------------
 * Helpers: delays, cache maintenance, contiguous 16 KiB DMA allocation
 * ------------------------------------------------------------------------- */

static VOID DispExtSleepMs(_In_ ULONG Milliseconds)
{
    LARGE_INTEGER Interval;
    Interval.QuadPart = -((LONGLONG)Milliseconds * 10000LL);
    KeDelayExecutionThread(KernelMode, FALSE, &Interval);
}

static uint32_t DispExtRateEnumToMbps(uint32_t RateEnum)
{
    switch (RateEnum) {
    case ASI_DCPDPTX_LINK_RATE_RBR:  return 1620u;
    case ASI_DCPDPTX_LINK_RATE_HBR:  return 2700u;
    case ASI_DCPDPTX_LINK_RATE_HBR2: return 5400u;
    case ASI_DCPDPTX_LINK_RATE_HBR3: return 8100u;
    default:                         return 0u;
    }
}

static uint32_t DispExtMbpsToRateEnum(uint32_t Mbps)
{
    if (Mbps >= 8100u) return ASI_DCPDPTX_LINK_RATE_HBR3;
    if (Mbps >= 5400u) return ASI_DCPDPTX_LINK_RATE_HBR2;
    if (Mbps >= 2700u) return ASI_DCPDPTX_LINK_RATE_HBR;
    if (Mbps >= 1620u) return ASI_DCPDPTX_LINK_RATE_RBR;
    return ASI_DCPDPTX_LINK_RATE_HBR2;
}

static int DispExtAllocContigPages(
    _In_ size_t Size,
    _In_ MEMORY_CACHING_TYPE CacheType,
    _Out_ uint8_t **OutCpuVa,
    _Out_ uint64_t **OutPhysPages,
    _Out_ size_t *OutPageCount,
    _Out_ size_t *OutRoundedSize)
{
    PHYSICAL_ADDRESS Low = { 0 };
    PHYSICAL_ADDRESS High;
    PHYSICAL_ADDRESS Boundary = { 0 };
    size_t Rounded;
    size_t AllocSize;
    size_t Pages;
    uint8_t *RawVa;
    uint8_t *AlignedVa;
    uint64_t *PhysArr;
    uint64_t RawPa;
    uint64_t AlignedPa;
    size_t Offset;
    size_t i;

    High.QuadPart = -1LL;
    Rounded = (Size + DISPEXT_DART_PAGE_SIZE - 1u) & ~((size_t)DISPEXT_DART_PAGE_SIZE - 1u);
    if (Rounded == 0) {
        Rounded = DISPEXT_DART_PAGE_SIZE;
    }
    Pages = Rounded / DISPEXT_DART_PAGE_SIZE;
    /* Over-allocate by 16 KiB so we can always align physical address to 16 KiB DART page boundary */
    AllocSize = Rounded + DISPEXT_DART_PAGE_SIZE;

    RawVa = (uint8_t *)MmAllocateContiguousMemorySpecifyCache(
        AllocSize, Low, High, Boundary, CacheType);
    if (RawVa == NULL) {
        return -1;
    }
    RtlZeroMemory(RawVa, AllocSize);

    RawPa = (uint64_t)MmGetPhysicalAddress(RawVa).QuadPart;
    AlignedPa = (RawPa + DISPEXT_DART_PAGE_SIZE - 1u) & ~((uint64_t)DISPEXT_DART_PAGE_SIZE - 1u);
    Offset = (size_t)(AlignedPa - RawPa);
    AlignedVa = RawVa + Offset;

    /* Store RawVa at PhysArr[Pages] so Free can recover it if needed */
    PhysArr = (uint64_t *)ExAllocatePool2(
        POOL_FLAG_NON_PAGED, (Pages + 1u) * sizeof(uint64_t), DISPEXT_TAG);
    if (PhysArr == NULL) {
        MmFreeContiguousMemory(RawVa);
        return -1;
    }

    for (i = 0; i < Pages; i++) {
        PhysArr[i] = AlignedPa + (uint64_t)i * DISPEXT_DART_PAGE_SIZE;
    }
    PhysArr[Pages] = (uint64_t)(uintptr_t)RawVa;

    *OutCpuVa = AlignedVa;
    *OutPhysPages = PhysArr;
    *OutPageCount = Pages;
    *OutRoundedSize = Rounded;
    return 0;
}

static VOID DispExtFreeContigPages(
    _In_opt_ uint8_t *CpuVa,
    _In_opt_ uint64_t *PhysPages,
    _In_ size_t PageCount)
{
    uint8_t *RawVa = CpuVa;
    if (PhysPages != NULL) {
        if (PageCount > 0 && PhysPages[PageCount] != 0) {
            RawVa = (uint8_t *)(uintptr_t)PhysPages[PageCount];
        }
        ExFreePoolWithTag(PhysPages, DISPEXT_TAG);
    }
    if (RawVa != NULL) {
        MmFreeContiguousMemory(RawVa);
    }
}

static NTSTATUS DispExtAllocAndMapDmaBuf(
    _Inout_ struct ntasi_dart_handoff_runtime *Dart,
    _In_ size_t Size,
    _In_ MEMORY_CACHING_TYPE CacheType,
    _Out_ DISPEXT_DMA_BUF *Buf)
{
    int rc;
    RtlZeroMemory(Buf, sizeof(*Buf));
    if (DispExtAllocContigPages(Size, CacheType, &Buf->CpuVa, &Buf->PhysPages,
                                &Buf->PageCount, &Buf->Size) != 0) {
        return STATUS_INSUFFICIENT_RESOURCES;
    }
    rc = ntasi_dart_handoff_map_pages(
        Dart, Buf->PhysPages, Buf->PageCount, &Buf->Iova);
    Buf->MappedLength = Buf->Size;
    if (rc != 0) {
        DispExtFreeContigPages(Buf->CpuVa, Buf->PhysPages, Buf->PageCount);
        RtlZeroMemory(Buf, sizeof(*Buf));
        return STATUS_UNSUCCESSFUL;
    }
    Buf->Mapped = TRUE;
    return STATUS_SUCCESS;
}

/* -------------------------------------------------------------------------
 * Kernel-to-kernel IOCTL client for \Device\AppleTypeC
 * ------------------------------------------------------------------------- */

static NTSTATUS DispExtJ773gLinkIoctl(
    _Inout_ PDISPEXT_CONTEXT Ctx, _In_ ULONG IoControlCode,
    _In_reads_bytes_opt_(InLen) PVOID InBuf, _In_ ULONG InLen,
    _Out_writes_bytes_opt_(OutLen) PVOID OutBuf, _In_ ULONG OutLen);

static NTSTATUS DispExtCallTypeCIoctl(
    _Inout_ PDISPEXT_CONTEXT Ctx,
    _In_ ULONG IoControlCode,
    _In_reads_bytes_opt_(InLen) PVOID InBuf,
    _In_ ULONG InLen,
    _Out_writes_bytes_opt_(OutLen) PVOID OutBuf,
    _In_ ULONG OutLen)
{
    UNICODE_STRING Name;
    OBJECT_ATTRIBUTES Attr;
    IO_STATUS_BLOCK Iosb;
    HANDLE Handle = NULL;
    NTSTATUS Status;

    if (Ctx != NULL && Ctx->Board == DISPEXT_BOARD_J773G) {
        return DispExtJ773gLinkIoctl(Ctx, IoControlCode, InBuf, InLen, OutBuf, OutLen);
    }

    RtlInitUnicodeString(&Name, APPLE_TYPEC_NT_DEVICE_NAME);
    InitializeObjectAttributes(&Attr, &Name, OBJ_CASE_INSENSITIVE | OBJ_KERNEL_HANDLE, NULL, NULL);

    Status = ZwCreateFile(
        &Handle,
        GENERIC_READ | GENERIC_WRITE,
        &Attr,
        &Iosb,
        NULL,
        FILE_ATTRIBUTE_NORMAL,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        FILE_OPEN,
        FILE_SYNCHRONOUS_IO_NONALERT,
        NULL,
        0);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    RtlZeroMemory(&Iosb, sizeof(Iosb));
    Status = ZwDeviceIoControlFile(
        Handle,
        NULL,
        NULL,
        NULL,
        &Iosb,
        IoControlCode,
        InBuf,
        InLen,
        OutBuf,
        OutLen);

    ZwClose(Handle);
    return Status;
}

/* -------------------------------------------------------------------------
 * J773G link layer: LPDPTX PHY (inherit) + HDMI HPD on AOP GPIO 41
 * ------------------------------------------------------------------------- */

static uint32_t DispExtPhyRead32(void *Opaque, enum asi_t6050_bank Bank, uint32_t Offset)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    PUCHAR Base = (Bank == ASI_T6050_BANK_CORE) ? Ctx->PhyCore : Ctx->PhyDptx;
    SIZE_T Size = (Bank == ASI_T6050_BANK_CORE) ? T8132_PHY_CORE_SIZE : T8132_PHY_DPTX_SIZE;
    if (Base == NULL || Offset > Size - sizeof(ULONG) || (Offset & 3u) != 0u) {
        return 0u;
    }
    return READ_REGISTER_ULONG((volatile ULONG *)(Base + Offset));
}

/*
 * aura adt_gpio_pin_sample (MIT): 1 asserted, 0 not, -1 when the pin is not an input whose
 * level can be read (output mode, muxed to a peripheral, input stage off). Active high per the
 * ADT control word of function-hdmi_hpd (0x100).
 */
static int DispExtJ773gHpd(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    ULONG Cfg;
    if (Ctx->HpdReg == NULL) {
        return -1;
    }
    Cfg = READ_REGISTER_ULONG((volatile ULONG *)Ctx->HpdReg);
    Ctx->Status.HpdPinRaw = Cfg;
    if (((Cfg >> 1) & 7u) == 1u || ((Cfg >> 5) & 3u) != 0u || (Cfg & (1u << 9)) == 0u) {
        return -1;
    }
    return (Cfg & 1u) ? 1 : 0;
}

static NTSTATUS DispExtJ773gLinkIoctl(
    _Inout_ PDISPEXT_CONTEXT Ctx, _In_ ULONG IoControlCode,
    _In_reads_bytes_opt_(InLen) PVOID InBuf, _In_ ULONG InLen,
    _Out_writes_bytes_opt_(OutLen) PVOID OutBuf, _In_ ULONG OutLen)
{
    switch (IoControlCode) {
    case IOCTL_APPLE_TYPEC_DP_GET_STATE: {
        APPLE_TYPEC_DP_STATE_RESPONSE *Resp = (APPLE_TYPEC_DP_STATE_RESPONSE *)OutBuf;
        struct asi_t6050_state St;
        int Hpd;
        if (Resp == NULL || OutLen < sizeof(*Resp)) {
            return STATUS_BUFFER_TOO_SMALL;
        }
        RtlZeroMemory(Resp, sizeof(*Resp));
        Hpd = DispExtJ773gHpd(Ctx);
        Resp->DpConn = (Hpd == 1) ? 1u : 0u;
        Resp->AuxOn = 1u;
        if (asi_t6050_read_state(&Ctx->Phy, &St) == ASI_T6050_OK) {
            Resp->MaxLanes = St.lanes;
            Resp->LinkRateMbps = St.rate_mbps;
            Resp->XbarLinkUp = (St.core_powered && St.pll_locked && St.pclk_on) ? 1u : 0u;
            Resp->XbarState = St.source_select;
            Resp->RegPclkStatus = St.dptx_2200;
        }
        return STATUS_SUCCESS;
    }
    case IOCTL_APPLE_TYPEC_DP_SET_RATE: {
        const APPLE_TYPEC_DP_RATE_REQUEST *Req = (const APPLE_TYPEC_DP_RATE_REQUEST *)InBuf;
        if (Req == NULL || InLen < sizeof(*Req)) {
            return STATUS_INVALID_PARAMETER;
        }
        /* 0 = "release the link" at teardown: the inherited link stays as it is */
        if (Req->LinkRateMbps == 0u) {
            return STATUS_SUCCESS;
        }
        if (asi_t6050_reconfigure(&Ctx->Phy, FALSE, 0u, TRUE, Req->LinkRateMbps) != ASI_T6050_OK) {
            Ctx->LinkRefusals++;
            Ctx->Status.LinkRefusals = Ctx->LinkRefusals;
            return STATUS_NOT_SUPPORTED;
        }
        return STATUS_SUCCESS;
    }
    case IOCTL_APPLE_TYPEC_DP_SET_DRIVE:
        /* recorded by the caller; the boot chain's levels stay on the PHY */
        return STATUS_SUCCESS;
    case IOCTL_APPLE_TYPEC_DP_XBAR_LINK:
        /* the crossbar route dispext0 -> lpdptx is the boot chain's and is kept */
        return STATUS_SUCCESS;
    default:
        return STATUS_INVALID_DEVICE_REQUEST;
    }
}

/* -------------------------------------------------------------------------
 * ASC / RTKit / AFK / iBoot callbacks
 * ------------------------------------------------------------------------- */

static uint32_t DispExtAscCpuRead32(void *Opaque, uint32_t Offset)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    return READ_REGISTER_ULONG((volatile ULONG *)(Ctx->CoprocBase + Offset));
}

static void DispExtAscCpuWrite32(void *Opaque, uint32_t Offset, uint32_t Value)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    WRITE_REGISTER_ULONG((volatile ULONG *)(Ctx->CoprocBase + Offset), Value);
}

static uint32_t DispExtAscMboxRead32(void *Opaque, uint32_t Offset)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    uint32_t Val = READ_REGISTER_ULONG((volatile ULONG *)(Ctx->CoprocBase + Ctx->MboxOff + Offset));
    if (Offset == NTASI_ASC_MBOX_I2A_CONTROL && (Val & NTASI_ASC_MBOX_CONTROL_EMPTY) != 0u) {
        KeStallExecutionProcessor(5u);
    }
    return Val;
}

static uint64_t DispExtAscMboxRead64(void *Opaque, uint32_t Offset)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    return READ_REGISTER_ULONG64((volatile ULONG64 *)(Ctx->CoprocBase + Ctx->MboxOff + Offset));
}

static void DispExtAscMboxWrite64(void *Opaque, uint32_t Offset, uint64_t Value)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    WRITE_REGISTER_ULONG64((volatile ULONG64 *)(Ctx->CoprocBase + Ctx->MboxOff + Offset), Value);
}

static void DispExtAscMboxWritePair(void *Opaque, uint32_t Offset, uint64_t Lo, uint64_t Hi)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    PUCHAR Base = Ctx->CoprocBase + Ctx->MboxOff + Offset;
    WRITE_REGISTER_ULONG64((volatile ULONG64 *)Base, Lo);
    WRITE_REGISTER_ULONG64((volatile ULONG64 *)(Base + 8u), Hi);
}

static void DispExtAscService(void *Opaque)
{
    UNREFERENCED_PARAMETER(Opaque);
    KeStallExecutionProcessor(10u);
}

static int DispExtRtkitAllocPages(
    void *Opaque, uint8_t Endpoint, size_t Size, size_t Alignment,
    struct asi_dcp_rtkit_page_allocation *Alloc)
{
    uint8_t *Va = NULL;
    uint64_t *Phys = NULL;
    size_t Pages = 0, Rounded = 0;
    UNREFERENCED_PARAMETER(Opaque);
    UNREFERENCED_PARAMETER(Endpoint);
    UNREFERENCED_PARAMETER(Alignment);

    if (DispExtAllocContigPages(Size, MmNonCached, &Va, &Phys, &Pages, &Rounded) != 0) {
        return -1;
    }
    Alloc->cpu_address = Va;
    Alloc->size = Rounded;
    Alloc->physical_pages = Phys;
    Alloc->page_count = Pages;
    Alloc->cookie = Phys;
    return 0;
}

static void DispExtRtkitReleasePages(
    void *Opaque, uint8_t Endpoint,
    struct asi_dcp_rtkit_page_allocation *Alloc)
{
    UNREFERENCED_PARAMETER(Opaque);
    UNREFERENCED_PARAMETER(Endpoint);
    DispExtFreeContigPages(Alloc->cpu_address, (uint64_t *)Alloc->cookie, Alloc->page_count);
    RtlZeroMemory(Alloc, sizeof(*Alloc));
}

/* Terminal: Windows cannot cold-start this DCP again (no CPU_CONTROL write, no reset), so
 * a crash keeps State=ERROR, RECONNECT sends nothing and the IddCx monitor departs. */
static void DispExtRtkitCrashed(
    void *Opaque, const struct ntasi_rtkit_shared_buffer *Crashlog)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    UNREFERENCED_PARAMETER(Crashlog);
    Ctx->Crashed = TRUE;
    Ctx->Status.State = APPLE_DISPEXT_STATE_ERROR;
    Ctx->Status.LastError = DISPEXT_ERR_CRASHED;
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        KdPrintEx((DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "AppleDisplayExt: dcpext0 (J773g HDMI) CRASHED\n"));
    } else {
        KdPrintEx((DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL, "AppleDisplayExt: dcpext%u CRASHED\n",
                   Ctx->PortIndex));
    }
}

static int DispExtAfkAllocPages(
    void *Opaque, size_t Size, size_t Alignment,
    struct asi_dcp_afk_page_allocation *Alloc)
{
    uint8_t *Va = NULL;
    uint64_t *Phys = NULL;
    size_t Pages = 0, Rounded = 0;
    UNREFERENCED_PARAMETER(Opaque);
    UNREFERENCED_PARAMETER(Alignment);

    if (DispExtAllocContigPages(Size, MmNonCached, &Va, &Phys, &Pages, &Rounded) != 0) {
        return -1;
    }
    Alloc->cpu_address = Va;
    Alloc->size = Rounded;
    Alloc->physical_pages = Phys;
    Alloc->page_count = Pages;
    Alloc->cookie = Phys;
    return 0;
}

static void DispExtAfkReleasePages(
    void *Opaque, struct asi_dcp_afk_page_allocation *Alloc)
{
    UNREFERENCED_PARAMETER(Opaque);
    DispExtFreeContigPages(Alloc->cpu_address, (uint64_t *)Alloc->cookie, Alloc->page_count);
    RtlZeroMemory(Alloc, sizeof(*Alloc));
}

static int DispExtAfkSend(void *Opaque, uint8_t Endpoint, uint64_t Payload)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    return ntasi_rtkit_runtime_send_application(&Ctx->Rtkit.rtkit, Endpoint, Payload);
}

static void DispExtMemoryBarrier(void *Opaque)
{
    UNREFERENCED_PARAMETER(Opaque);
    KeMemoryBarrier();
}

static int DispExtIbootAllocPages(
    void *Opaque, size_t Size, size_t Alignment,
    struct asi_dcp_iboot_page_allocation *Alloc)
{
    uint8_t *Va = NULL;
    uint64_t *Phys = NULL;
    size_t Pages = 0, Rounded = 0;
    UNREFERENCED_PARAMETER(Opaque);
    UNREFERENCED_PARAMETER(Alignment);

    if (DispExtAllocContigPages(Size, MmNonCached, &Va, &Phys, &Pages, &Rounded) != 0) {
        return -1;
    }
    Alloc->cpu_address = Va;
    Alloc->size = Rounded;
    Alloc->physical_pages = Phys;
    Alloc->page_count = Pages;
    Alloc->cookie = Phys;
    return 0;
}

static void DispExtIbootReleasePages(
    void *Opaque, struct asi_dcp_iboot_page_allocation *Alloc)
{
    UNREFERENCED_PARAMETER(Opaque);
    DispExtFreeContigPages(Alloc->cpu_address, (uint64_t *)Alloc->cookie, Alloc->page_count);
    RtlZeroMemory(Alloc, sizeof(*Alloc));
}

/* Forward declaration for pump */
static int DispExtPumpOnce(void *Opaque);

/* -------------------------------------------------------------------------
 * AFKV2 (Firmware 27.x / H17P / T8142) minimal wire codec (MIT)
 * ------------------------------------------------------------------------- */

#define DISPEXT_AFKV2_HDR_SIZE      24u
#define DISPEXT_AFKV2_CMD_SIZE      8u
#define DISPEXT_AFKV2_OOB_SIZE      24u
#define DISPEXT_AFKV2_CAT_REPORT    0u
#define DISPEXT_AFKV2_CAT_COMMAND   1u
#define DISPEXT_AFKV2_CAT_RESPONSE  2u
#define DISPEXT_AFKV2_TYPE_ANNOUNCE 0x11u
#define DISPEXT_AFKV2_TYPE_OPEN     0x12u
#define DISPEXT_AFKV2_TYPE_STD_SVC  0xc0u

typedef struct _DISPEXT_AFKV2_FRAME {
    uint8_t  Seq;
    uint16_t Iface;
    uint64_t Token;
    uint8_t  Type;
    uint8_t  Category;
    uint16_t Flags;
    const uint8_t *Payload;
    size_t   PayloadSize;
} DISPEXT_AFKV2_FRAME;

static uint16_t DispExtGet16(const uint8_t *p) { return (uint16_t)p[0] | ((uint16_t)p[1] << 8); }
static uint32_t DispExtGet32(const uint8_t *p) { return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24); }
static uint64_t DispExtGet64(const uint8_t *p) { return (uint64_t)DispExtGet32(p) | ((uint64_t)DispExtGet32(p + 4) << 32); }
static void DispExtPut16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void DispExtPut32(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24); }
static void DispExtPut64(uint8_t *p, uint64_t v) { DispExtPut32(p, (uint32_t)v); DispExtPut32(p + 4, (uint32_t)(v >> 32)); }

static BOOLEAN DispExtAfkV2DecodeFrame(const uint8_t *Buf, size_t Size, DISPEXT_AFKV2_FRAME *Out)
{
    uint32_t Len;
    if (Buf == NULL || Out == NULL || Size < DISPEXT_AFKV2_HDR_SIZE) return FALSE;
    Len = DispExtGet32(Buf + 4u);
    if (Len < 16u || Len > Size - 8u || Buf[17] > DISPEXT_AFKV2_CAT_RESPONSE) return FALSE;
    Out->Seq = Buf[0];
    Out->Iface = DispExtGet16(Buf + 2u);
    Out->Token = DispExtGet64(Buf + 8u);
    Out->Type = Buf[16];
    Out->Category = Buf[17];
    Out->Flags = DispExtGet16(Buf + 18u);
    Out->Payload = Buf + DISPEXT_AFKV2_HDR_SIZE;
    Out->PayloadSize = (size_t)(Len - 16u);
    return TRUE;
}

static size_t DispExtAfkV2EncodeFrame(
    uint8_t *Out, size_t Cap, uint8_t Seq, uint16_t Iface, uint64_t Token,
    uint8_t Type, uint8_t Category, uint16_t Flags,
    const void *Payload, size_t PayloadSize)
{
    if (Cap < DISPEXT_AFKV2_HDR_SIZE + PayloadSize) return 0;
    if (PayloadSize > 0 && Payload != NULL) {
        RtlMoveMemory(Out + DISPEXT_AFKV2_HDR_SIZE, Payload, PayloadSize);
    }
    RtlZeroMemory(Out, DISPEXT_AFKV2_HDR_SIZE);
    Out[0] = Seq;
    DispExtPut16(Out + 2u, Iface);
    DispExtPut32(Out + 4u, (uint32_t)(PayloadSize + 16u));
    DispExtPut64(Out + 8u, Token);
    Out[16] = Type;
    Out[17] = Category;
    DispExtPut16(Out + 18u, Flags);
    return DISPEXT_AFKV2_HDR_SIZE + PayloadSize;
}

static VOID DispExtAfkV2SendOpen(
    struct asi_dcp_afk_transport *Afk, uint16_t *SeqPtr, uint16_t Iface)
{
    uint8_t Buf[DISPEXT_AFKV2_HDR_SIZE];
    size_t Len = DispExtAfkV2EncodeFrame(
        Buf, sizeof(Buf), (uint8_t)((*SeqPtr)++), Iface, 0ULL,
        DISPEXT_AFKV2_TYPE_OPEN, DISPEXT_AFKV2_CAT_REPORT, 1u, NULL, 0u);
    if (Len > 0) {
        (void)asi_dcp_afk_transport_tx(Afk, 0u, 0u, Buf, (uint32_t)Len);
    }
}

/* -------------------------------------------------------------------------
 * EP 0x2a (dcpdptx-port-epic:0) AP callback handler + service call client
 * ------------------------------------------------------------------------- */

/* J773G, INHERIT: the trained lane count is the only answer. Any other request, 0 included
 * (the firmware asks for 0 then 4 while it trains), is refused, counted and visible in
 * STATUS.LinkRefusals; a commit that sees the count move fails and restores (DX-21). */
static uint32_t DispExtJ773gLaneRequest(_Inout_ PDISPEXT_CONTEXT Ctx, _In_ uint64_t Lanes)
{
    if (Lanes > 0xFFFFFFFFull ||
        asi_t6050_reconfigure(&Ctx->Phy, TRUE, (uint32_t)Lanes, FALSE, 0u) != ASI_T6050_OK) {
        Ctx->LinkRefusals++;
        Ctx->Status.LinkRefusals = Ctx->LinkRefusals;
        return DISPEXT_KIO_UNSUPPORTED;
    }
    return 0u;
}

static VOID DispExtHandleDptxApCall(
    _Inout_ PDISPEXT_CONTEXT Ctx,
    _Inout_ struct asi_dcp_afk_transport *Afk,
    _In_ uint32_t Channel,
    _In_ uint16_t SubSeq,
    _In_ BOOLEAN IsV2,
    _In_ uint64_t V2Token,
    _In_ uint8_t V2CmdId,
    _In_reads_bytes_(PayloadLen) const uint8_t *Payload,
    _In_ size_t PayloadLen)
{
    uint32_t Unk0 = 0, Unk1 = 0, CallType = 0, CallLen = 0, CallMagic = 0;
    uint16_t Group = 0;
    const uint8_t *CallBody;
    size_t CallBodyLen;
    uint8_t ReplyBody[256];
    size_t ReplyBodyLen;
    uint8_t ReplyPayload[384];
    size_t ReplyPayloadLen = 0;
    uint8_t AckBuf[512];
    size_t AckLen = 0;
    uint32_t RateEnum = 0;
    uint64_t Lanes = 0;
    APPLE_TYPEC_DP_STATE_REQUEST StateReq;
    APPLE_TYPEC_DP_STATE_RESPONSE StateResp;
    APPLE_TYPEC_DP_RATE_REQUEST RateReq;
    APPLE_TYPEC_DP_DRIVE_REQUEST DriveReq;
    APPLE_TYPEC_DP_XBAR_REQUEST XbarReq;
    NTSTATUS St;
    uint32_t Refuse = 0u;   /* IOReturn put in the reply's first word (aura afkv2 inline) */

    if (IsV2) {
        if (PayloadLen < 64u) {
            return;
        }
        Group = DispExtGet16(Payload + 2u);
        CallType = DispExtGet32(Payload + 4u);
        CallLen = DispExtGet32(Payload + 8u);
        CallMagic = DispExtGet32(Payload + 12u);
        if (CallMagic != ASI_DCPDPTX_SVC_CALL_MAGIC) {
            return;
        }
        CallBody = Payload + 64u;
        CallBodyLen = PayloadLen - 64u;
    } else {
        if (PayloadLen < ASI_DCPDPTX_APCALL_HDR_SIZE) {
            return;
        }
        if (asi_dcpdptx_apcall_hdr_parse(Payload, &Unk0, &Unk1, &CallType, &CallLen, &CallMagic) != ASI_DCPDPTX_OK) {
            return;
        }
        CallBody = Payload + ASI_DCPDPTX_APCALL_HDR_SIZE;
        CallBodyLen = PayloadLen - ASI_DCPDPTX_APCALL_HDR_SIZE;
    }

    Ctx->Status.DptxApCallCount++;
    if (!Ctx->Fb[0].Mapped && Ctx->Status.DptxApCallCount <= 8u) {
        Ctx->Status.FbIova[0] |= ((uint64_t)(CallType & 0xFFu)) << ((Ctx->Status.DptxApCallCount - 1u) * 8u);
    }
    if (CallLen > sizeof(ReplyBody)) {
        CallLen = sizeof(ReplyBody);
    }

    /* Default: echo request body with retcode=0 (matching m1n1 ECHO_ACK) */
    RtlZeroMemory(ReplyBody, sizeof(ReplyBody));
    ReplyBodyLen = (CallLen > 0) ? CallLen : CallBodyLen;
    if (ReplyBodyLen > sizeof(ReplyBody)) {
        ReplyBodyLen = sizeof(ReplyBody);
    }
    if (CallBodyLen > 0 && ReplyBodyLen > 0) {
        size_t CopyLen = (CallBodyLen < ReplyBodyLen) ? CallBodyLen : ReplyBodyLen;
        RtlCopyMemory(ReplyBody, CallBody, CopyLen);
    }
    if (ReplyBodyLen >= 4u) {
        RtlZeroMemory(ReplyBody, 4u);
    }

    KdPrintEx((DPFLTR_IHVDRIVER_ID, DPFLTR_INFO_LEVEL,
               "AppleDisplayExt: DPTX AP call type=%u len=%u bodyLen=%Iu\n",
               CallType, CallLen, CallBodyLen));

    if (Group == 0u) switch (CallType) {
    case ASI_DCPDPTX_APCALL_ACTIVATE:
        RtlZeroMemory(&StateReq, sizeof(StateReq));
        RtlZeroMemory(&StateResp, sizeof(StateResp));
        StateReq.PortIndex = Ctx->PortIndex;
        St = DispExtCallTypeCIoctl(Ctx,
            IOCTL_APPLE_TYPEC_DP_GET_STATE,
            &StateReq, sizeof(StateReq),
            &StateResp, sizeof(StateResp));
        if (NT_SUCCESS(St)) {
            Ctx->MaxLanes = (StateResp.MaxLanes >= 2u && StateResp.MaxLanes <= 4u) ? StateResp.MaxLanes : 2u;
            if (Ctx->Board == DISPEXT_BOARD_J773G && StateResp.MaxLanes >= 1u && StateResp.MaxLanes <= 4u) {
                Ctx->MaxLanes = StateResp.MaxLanes;
                Ctx->ActiveLanes = StateResp.MaxLanes;
            }
            if (StateResp.LinkRateMbps != 0u) {
                Ctx->LinkRateMbps = StateResp.LinkRateMbps;
                Ctx->LinkRateEnum = DispExtMbpsToRateEnum(StateResp.LinkRateMbps);
            }
        }
        /* Bring up DPXBAR + AUX + AUSPLL at initial rate */
        RtlZeroMemory(&RateReq, sizeof(RateReq));
        RateReq.PortIndex = Ctx->PortIndex;
        RateReq.LinkRateMbps = (Ctx->LinkRateMbps != 0u) ? Ctx->LinkRateMbps : 5400u;
        RateReq.BringXbarUp = 1u;
        Ctx->Status.LinkRateMbps = RateReq.LinkRateMbps;
        Ctx->Status.ActiveLanes  = Ctx->ActiveLanes ? Ctx->ActiveLanes : (Ctx->MaxLanes ? Ctx->MaxLanes : 2u);
        (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_SET_RATE, &RateReq, sizeof(RateReq), NULL, 0);
        break;

    case ASI_DCPDPTX_APCALL_DEACTIVATE:
        RtlZeroMemory(&XbarReq, sizeof(XbarReq));
        XbarReq.PortIndex = Ctx->PortIndex;
        XbarReq.Up = 0u;
        (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_XBAR_LINK, &XbarReq, sizeof(XbarReq), NULL, 0);
        break;

    case ASI_DCPDPTX_APCALL_GET_MAX_DRIVE_SETTINGS:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_MAX_DRIVE_SETTINGS_SIZE) {
            asi_dcpdptx_apcall_max_drive_settings_pack(0u, 3u, 3u, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_MAX_DRIVE_SETTINGS_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_SET_DRIVE_SETTINGS:
        /* Firmware 27.2: lane_count at +16 or +0; entries (12 bytes each: {type, volt, pre}) at +32 */
        if (CallBodyLen >= 32u + 12u) {
            uint32_t LaneCnt = Ctx->ActiveLanes ? Ctx->ActiveLanes : 2u;
            uint32_t i;
            if (LaneCnt > 4u) LaneCnt = 4u;
            RtlZeroMemory(&DriveReq, sizeof(DriveReq));
            DriveReq.PortIndex = Ctx->PortIndex;
            DriveReq.LaneCount = LaneCnt;
            for (i = 0; i < LaneCnt && (32u + (i + 1u) * 12u) <= CallBodyLen; i++) {
                uint32_t Volt = 0, Pre = 0;
                RtlCopyMemory(&Volt, CallBody + 32u + i * 12u + 4u, 4u);
                RtlCopyMemory(&Pre,  CallBody + 32u + i * 12u + 8u, 4u);
                if (Volt > 3u) Volt = 3u;
                if (Pre > 3u) Pre = 3u;
                Ctx->DriveVolt[i] = (uint8_t)Volt;
                Ctx->DrivePre[i]  = (uint8_t)Pre;
                DriveReq.Voltage[i] = (uint8_t)Volt;
                DriveReq.PreEmph[i] = (uint8_t)Pre;
            }
            (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_SET_DRIVE, &DriveReq, sizeof(DriveReq), NULL, 0);
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_DRIVE_SETTINGS:
        /* Firmware 27.2: lane count at +0, IOReturn status (0) at +16, 12-byte entries at +32 */
        if (ReplyBodyLen >= 32u + 4u * 12u) {
            uint32_t LaneCnt = Ctx->ActiveLanes ? Ctx->ActiveLanes : 2u;
            uint32_t Zero = 0u;
            uint32_t i;
            if (LaneCnt > 4u) LaneCnt = 4u;
            RtlZeroMemory(ReplyBody, ReplyBodyLen);
            RtlCopyMemory(ReplyBody + 0u, &LaneCnt, 4u);
            RtlCopyMemory(ReplyBody + 16u, &Zero, 4u);
            for (i = 0; i < LaneCnt; i++) {
                uint32_t Type = 0u;
                uint32_t Volt = Ctx->DriveVolt[i];
                uint32_t Pre  = Ctx->DrivePre[i];
                RtlCopyMemory(ReplyBody + 32u + i * 12u + 0u, &Type, 4u);
                RtlCopyMemory(ReplyBody + 32u + i * 12u + 4u, &Volt, 4u);
                RtlCopyMemory(ReplyBody + 32u + i * 12u + 8u, &Pre,  4u);
            }
        }
        break;

    case ASI_DCPDPTX_APCALL_WILL_CHANGE_LINK_CONFIG:
        RtlZeroMemory(&XbarReq, sizeof(XbarReq));
        XbarReq.PortIndex = Ctx->PortIndex;
        XbarReq.Up = 0u;
        (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_XBAR_LINK, &XbarReq, sizeof(XbarReq), NULL, 0);
        break;

    case ASI_DCPDPTX_APCALL_DID_CHANGE_LINK_CONFIG:
        RtlZeroMemory(&XbarReq, sizeof(XbarReq));
        XbarReq.PortIndex = Ctx->PortIndex;
        XbarReq.Up = 1u;
        (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_XBAR_LINK, &XbarReq, sizeof(XbarReq), NULL, 0);
        DispExtSleepMs(15u);
        break;

    case ASI_DCPDPTX_APCALL_GET_MAX_LINK_RATE:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LINK_RATE_SIZE) {
            asi_dcpdptx_apcall_link_rate_pack(0u, ASI_DCPDPTX_LINK_RATE_HBR3, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LINK_RATE_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_LINK_RATE:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LINK_RATE_SIZE) {
            asi_dcpdptx_apcall_link_rate_pack(0u, Ctx->LinkRateEnum, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LINK_RATE_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_SET_LINK_RATE:
        if (CallBodyLen >= ASI_DCPDPTX_APCALL_LINK_RATE_SIZE &&
            asi_dcpdptx_apcall_link_rate_parse(CallBody, NULL, &RateEnum) == ASI_DCPDPTX_OK) {
            uint32_t Mbps = DispExtRateEnumToMbps(RateEnum);
            if (Mbps != 0u) {
                RtlZeroMemory(&RateReq, sizeof(RateReq));
                RateReq.PortIndex = Ctx->PortIndex;
                RateReq.LinkRateMbps = Mbps;
                RateReq.BringXbarUp = 1u;
                St = DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_SET_RATE, &RateReq, sizeof(RateReq), NULL, 0);
                if (Ctx->Board == DISPEXT_BOARD_J773G && !NT_SUCCESS(St)) {
                    Refuse = DISPEXT_KIO_UNSUPPORTED; /* the trained link is the only one */
                } else {
                    Ctx->LinkRateEnum = RateEnum;
                    Ctx->LinkRateMbps = Mbps;
                    Ctx->Status.LinkRateMbps = Mbps;
                }
            }
        }
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LINK_RATE_SIZE) {
            asi_dcpdptx_apcall_link_rate_pack(0u, Ctx->LinkRateEnum, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LINK_RATE_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_MAX_LANE_COUNT:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE) {
            asi_dcpdptx_apcall_lane_count_pack(0u, (uint64_t)(Ctx->MaxLanes ? Ctx->MaxLanes : 2u), ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_ACTIVE_LANE_COUNT:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE) {
            asi_dcpdptx_apcall_lane_count_pack(0u, (uint64_t)(Ctx->ActiveLanes ? Ctx->ActiveLanes : 2u), ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_SET_ACTIVE_LANE_COUNT:
        if (CallBodyLen >= ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE &&
            asi_dcpdptx_apcall_lane_count_parse(CallBody, NULL, &Lanes) == ASI_DCPDPTX_OK) {
            if (Ctx->Board == DISPEXT_BOARD_J773G) {
                Refuse = DispExtJ773gLaneRequest(Ctx, Lanes);
            } else if (Lanes >= 1u && Lanes <= 4u) {
                Ctx->ActiveLanes = (uint32_t)Lanes;
                Ctx->Status.ActiveLanes = (uint32_t)Lanes;
            }
        }
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE) {
            asi_dcpdptx_apcall_lane_count_pack(0u, (uint64_t)Ctx->ActiveLanes, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_LANE_COUNT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_SUPPORTS_DOWN_SPREAD:
    case ASI_DCPDPTX_APCALL_GET_DOWN_SPREAD:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_SUPPORT_SIZE) {
            asi_dcpdptx_apcall_support_pack(0u, 0u, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_SUPPORT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_SUPPORTS_LANE_MAPPING:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_SUPPORT_SIZE) {
            asi_dcpdptx_apcall_support_pack(0u, 0u, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_SUPPORT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_GET_SUPPORTS_HPD:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_SUPPORT_SIZE) {
            asi_dcpdptx_apcall_support_pack(0u, 1u, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_SUPPORT_SIZE;
        }
        break;

    case ASI_DCPDPTX_APCALL_SET_TILED_DISPLAY_HINTS:
        if (ReplyBodyLen >= ASI_DCPDPTX_APCALL_TILED_SIZE) {
            asi_dcpdptx_apcall_tiled_reply_pack(ASI_DCPDPTX_TILED_RETCODE_UNSUPPORTED, ReplyBody);
            ReplyBodyLen = ASI_DCPDPTX_APCALL_TILED_SIZE;
        }
        break;

    default:
        break;
    }

    /* Firmware 27 on 0x2c: group 1 commands 3 and 4 are link records carrying the firmware's own
     * pointers, returned as given with their result word (at 0 and at 16) and everything past 32
     * cleared (aura dptxport_call_v27, MIT option). */
    if (IsV2 && Group == 1u && (CallType == 3u || CallType == 4u) && Afk != NULL &&
        Afk->afk.endpoint == DISPEXT_EP_DPTX_V27) {
        size_t Result = (CallType == 3u) ? 0u : 16u;
        RtlZeroMemory(ReplyBody, sizeof(ReplyBody));
        if (CallBodyLen > 0) {
            RtlCopyMemory(ReplyBody, CallBody, (CallBodyLen < ReplyBodyLen) ? CallBodyLen : ReplyBodyLen);
        }
        if (ReplyBodyLen >= Result + 4u) {
            RtlZeroMemory(ReplyBody + Result, 4u);
        }
        if (ReplyBodyLen > 32u) {
            RtlZeroMemory(ReplyBody + 32u, ReplyBodyLen - 32u);
        }
    }
    if (Refuse != 0u && ReplyBodyLen >= 4u) {
        DispExtPut32(ReplyBody, Refuse);
    }

    if (IsV2) {
        uint8_t CmdReply[DISPEXT_AFKV2_CMD_SIZE + 64u + sizeof(ReplyBody)];
        size_t OutBodyLen = (CallLen > 0 && CallLen <= sizeof(ReplyBody)) ? CallLen : ReplyBodyLen;
        RtlZeroMemory(CmdReply, DISPEXT_AFKV2_CMD_SIZE + 64u + OutBodyLen);
        CmdReply[0] = 0u;
        CmdReply[1] = V2CmdId;
        DispExtPut32(CmdReply + 4u, 0u);
        RtlCopyMemory(CmdReply + DISPEXT_AFKV2_CMD_SIZE, Payload, 64u);
        DispExtPut32(CmdReply + DISPEXT_AFKV2_CMD_SIZE + 8u, (uint32_t)OutBodyLen);
        if (ReplyBodyLen > 0) {
            size_t CopyLen = (ReplyBodyLen < OutBodyLen) ? ReplyBodyLen : OutBodyLen;
            RtlCopyMemory(CmdReply + DISPEXT_AFKV2_CMD_SIZE + 64u, ReplyBody, CopyLen);
        }
        AckLen = DispExtAfkV2EncodeFrame(
            AckBuf, sizeof(AckBuf), (uint8_t)(Ctx->DptxSeq++), (uint16_t)Channel,
            V2Token, DISPEXT_AFKV2_TYPE_STD_SVC, DISPEXT_AFKV2_CAT_RESPONSE, 0u,
            CmdReply, DISPEXT_AFKV2_CMD_SIZE + 64u + OutBodyLen);
        if (AckLen > 0) {
            (void)asi_dcp_afk_transport_tx(Afk, 0u, 0u, AckBuf, (uint32_t)AckLen);
        }
        return;
    }

    if (asi_dcpdptx_apcall_reply_payload_pack(
            Payload, ReplyBody, ReplyBodyLen,
            ReplyPayload, sizeof(ReplyPayload), &ReplyPayloadLen) != ASI_DCPDPTX_OK) {
        return;
    }

    if (asi_dcpdptx_notify_ack_pack(
            Ctx->DptxSeq++, SubSeq, ReplyPayload, ReplyPayloadLen,
            AckBuf, sizeof(AckBuf), &AckLen) != ASI_DCPDPTX_OK) {
        return;
    }

    (void)asi_dcp_afk_transport_tx(
        Afk, Channel, NTASI_EPIC_TYPE_NOTIFY_ACK, AckBuf, (uint32_t)AckLen);
}

/* An out-of-band AP call (request and reply in firmware memory) is answered "unsupported" with
 * a zero receive length rather than left unanswered, which would stall the firmware (aura
 * afkv2_reject_command). */
static VOID DispExtRejectOobCall(
    _Inout_ PDISPEXT_CONTEXT Ctx, _Inout_ struct asi_dcp_afk_transport *Afk,
    _In_ const DISPEXT_AFKV2_FRAME *Frame)
{
    uint8_t Reply[DISPEXT_AFKV2_CMD_SIZE + DISPEXT_AFKV2_OOB_SIZE];
    uint8_t Buf[DISPEXT_AFKV2_HDR_SIZE + sizeof(Reply)];
    size_t Len;
    RtlZeroMemory(Reply, sizeof(Reply));
    Reply[0] = 1u;
    Reply[1] = Frame->Payload[1];
    DispExtPut32(Reply + 4u, DISPEXT_KIO_UNSUPPORTED);
    if (Frame->PayloadSize >= sizeof(Reply)) {
        RtlCopyMemory(Reply + DISPEXT_AFKV2_CMD_SIZE, Frame->Payload + DISPEXT_AFKV2_CMD_SIZE,
                      DISPEXT_AFKV2_OOB_SIZE);
        DispExtPut32(Reply + DISPEXT_AFKV2_CMD_SIZE + 16u, 0u); /* rxlen */
    }
    Len = DispExtAfkV2EncodeFrame(Buf, sizeof(Buf), (uint8_t)(Ctx->DptxSeq++), Frame->Iface,
                                  Frame->Token, DISPEXT_AFKV2_TYPE_STD_SVC,
                                  DISPEXT_AFKV2_CAT_RESPONSE, 0u, Reply, sizeof(Reply));
    if (Len > 0) {
        (void)asi_dcp_afk_transport_tx(Afk, 0u, 0u, Buf, (uint32_t)Len);
    }
}

static VOID DispExtDrainSystemRx(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    struct ntasi_afk_runtime_entry Entry;

    ULONG Budget = 256u;
    while (Budget-- && asi_dcp_afk_transport_rx_peek(&Ctx->AfkSystem, &Entry) == NTASI_AFK_RUNTIME_DATA_READY) {
        Ctx->SysRxCount++;
        (void)asi_dcp_afk_transport_rx_ack(&Ctx->AfkSystem);
    }
}

static VOID DispExtDrainDptxCtrlRx(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    struct ntasi_afk_runtime_entry Entry;

    ULONG Budget = 256u;
    while (Budget-- && asi_dcp_afk_transport_rx_peek(&Ctx->AfkDptxCtrl, &Entry) == NTASI_AFK_RUNTIME_DATA_READY) {
        DISPEXT_AFKV2_FRAME Frame;
        Ctx->CtrlRxCount++;
        if (DispExtAfkV2DecodeFrame(Entry.payload, Entry.size, &Frame)) {
            if (Ctx->FirstCtrlHdr == 0u) {
                Ctx->FirstCtrlHdr =
                    ((uint64_t)Frame.Iface << 48) |
                    ((uint64_t)Frame.Type << 40) |
                    ((uint64_t)Frame.Category << 32) |
                    (uint32_t)Frame.PayloadSize;
            }
            if (Frame.Category == DISPEXT_AFKV2_CAT_REPORT &&
                Frame.Type == DISPEXT_AFKV2_TYPE_ANNOUNCE &&
                Frame.Iface != 0u) {
                DispExtAfkV2SendOpen(&Ctx->AfkDptxCtrl, &Ctx->CtrlSeq, Frame.Iface);
            }
        }
        (void)asi_dcp_afk_transport_rx_ack(&Ctx->AfkDptxCtrl);
    }
}

static VOID DispExtDrainDptxRxOn(_Inout_ PDISPEXT_CONTEXT Ctx, _Inout_ struct asi_dcp_afk_transport *Afk)
{
    struct ntasi_afk_runtime_entry Entry;

    if (Afk == NULL || Afk->afk.state == 0) {
        return;
    }
    ULONG Budget = 256u;
    while (Budget-- && asi_dcp_afk_transport_rx_peek(Afk, &Entry) == NTASI_AFK_RUNTIME_DATA_READY) {
        DISPEXT_AFKV2_FRAME Frame;
        Ctx->DptxRxCount++;
        if (Entry.channel == 0u && Entry.type == 0u &&
            DispExtAfkV2DecodeFrame(Entry.payload, Entry.size, &Frame)) {
            if (Ctx->FirstDptxHdr == 0u) {
                Ctx->FirstDptxHdr =
                    ((uint64_t)Frame.Iface << 48) |
                    ((uint64_t)Frame.Type << 40) |
                    ((uint64_t)Frame.Category << 32) |
                    (uint32_t)Frame.PayloadSize;
            }
            if (Frame.Category == DISPEXT_AFKV2_CAT_REPORT &&
                Frame.Type == DISPEXT_AFKV2_TYPE_ANNOUNCE &&
                Frame.Iface != 0u) {
                /* Open every announced DPTX port interface on firmware 27.x */
                DispExtAfkV2SendOpen(Afk, &Ctx->DptxSeq, Frame.Iface);
                if (Ctx->DptxAnnounced && Ctx->DptxSvcEp == DISPEXT_EP_DPTX &&
                    Afk->afk.endpoint == DISPEXT_EP_DPTX_V27) {
                    /* both endpoints announce: the 0x2c service is the remote port (aura) */
                    Ctx->DptxAnnounced = FALSE;
                }
                if (!Ctx->DptxAnnounced) {
                    Ctx->DptxSvc = Afk;
                    Ctx->DptxSvcEp = (uint8_t)Afk->afk.endpoint;
                    Ctx->DptxAnnounced = TRUE;
                    Ctx->DptxWireV2 = TRUE;
                    Ctx->DptxChannel = Frame.Iface;
                    if (Frame.PayloadSize >= 8u) {
                        uint64_t Tag = 0;
                        RtlCopyMemory(&Tag, Frame.Payload, sizeof(Tag));
                        Ctx->Status.FbIova[1] = Tag;
                    }
                }
            } else if (Frame.Category == DISPEXT_AFKV2_CAT_COMMAND &&
                       Frame.Type == DISPEXT_AFKV2_TYPE_STD_SVC &&
                       Frame.PayloadSize >= DISPEXT_AFKV2_CMD_SIZE) {
                uint8_t Oob = Frame.Payload[0] & 1u;
                uint8_t CmdId = Frame.Payload[1];
                if (!Oob && Frame.PayloadSize > DISPEXT_AFKV2_CMD_SIZE) {
                    DispExtHandleDptxApCall(
                        Ctx, Afk, Frame.Iface, Frame.Seq, TRUE, Frame.Token, CmdId,
                        Frame.Payload + DISPEXT_AFKV2_CMD_SIZE,
                        Frame.PayloadSize - DISPEXT_AFKV2_CMD_SIZE);
                } else if (Oob) {
                    DispExtRejectOobCall(Ctx, Afk, &Frame);
                }
            } else if (Frame.Category == DISPEXT_AFKV2_CAT_RESPONSE &&
                       Frame.Type == DISPEXT_AFKV2_TYPE_STD_SVC &&
                       Frame.PayloadSize >= DISPEXT_AFKV2_CMD_SIZE &&
                       Afk == (Ctx->DptxSvc != NULL ? Ctx->DptxSvc : &Ctx->AfkDptx) &&
                       Frame.Iface == (uint16_t)Ctx->DptxChannel &&
                       Frame.Payload[1] == Ctx->DptxCmdId && !Ctx->DptxReplyReceived) {
                /* only the reply to the command in flight: a late reply to a timed-out
                 * call (other CmdId) must not complete the next one */
                uint8_t Oob = Frame.Payload[0] & 1u;
                uint32_t Ret = DispExtGet32(Frame.Payload + 4u);
                uint32_t RxSz = 0;
                if (Oob && Frame.PayloadSize >= DISPEXT_AFKV2_CMD_SIZE + DISPEXT_AFKV2_OOB_SIZE) {
                    RxSz = DispExtGet32(Frame.Payload + 24u);
                }
                Ctx->DptxReplyRetcode = Ret;
                Ctx->DptxReplyLen = (RxSz < sizeof(Ctx->DptxReplyData)) ? RxSz : (uint32_t)sizeof(Ctx->DptxReplyData);
                KeMemoryBarrier();
                if (Ctx->DptxReplyLen > 0 && Ctx->DptxRxBuf.CpuVa != NULL) {
                    RtlCopyMemory(Ctx->DptxReplyData, Ctx->DptxRxBuf.CpuVa, Ctx->DptxReplyLen);
                }
                Ctx->DptxReplyReceived = TRUE;
            }
        } else if (Entry.size >= NTASI_EPIC_HDR_SIZE + NTASI_EPIC_SUB_HDR_SIZE) {
            const struct ntasi_epic_sub_hdr *Sub =
                (const struct ntasi_epic_sub_hdr *)(Entry.payload + NTASI_EPIC_HDR_SIZE);
            const uint8_t *Body = Entry.payload + NTASI_EPIC_HDR_SIZE + NTASI_EPIC_SUB_HDR_SIZE;
            size_t BodyLen = Entry.size - (NTASI_EPIC_HDR_SIZE + NTASI_EPIC_SUB_HDR_SIZE);

            if (Entry.type == NTASI_EPIC_TYPE_NOTIFY &&
                Sub->category == NTASI_EPIC_CAT_REPORT &&
                Sub->type == ASI_DCP_EPIC_SUBTYPE_ANNOUNCE) {
                struct asi_dcp_service_announcement Ann;
                if (asi_dcp_service_announcement_parse(Entry.payload, Entry.size, &Ann) == ASI_DCP_SERVICE_OK) {
                    uint64_t Tag = 0;
                    RtlCopyMemory(&Tag, Ann.name, sizeof(Tag));
                    Ctx->Status.FbIova[1] = Tag;
                    if (!Ctx->DptxAnnounced && Ann.unit == 0) {
                        Ctx->DptxAnnounced = TRUE;
                        Ctx->DptxWireV2 = FALSE;
                        Ctx->DptxChannel = Entry.channel;
                        Ctx->DptxSvc = Afk;
                        Ctx->DptxSvcEp = (uint8_t)Afk->afk.endpoint;
                    }
                }
            } else if (Entry.type == NTASI_EPIC_TYPE_NOTIFY &&
                       Sub->category == NTASI_EPIC_CAT_NOTIFY &&
                       Sub->type == ASI_DCPDPTX_EPIC_SUBTYPE_STD_SERVICE) {
                DispExtHandleDptxApCall(Ctx, Afk, Entry.channel, Sub->seq, FALSE, 0ULL, 0u, Body, BodyLen);
            } else if (Entry.type == NTASI_EPIC_TYPE_REPLY &&
                       Sub->category == NTASI_EPIC_CAT_REPLY &&
                       BodyLen >= NTASI_EPIC_CMD_SIZE) {
                struct ntasi_epic_cmd Cmd;
                RtlCopyMemory(&Cmd, Body, sizeof(Cmd));
                Ctx->DptxReplyRetcode = Cmd.retcode;
                Ctx->DptxReplyLen = (Cmd.rxlen < sizeof(Ctx->DptxReplyData)) ? Cmd.rxlen : (uint32_t)sizeof(Ctx->DptxReplyData);
                KeMemoryBarrier();
                if (Ctx->DptxReplyLen > 0 && Ctx->DptxRxBuf.CpuVa != NULL) {
                    RtlCopyMemory(Ctx->DptxReplyData, Ctx->DptxRxBuf.CpuVa, Ctx->DptxReplyLen);
                }
                Ctx->DptxReplyReceived = TRUE;
            }
        }
        (void)asi_dcp_afk_transport_rx_ack(Afk);
    }
}

static VOID DispExtDrainDptxRx(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    DispExtDrainDptxRxOn(Ctx, &Ctx->AfkDptx);
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        DispExtDrainDptxRxOn(Ctx, &Ctx->AfkDptxAlt);
    }
}

static VOID DispExtDrainIbootRx(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    struct ntasi_afk_runtime_entry Entry;

    ULONG Budget = 256u;
    while (Budget-- && asi_dcp_afk_transport_rx_peek(&Ctx->AfkIboot, &Entry) == NTASI_AFK_RUNTIME_DATA_READY) {
        DISPEXT_AFKV2_FRAME Frame;
        if (Entry.channel == 0u && Entry.type == 0u &&
            DispExtAfkV2DecodeFrame(Entry.payload, Entry.size, &Frame)) {
            if (Frame.Category == DISPEXT_AFKV2_CAT_REPORT &&
                Frame.Type == DISPEXT_AFKV2_TYPE_ANNOUNCE &&
                Frame.Iface != 0u) {
                DispExtAfkV2SendOpen(&Ctx->AfkIboot, &Ctx->IbootSeq, Frame.Iface);
                if (!Ctx->IbootAnnounced) {
                    Ctx->IbootAnnounced = TRUE;
                    Ctx->IbootWireV2 = TRUE;
                    Ctx->IbootChannel = Frame.Iface;
                }
            } else if (Frame.Category == DISPEXT_AFKV2_CAT_RESPONSE &&
                       Frame.Type == DISPEXT_AFKV2_TYPE_STD_SVC &&
                       Frame.PayloadSize >= DISPEXT_AFKV2_CMD_SIZE &&
                       Frame.Iface == Ctx->IbootChannel && Frame.Payload[1] == Ctx->IbootCmdId &&
                       !Ctx->IbootReplyReceived) {
                uint8_t Oob = Frame.Payload[0] & 1u;
                uint32_t Ret = DispExtGet32(Frame.Payload + 4u);
                uint32_t RxSz = 0;
                if (Oob && Frame.PayloadSize >= DISPEXT_AFKV2_CMD_SIZE + DISPEXT_AFKV2_OOB_SIZE) {
                    RxSz = DispExtGet32(Frame.Payload + 24u);
                }
                Ctx->IbootReplyRetcode = Ret;
                Ctx->IbootReplyLen = RxSz;
                Ctx->IbootReplyReceived = TRUE;
            }
            (void)asi_dcp_afk_transport_rx_ack(&Ctx->AfkIboot);
        } else {
            /* Legacy AFKv1 EPIC frame: leave queued for asi_dcp_iboot_runtime */
            break;
        }
    }
}

static int DispExtPumpOnce(void *Opaque)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Opaque;
    struct ntasi_asc_message Msg;
    int rc;

    RtlZeroMemory(&Msg, sizeof(Msg));
    rc = asi_dcp_rtkit_transport_service(&Ctx->Rtkit, &Msg);
    if (rc == NTASI_RTKIT_RUNTIME_APP_MESSAGE) {
        if (Msg.endpoint == DISPEXT_EP_SYSTEM) {
            (void)asi_dcp_afk_transport_handle(&Ctx->AfkSystem, Msg.payload);
            DispExtDrainSystemRx(Ctx);
        } else if (Msg.endpoint == DISPEXT_EP_IBOOT) {
            (void)asi_dcp_afk_transport_handle(&Ctx->AfkIboot, Msg.payload);
            DispExtDrainIbootRx(Ctx);
        } else if (Msg.endpoint == DISPEXT_EP_DPTX_CTRL) {
            (void)asi_dcp_afk_transport_handle(&Ctx->AfkDptxCtrl, Msg.payload);
            DispExtDrainDptxCtrlRx(Ctx);
        } else if (Msg.endpoint == Ctx->AfkDptx.afk.endpoint) {
            (void)asi_dcp_afk_transport_handle(&Ctx->AfkDptx, Msg.payload);
            DispExtDrainDptxRx(Ctx);
        } else if (Ctx->Board == DISPEXT_BOARD_J773G && Ctx->AfkDptxAlt.afk.state != 0 &&
                   Msg.endpoint == Ctx->AfkDptxAlt.afk.endpoint) {
            (void)asi_dcp_afk_transport_handle(&Ctx->AfkDptxAlt, Msg.payload);
            DispExtDrainDptxRx(Ctx);
        }
        /* Silently drop 0x2d / other app messages */
        return 0;
    }
    return (rc >= 0) ? 0 : rc;
}

static int DispExtIbootCmd(
    _Inout_ PDISPEXT_CONTEXT Ctx,
    _In_ uint32_t ExpectedOp,
    _In_reads_bytes_(ReqLen) const uint8_t *Req,
    _In_ size_t ReqLen,
    _Out_writes_bytes_opt_(RespCap) uint8_t *Resp,
    _In_ size_t RespCap,
    _Out_opt_ size_t *OutRespLen,
    _In_ BOOLEAN NoResponse)
{
    uint8_t Oob[DISPEXT_AFKV2_CMD_SIZE + DISPEXT_AFKV2_OOB_SIZE];
    uint8_t FrameBuf[DISPEXT_AFKV2_HDR_SIZE + sizeof(Oob)];
    size_t FrameLen;
    uint8_t CmdId;
    ULONG Polls;
    ULONGLONG Start;

    if ((Ctx->Stopping && !Ctx->BootHeld) || Ctx->Crashed)
        return ASI_DCP_IBOOT_RUNTIME_ERR_STATE;
    if (!Ctx->IbootWireV2) {
        if (NoResponse) {
            return asi_dcp_iboot_runtime_command_no_response(&Ctx->Iboot, ExpectedOp, Req, ReqLen);
        }
        return asi_dcp_iboot_runtime_command(&Ctx->Iboot, ExpectedOp, Req, ReqLen, Resp, RespCap, OutRespLen);
    }

    if (!Ctx->IbootAnnounced || Ctx->IbootTxBuf.CpuVa == NULL || Ctx->IbootRxBuf.CpuVa == NULL ||
        Req == NULL || ReqLen == 0 || ReqLen > DISPEXT_OOL_BUF_SIZE) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_STATE;
    }
    if (!NoResponse && (Resp == NULL || OutRespLen == NULL)) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_ARGUMENT;
    }
    if (OutRespLen != NULL) {
        *OutRespLen = 0;
    }

    RtlCopyMemory(Ctx->IbootTxBuf.CpuVa, Req, ReqLen);
    RtlZeroMemory(Ctx->IbootRxBuf.CpuVa, DISPEXT_OOL_BUF_SIZE);
    KeMemoryBarrier();

    Ctx->IbootReplyReceived = FALSE;
    Ctx->IbootReplyRetcode = 0xFFFFFFFFu;
    Ctx->IbootReplyLen = 0;

    CmdId = (uint8_t)((++Ctx->IbootCmdId) & 0xFFu);
    RtlZeroMemory(Oob, sizeof(Oob));
    {
        uint64_t RxIova = NoResponse ? 0ULL : Ctx->IbootRxBuf.Iova;
        uint32_t RxCap  = NoResponse ? 0u   : DISPEXT_OOL_BUF_SIZE;
        Oob[0] = 1u;
        Oob[1] = CmdId;
        DispExtPut32(Oob + 4u, RxCap);
        DispExtPut64(Oob + 8u, RxIova);
        DispExtPut64(Oob + 16u, Ctx->IbootTxBuf.Iova);
        DispExtPut32(Oob + 24u, RxCap);
        DispExtPut32(Oob + 28u, (uint32_t)ReqLen);
    }

    FrameLen = DispExtAfkV2EncodeFrame(
        FrameBuf, sizeof(FrameBuf), (uint8_t)(Ctx->IbootSeq++), (uint16_t)Ctx->IbootChannel,
        0ULL, DISPEXT_AFKV2_TYPE_STD_SVC, DISPEXT_AFKV2_CAT_COMMAND, 0u,
        Oob, sizeof(Oob));
    if (FrameLen == 0 ||
        asi_dcp_afk_transport_tx(&Ctx->AfkIboot, 0u, 0u, FrameBuf, (uint32_t)FrameLen) != NTASI_AFK_OK) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_TRANSPORT;
    }

    Start = KeQueryInterruptTime();
    for (Polls = 0; Polls < 2000u && !Ctx->IbootReplyReceived &&
                    KeQueryInterruptTime() - Start < (ULONGLONG)DISPEXT_CMD_DEADLINE_MS * 10000u;
         Polls++) {
        DispExtPumpOnce(Ctx);
        DispExtDrainIbootRx(Ctx);
        DispExtDrainDptxRx(Ctx);
        if (!Ctx->IbootReplyReceived) {
            if (Polls < 200u) {
                KeStallExecutionProcessor(10u);
            } else {
                DispExtSleepMs(1u);
            }
        }
    }

    if (!Ctx->IbootReplyReceived) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_TIMEOUT;
    }
    if (Ctx->IbootReplyRetcode != 0u) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_FIRMWARE;
    }
    if (NoResponse) {
        return ASI_DCP_IBOOT_RUNTIME_OK;
    }
    if (Ctx->IbootReplyLen < ASI_DCP_IB_RXHDR_SIZE ||
        Ctx->IbootReplyLen > DISPEXT_OOL_BUF_SIZE ||
        Ctx->IbootReplyLen > RespCap) {
        return ASI_DCP_IBOOT_RUNTIME_ERR_RANGE;
    }
    KeMemoryBarrier();
    if (DispExtGet32(Ctx->IbootRxBuf.CpuVa) != ExpectedOp ||
        DispExtGet32(Ctx->IbootRxBuf.CpuVa + 4) != Ctx->IbootReplyLen)
        return ASI_DCP_IBOOT_RUNTIME_ERR_PROTOCOL;
    RtlCopyMemory(Resp, Ctx->IbootRxBuf.CpuVa, Ctx->IbootReplyLen);
    *OutRespLen = Ctx->IbootReplyLen;
    return ASI_DCP_IBOOT_RUNTIME_OK;
}

static NTSTATUS DispExtDptxSvcCall(
    _Inout_ PDISPEXT_CONTEXT Ctx,
    _In_ uint16_t Group,
    _In_ uint32_t Command,
    _In_reads_bytes_opt_(DataLen) const void *Data,
    _In_ size_t DataLen,
    _In_ size_t DataPad,
    _In_ size_t OutLen,
    _In_ size_t OutPad)
{
    size_t TotalTx = 0;
    size_t BufLen;
    struct ntasi_epic_cmd_msg CmdMsg;
    ULONG Polls;
    ULONGLONG Start;

    if (Ctx->Crashed || !Ctx->DptxAnnounced || Ctx->DptxTxBuf.CpuVa == NULL || Ctx->DptxRxBuf.CpuVa == NULL) {
        return STATUS_INVALID_DEVICE_STATE;
    }

    BufLen = asi_dcpdptx_svc_call_buf_len(DataLen, DataPad, OutLen, OutPad);
    if (BufLen > DISPEXT_OOL_BUF_SIZE) {
        return STATUS_BUFFER_OVERFLOW;
    }

    RtlZeroMemory(Ctx->DptxTxBuf.CpuVa, BufLen);
    RtlZeroMemory(Ctx->DptxRxBuf.CpuVa, BufLen);

    if (asi_dcpdptx_svc_call_pack(Group, Command, Data, DataLen, DataPad,
                                  Ctx->DptxTxBuf.CpuVa, DISPEXT_OOL_BUF_SIZE, &TotalTx) != ASI_DCPDPTX_OK) {
        return STATUS_INVALID_PARAMETER;
    }
    KeMemoryBarrier();

    Ctx->DptxReplyReceived = FALSE;
    Ctx->DptxReplyRetcode = 0xFFFFFFFFu;
    Ctx->DptxReplyLen = 0;

    if (Ctx->DptxWireV2) {
        uint8_t Oob[DISPEXT_AFKV2_CMD_SIZE + DISPEXT_AFKV2_OOB_SIZE];
        uint8_t FrameBuf[DISPEXT_AFKV2_HDR_SIZE + sizeof(Oob)];
        size_t FrameLen;
        uint8_t CmdId = (uint8_t)((++Ctx->DptxCmdId) & 0xFFu);

        RtlZeroMemory(Oob, sizeof(Oob));
        Oob[0] = 1u;
        Oob[1] = CmdId;
        DispExtPut32(Oob + 4u, (uint32_t)BufLen);
        DispExtPut64(Oob + 8u, Ctx->DptxRxBuf.Iova);
        DispExtPut64(Oob + 16u, Ctx->DptxTxBuf.Iova);
        DispExtPut32(Oob + 24u, (uint32_t)BufLen);
        DispExtPut32(Oob + 28u, (uint32_t)BufLen);

        FrameLen = DispExtAfkV2EncodeFrame(
            FrameBuf, sizeof(FrameBuf), (uint8_t)(Ctx->DptxSeq++), (uint16_t)Ctx->DptxChannel,
            0ULL, DISPEXT_AFKV2_TYPE_STD_SVC, DISPEXT_AFKV2_CAT_COMMAND, 0u,
            Oob, sizeof(Oob));
        if (FrameLen == 0 ||
            asi_dcp_afk_transport_tx(Ctx->DptxSvc != NULL ? Ctx->DptxSvc : &Ctx->AfkDptx, 0u, 0u,
                                     FrameBuf, (uint32_t)FrameLen) != NTASI_AFK_OK) {
            return STATUS_IO_DEVICE_ERROR;
        }
    } else {
        RtlZeroMemory(&CmdMsg, sizeof(CmdMsg));
        CmdMsg.hdr.version = 2u;
        CmdMsg.hdr.seq = Ctx->DptxSeq++;
        CmdMsg.sub.length = NTASI_EPIC_CMD_SIZE;
        CmdMsg.sub.version = 4u;
        CmdMsg.sub.category = NTASI_EPIC_CAT_COMMAND;
        CmdMsg.sub.type = ASI_DCPDPTX_EPIC_SUBTYPE_STD_SERVICE;
        CmdMsg.cmd.rxbuf = Ctx->DptxRxBuf.Iova;
        CmdMsg.cmd.txbuf = Ctx->DptxTxBuf.Iova;
        CmdMsg.cmd.rxlen = (uint32_t)BufLen;
        CmdMsg.cmd.txlen = (uint32_t)BufLen;

        if (asi_dcp_afk_transport_tx(
                Ctx->DptxSvc != NULL ? Ctx->DptxSvc : &Ctx->AfkDptx, Ctx->DptxChannel,
                NTASI_EPIC_TYPE_COMMAND, &CmdMsg, sizeof(CmdMsg)) != NTASI_AFK_OK) {
            return STATUS_IO_DEVICE_ERROR;
        }
    }

    Start = KeQueryInterruptTime();
    for (Polls = 0; Polls < 2000u && !Ctx->Stopping && !Ctx->DptxReplyReceived &&
                    KeQueryInterruptTime() - Start < (ULONGLONG)DISPEXT_CMD_DEADLINE_MS * 10000u;
         Polls++) {
        DispExtPumpOnce(Ctx);
        DispExtDrainDptxRx(Ctx);
        if (!Ctx->DptxReplyReceived) {
            DispExtSleepMs(1u);
        }
    }

    if (!Ctx->DptxReplyReceived) {
        return STATUS_IO_TIMEOUT;
    }
    return (Ctx->DptxReplyRetcode == 0u) ? STATUS_SUCCESS : STATUS_UNSUCCESSFUL;
}

/* -------------------------------------------------------------------------
 * Scanout drawing + iBoot swap helpers
 * ------------------------------------------------------------------------- */

static VOID DispExtDrawTestPattern(
    _Out_writes_bytes_(Stride * Height) uint8_t *Buf,
    _In_ uint32_t Width,
    _In_ uint32_t Height,
    _In_ uint32_t Stride,
    _In_ uint32_t Variant)
{
    /* Classic 8-bar SMPTE BGRA (0xAARRGGBB in LE memory: B, G, R, A) */
    static const uint32_t Bars[8] = {
        0xFFEBEBEBu, /* White   */
        0xFFEBEB10u, /* Yellow  */
        0xFF10EBEBu, /* Cyan    */
        0xFF10EB10u, /* Green   */
        0xFFEB10EBu, /* Magenta */
        0xFFEB1010u, /* Red     */
        0xFF1010EBu, /* Blue    */
        0xFF101010u, /* Black   */
    };
    uint32_t y, x;
    uint32_t BarHeight = (Height * 3u) / 4u;

    for (y = 0; y < Height; y++) {
        uint32_t *Row = (uint32_t *)(Buf + (size_t)y * Stride);
        for (x = 0; x < Width; x++) {
            uint32_t Px;
            if (y < BarHeight) {
                uint32_t idx = ((x * 8u) / Width + Variant) & 7u;
                Px = Bars[idx];
            } else {
                uint8_t r = (uint8_t)((x * 255u) / (Width ? Width : 1u));
                uint8_t g = (uint8_t)(((y - BarHeight) * 255u) / ((Height - BarHeight) ? (Height - BarHeight) : 1u));
                uint8_t b = (uint8_t)(255u - r);
                Px = 0xFF000000u | ((uint32_t)r << 16) | ((uint32_t)g << 8) | b;
            }
            Row[x] = Px;
        }
    }
    KeMemoryBarrier();
}

static NTSTATUS DispExtSwapSized(PDISPEXT_CONTEXT Ctx, uint32_t FbIndex,
                                 uint32_t Width, uint32_t Height, uint32_t Stride)
{
    uint8_t Req[256];
    uint8_t Resp[128];
    size_t ReqLen = 0, RespLen = 0;
    uint8_t Layer[ASI_DCP_LAYER_SIZE];
    uint8_t Src[ASI_DCP_RECT_SIZE];
    uint8_t Dst[ASI_DCP_RECT_SIZE];
    uint32_t SwapId = 0;
    int rc;

    if (FbIndex >= DISPEXT_FB_COUNT || !Ctx->Fb[FbIndex].Mapped ||
        !Stride || Stride != DispExtStride(Width, Height) ||
        (uint64_t)Stride * Height > Ctx->Fb[FbIndex].Size) {
        return STATUS_INVALID_PARAMETER;
    }

    uint32_t Fmt = Ctx->LayerFmt ? Ctx->LayerFmt : ASI_DCP_FMT_BGRA;
    uint32_t Cs  = Ctx->LayerFmt ? Ctx->LayerColorspace : 2u;
    uint32_t Eotf = Ctx->LayerEotf ? Ctx->LayerEotf : ASI_DCP_EOTF_GAMMA_SDR;

    if (Ctx->UseSetSurface) {
        ReqLen = asi_dcp_ib_set_surface_pack(
            Ctx->Fb[FbIndex].Iova,
            Stride,
            ASI_DCP_ADDR_PLANAR,
            Width,
            Height,
            Fmt,
            Cs,
            Eotf,
            ASI_DCP_XFRM_NONE,
            Req);
        rc = DispExtIbootCmd(
            Ctx, ASI_DCP_IB_OP_SET_SURFACE, Req, ReqLen, NULL, 0u, NULL, TRUE);
        if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
            Ctx->Status.LastError = rc;
            return STATUS_IO_DEVICE_ERROR;
        }
        Ctx->FrontFb = FbIndex;
        Ctx->Status.SwapCount++;
        return STATUS_SUCCESS;
    }

    /* 1. SWAP_BEGIN */
    ReqLen = asi_dcp_ib_swap_begin_pack(Req);
    rc = DispExtIbootCmd(
        Ctx, ASI_DCP_IB_OP_SWAP_BEGIN, Req, ReqLen, Resp, sizeof(Resp), &RespLen, FALSE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }
    if (RespLen < ASI_DCP_IB_RXHDR_SIZE ||
        asi_dcp_ib_swap_begin_parse(Resp + ASI_DCP_IB_RXHDR_SIZE,
            RespLen - ASI_DCP_IB_RXHDR_SIZE, &SwapId) != ASI_DCP_OK) {
        Ctx->Status.LastError = ASI_DCP_ERR_RANGE;
        return STATUS_IO_DEVICE_ERROR;
    }

    /* 2. SWAP_SET_LAYER (Firmware 27.2 uses v13.3+ 216-byte layout) */
    asi_dcp_layer_pack(
        Ctx->Fb[FbIndex].Iova,
        Stride,
        ASI_DCP_ADDR_PLANAR,
        Width,
        Height,
        Fmt,
        Cs,
        Eotf,
        ASI_DCP_XFRM_NONE,
        Layer);
    asi_dcp_rect_pack(Width, Height, 0u, 0u, Src);
    asi_dcp_rect_pack(Width, Height, 0u, 0u, Dst);

    rc = asi_dcp_ib_swap_set_layer_pack(TRUE, 0u, Layer, Src, Dst, Req, sizeof(Req), &ReqLen);
    if (rc != ASI_DCP_OK) {
        Ctx->Status.LastError = rc;
        return STATUS_INVALID_PARAMETER;
    }
    rc = DispExtIbootCmd(
        Ctx, ASI_DCP_IB_OP_SWAP_SET_LAYER, Req, ReqLen, NULL, 0u, NULL, TRUE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }

    /* 3. SWAP_END */
    ReqLen = asi_dcp_ib_swap_end_pack(Req);
    rc = DispExtIbootCmd(
        Ctx, ASI_DCP_IB_OP_SWAP_END, Req, ReqLen, NULL, 0u, NULL, TRUE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }

    Ctx->FrontFb = FbIndex;
    Ctx->Status.SwapCount++;
    return STATUS_SUCCESS;
}

static NTSTATUS DispExtSwapBuffer(PDISPEXT_CONTEXT Ctx, uint32_t FbIndex)
{
    return DispExtSwapSized(Ctx, FbIndex, Ctx->Status.ActiveWidth,
                            Ctx->Status.ActiveHeight, Ctx->Status.ActiveStride);
}

/* -------------------------------------------------------------------------
 * Framebuffers and the J773G mode filter
 * ------------------------------------------------------------------------- */

static NTSTATUS DispExtEnsureFramebuffers(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    NTSTATUS Status;
    uint32_t i;
    for (i = 0; i < DISPEXT_FB_COUNT; i++) {
        if (!Ctx->Fb[i].Mapped) {
            Status = DispExtAllocAndMapDmaBuf(&Ctx->DispDart.Runtime, DISPEXT_FB_SIZE, MmWriteCombined, &Ctx->Fb[i]);
            if (!NT_SUCCESS(Status)) {
                Ctx->Status.LastError = (int32_t)Status;
                return Status;
            }
        }
        if (!Ctx->Fb[i].CpuVa || !Ctx->Fb[i].Iova || Ctx->Fb[i].Size != DISPEXT_FB_SIZE ||
            Ctx->Fb[i].MappedLength != DISPEXT_FB_SIZE)
            return STATUS_INVALID_BUFFER_SIZE;
        Ctx->Status.FbIova[i] = Ctx->Fb[i].Iova;
    }
    return STATUS_SUCCESS;
}

/*
 * J773G: what an E1 driver may offer. The firmware's records go through
 * AppleDcpModeCatalogCore against the inherited link (uncompressed DP at the trained rate and
 * lanes) and the PS190's TMDS limit (no FRL): a timing with no colour mode that fits is marked
 * not valid in Status.Modes, so the IddCx front-end never offers it.
 */
static VOID DispExtJ773gFilterModes(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    uint8_t Timing[4u + APPLE_DISPEXT_MAX_MODES * ASI_DCP_TIMING_MODE_SIZE];
    uint8_t Color[4u + APPLE_DISPEXT_MAX_COLORS * ASI_DCP_COLOR_MODE_SIZE];
    struct asi_dcp_link Link;
    struct asi_dcp_color_pref Pref;
    uint32_t i, Ok = 0;

    DispExtPut32(Timing, Ctx->TimingModeCount);
    for (i = 0; i < Ctx->TimingModeCount; i++) {
        RtlCopyMemory(Timing + 4u + i * ASI_DCP_TIMING_MODE_SIZE, Ctx->RawTimingModes[i], ASI_DCP_TIMING_MODE_SIZE);
    }
    DispExtPut32(Color, Ctx->ColorModeCount);
    for (i = 0; i < Ctx->ColorModeCount; i++) {
        RtlCopyMemory(Color + 4u + i * ASI_DCP_COLOR_MODE_SIZE, Ctx->RawColorModes[i], ASI_DCP_COLOR_MODE_SIZE);
    }
    Ctx->Status.CatalogTimingCount = Ctx->TimingModeCount;
    Ctx->Status.E1TimingCount = 0u;
    if (Ctx->TimingModeCount == 0u || Ctx->ColorModeCount == 0u ||
        asi_dcp_cat_load_iboot(&Ctx->Catalog, Timing, 4u + Ctx->TimingModeCount * ASI_DCP_TIMING_MODE_SIZE,
                               Color, 4u + Ctx->ColorModeCount * ASI_DCP_COLOR_MODE_SIZE) != ASI_DCP_CAT_OK) {
        return;
    }
    asi_dcp_link_init(&Link, Ctx->Phy.rate, Ctx->Phy.active_lanes);
    asi_dcp_color_pref_e1(&Pref);
    RtlZeroMemory(&Ctx->PconSink, sizeof(Ctx->PconSink));
    Ctx->PconSink.valid = true;
    Ctx->PconSink.hf_vsdb = true;
    Ctx->PconSink.hf_max_tmds_mhz = T8132_PCON_MAX_TMDS_MHZ;
    for (i = 0; i < Ctx->TimingModeCount && i < APPLE_DISPEXT_MAX_MODES; i++) {
        if (!DispExtUsable(&Ctx->Status.Modes[i]) ||
            asi_dcp_cat_pick_color(&Ctx->Catalog, i, &Pref, &Link, &Ctx->PconSink) < 0) {
            Ctx->Status.Modes[i].Valid = 0u;
        } else if (Ctx->Status.Modes[i].Valid) {
            Ok++;
        }
    }
    Ctx->Status.E1TimingCount = Ok;
}

static uint32_t DispExtColorFor(_Inout_ PDISPEXT_CONTEXT Ctx, uint32_t TimingIdx)
{
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        struct asi_dcp_link Link;
        struct asi_dcp_color_pref Pref;
        int c;
        asi_dcp_link_init(&Link, Ctx->Phy.rate, Ctx->Phy.active_lanes);
        asi_dcp_color_pref_e1(&Pref);
        /* An explicit index wins when the catalogue says it fits this timing and link. */
        if (Ctx->ColorOverrideSet && Ctx->ColorOverride < Ctx->ColorModeCount &&
            (asi_dcp_cat_check(&Ctx->Catalog, TimingIdx, Ctx->ColorOverride, &Link, &Ctx->PconSink) &
             ~(uint32_t)ASI_DCP_FIT_VIRTUAL) == 0u) {
            return Ctx->ColorOverride;
        }
        if (Ctx->HdrWanted) {
            struct asi_dcp_color_pref Hdr = Pref;
            Hdr.bpc = 10;
            Hdr.eotf = ASI_DCP_CAT_EOTF_HDR_GAMMA;
            Hdr.gamut = ASI_DCP_CAT_GAMUT_BT2020;
            c = asi_dcp_cat_pick_color(&Ctx->Catalog, TimingIdx, &Hdr, &Link, &Ctx->PconSink);
            if (c >= 0 && (uint32_t)c < Ctx->ColorModeCount &&
                Ctx->Catalog.colors[c].eotf == ASI_DCP_CAT_EOTF_HDR_GAMMA) {
                return (uint32_t)c;
            }
            /* no HDR colour mode fits this timing on this link: fall back to SDR */
        }
        c = asi_dcp_cat_pick_color(&Ctx->Catalog, TimingIdx, &Pref, &Link, &Ctx->PconSink);
        if (c >= 0 && (uint32_t)c < Ctx->ColorModeCount) {
            return (uint32_t)c;
        }
        return UINT32_MAX;
    }
    return Ctx->ActiveColorIdx;
}

/* Lock held throughout. The old mapping remains pinned until the replacement
 * is acknowledged. SET_MODE alone never transfers ownership. */
static int DispExtProgram(PDISPEXT_CONTEXT Ctx, const uint8_t *Timing, const uint8_t *Color)
{
    uint8_t Req[ASI_DCP_IB_SET_MODE_MSG_SIZE];
    size_t Len = asi_dcp_ib_set_mode_pack(Timing, Color, Req);
    int rc = DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_MODE, Req, Len, NULL, 0, NULL, TRUE);
    ULONG Polls;
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK)
        return rc;
    for (Polls = 0; Polls < 15u; Polls++) {
        DispExtPumpOnce(Ctx);
        DispExtDrainIbootRx(Ctx);
        DispExtDrainDptxRx(Ctx);
        DispExtSleepMs(2u);
    }
    return ASI_DCP_IBOOT_RUNTIME_OK;
}

static VOID DispExtClearActive(PDISPEXT_CONTEXT Ctx)
{
    if (Ctx->Owner)
        WdfObjectDereference(Ctx->Owner);
    Ctx->Owner = NULL;
    Ctx->Status.ActiveWidth = Ctx->Status.ActiveHeight = 0;
    Ctx->Status.ActiveFps = Ctx->Status.ActiveFpsFrac = Ctx->Status.ActiveStride = 0;
    Ctx->ActiveTimingIdx = Ctx->ActiveColorIdx = UINT32_MAX;
}

static NTSTATUS DispExtRestore(PDISPEXT_CONTEXT Ctx, const DISPEXT_SCANOUT *Old)
{
    uint8_t Req[ASI_DCP_IB_SET_SURFACE_MSG_SIZE];
    uint32_t Refusals = Ctx->LinkRefusals;
    int rc = DispExtProgram(Ctx, Old->Timing, Old->Color);
    if (rc == ASI_DCP_IBOOT_RUNTIME_OK) {
        size_t Len = asi_dcp_ib_set_surface_pack(Old->Iova, Old->Stride, ASI_DCP_ADDR_PLANAR,
            Old->Width, Old->Height, Old->Format, Old->Colorspace, Old->Eotf, ASI_DCP_XFRM_NONE, Req);
        rc = DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_SURFACE, Req, Len, NULL, 0, NULL, TRUE);
    }
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK || Ctx->LinkRefusals != Refusals ||
        Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR) {
        Ctx->Status.RecoveryError = rc ? rc : STATUS_IO_DEVICE_ERROR;
        Ctx->Status.State = APPLE_DISPEXT_STATE_ERROR;
        DispExtClearActive(Ctx);
        return STATUS_IO_DEVICE_ERROR;
    }
    return STATUS_SUCCESS;
}

static NTSTATUS DispExtReturnBoot(PDISPEXT_CONTEXT Ctx)
{
    NTSTATUS Status;
    if (!Ctx->BootHeld)
        return STATUS_SUCCESS;
    Status = DispExtRestore(Ctx, &Ctx->Boot);
    Ctx->Handoff.Finish(Ctx->Handoff.Interface.Context, NT_SUCCESS(Status));
    Ctx->BootHeld = FALSE;
    DispExtClearActive(Ctx);
    if (NT_SUCCESS(Status))
        Ctx->Status.State = APPLE_DISPEXT_STATE_HPD_HIGH;
    return Status;
}

static BOOLEAN DispExtConnected(PDISPEXT_CONTEXT Ctx)
{
    return !Ctx->Stopping && Ctx->Status.State != APPLE_DISPEXT_STATE_ERROR &&
           (Ctx->Board != DISPEXT_BOARD_J773G || DispExtJ773gHpd(Ctx) == 1);
}

static BOOLEAN DispExtMayPresent(PDISPEXT_CONTEXT Ctx, WDFFILEOBJECT File)
{
    return File && !DispExtGetFile(File)->Closing &&
           Ctx->Status.State == APPLE_DISPEXT_STATE_STREAMING &&
           (Ctx->Board != DISPEXT_BOARD_J773G || (Ctx->Owner && Ctx->Owner == File)) &&
           DispExtConnected(Ctx);
}

static NTSTATUS DispExtCommit(PDISPEXT_CONTEXT Ctx, WDFFILEOBJECT File,
                             const APPLE_DISPEXT_SET_MODE_REQ *Req)
{
    APPLE_DISPEXT_STATUS *S = &Ctx->Status;
    uint32_t Idx = Req->TimingIndex, Color, Back, Refusals = Ctx->LinkRefusals;
    const APPLE_DISPEXT_TIMING_MODE *M;
    BOOLEAN First = S->State == APPLE_DISPEXT_STATE_HPD_HIGH;
    DISPEXT_SCANOUT Old;
    NTSTATUS Status;
    int rc;

    if (!File || DispExtGetFile(File)->Closing || !DispExtReady(S) || !DispExtConnected(Ctx) ||
        Req->Generation != S->Generation || (Ctx->Owner && Ctx->Owner != File))
        return STATUS_DEVICE_NOT_READY;
    if (Idx >= Ctx->TimingModeCount || Idx >= S->TimingModeCount)
        return STATUS_NOT_SUPPORTED;
    M = &S->Modes[Idx];
    if (!DispExtUsable(M) || M->Width != Req->Width || M->Height != Req->Height ||
        DispExtRefresh(M) != Req->RefreshQ16)
        return STATUS_NOT_SUPPORTED;
    Color = DispExtColorFor(Ctx, Idx);
    if (Color >= Ctx->ColorModeCount || !DispExtGet32(Ctx->RawColorModes[Color]))
        return STATUS_NOT_SUPPORTED;
    if (!First && Idx == Ctx->ActiveTimingIdx && Color == Ctx->ActiveColorIdx)
        return STATUS_SUCCESS;
    if (First && !S->HandoffAvailable) {
        S->LastError = STATUS_DEVICE_NOT_READY;
        return STATUS_DEVICE_NOT_READY;
    }

    S->LastStep = STEP_ALLOC_FB;
    Status = DispExtEnsureFramebuffers(Ctx);
    if (!NT_SUCCESS(Status))
        return Status;
    Back = First ? 0u : (Ctx->FrontFb + 1u) % DISPEXT_FB_COUNT;
    if (!First && Idx == Ctx->ActiveTimingIdx && Back != Ctx->FrontFb &&
        Ctx->Fb[Ctx->FrontFb].Mapped && Ctx->Fb[Ctx->FrontFb].Size == Ctx->Fb[Back].Size) {
        /* Same timing, new colour mode: keep the picture instead of showing black
         * until the next present. */
        RtlCopyMemory(Ctx->Fb[Back].CpuVa, Ctx->Fb[Ctx->FrontFb].CpuVa, Ctx->Fb[Back].Size);
    } else {
        RtlZeroMemory(Ctx->Fb[Back].CpuVa, Ctx->Fb[Back].Size);
    }
    KeMemoryBarrier();
    if (First) {
        DISPEXT_SCANOUT *B = &Ctx->Boot;
        RtlZeroMemory(B, sizeof(*B));
        Status = Ctx->Handoff.Acquire(Ctx->Handoff.Interface.Context, B);
        if (Status != STATUS_SUCCESS)
            return NT_SUCCESS(Status) ? STATUS_DEVICE_NOT_READY : Status;
        if (!B->Iova || !B->Width || !B->Height || B->Width > B->Stride / 4u ||
            (B->Format != ASI_DCP_FMT_BGRA && B->Format != ASI_DCP_FMT_W30R) ||
            B->Width != DispExtGet32(B->Timing + 4) || B->Height != DispExtGet32(B->Timing + 8) ||
            !DispExtGet32(B->Timing) || !DispExtGet32(B->Color) ||
            !DispExtGet32(B->Timing + 12) || !DispExtConnected(Ctx)) {
            Ctx->Handoff.Finish(Ctx->Handoff.Interface.Context, TRUE);
            return STATUS_DEVICE_NOT_READY;
        }
        Ctx->BootHeld = TRUE;
    } else {
        RtlCopyMemory(Old.Timing, Ctx->RawTimingModes[Ctx->ActiveTimingIdx], sizeof(Old.Timing));
        RtlCopyMemory(Old.Color, Ctx->RawColorModes[Ctx->ActiveColorIdx], sizeof(Old.Color));
        Old.Iova = Ctx->Fb[Ctx->FrontFb].Iova;
        Old.Width = S->ActiveWidth;
        Old.Height = S->ActiveHeight;
        Old.Stride = S->ActiveStride;
        Old.Format = Ctx->LayerFmt ? Ctx->LayerFmt : ASI_DCP_FMT_BGRA;
        Old.Colorspace = Ctx->LayerFmt ? Ctx->LayerColorspace : 2u;
        Old.Eotf = Ctx->LayerEotf ? Ctx->LayerEotf : ASI_DCP_EOTF_GAMMA_SDR;
    }

    S->LastStep = STEP_IBOOT_SET_MODE;
    rc = DispExtProgram(Ctx, Ctx->RawTimingModes[Idx], Ctx->RawColorModes[Color]);
    Status = STATUS_IO_DEVICE_ERROR;
    if (rc == ASI_DCP_IBOOT_RUNTIME_OK && DispExtConnected(Ctx) && Ctx->LinkRefusals == Refusals) {
        S->LastStep = STEP_INITIAL_SWAP;
        Status = DispExtSwapSized(Ctx, Back, M->Width, M->Height, DispExtStride(M->Width, M->Height));
        if (!DispExtConnected(Ctx) || Ctx->LinkRefusals != Refusals)
            Status = STATUS_DEVICE_NOT_CONNECTED;
    }
    if (!NT_SUCCESS(Status)) {
        S->LastError = rc ? rc : (int32_t)Status;
        if (First) {
            (VOID)DispExtReturnBoot(Ctx);
        } else {
            Ctx->FrontFb = (Back + 1u) % DISPEXT_FB_COUNT;
            if (!NT_SUCCESS(DispExtRestore(Ctx, &Old)) && Ctx->BootHeld) {
                Ctx->Handoff.Finish(Ctx->Handoff.Interface.Context, FALSE);
                Ctx->BootHeld = FALSE;
            }
        }
        return Status;
    }

    Ctx->ActiveTimingIdx = Idx;
    Ctx->ActiveColorIdx = Color;
    S->ActiveWidth = M->Width;
    S->ActiveHeight = M->Height;
    S->ActiveStride = DispExtStride(M->Width, M->Height);
    S->ActiveFps = M->FpsInt;
    S->ActiveFpsFrac = M->FpsFrac;
    if (First) {
        WdfObjectReference(File);
        Ctx->Owner = File;
    }
    S->State = APPLE_DISPEXT_STATE_STREAMING;
    S->LastStep = STEP_STREAMING;
    S->LastError = 0;
    return STATUS_SUCCESS;
}

/* -------------------------------------------------------------------------
 * Full dcpext bring-up pipeline (runs on the worker thread; dcpext0 on J773G)
 * ------------------------------------------------------------------------- */

static VOID DispExtTeardownLink(_Inout_ PDISPEXT_CONTEXT Ctx);
static VOID DispExtForgetLink(_Inout_ PDISPEXT_CONTEXT Ctx);
static NTSTATUS DispExtAdoptSession(_Inout_ PDISPEXT_CONTEXT Ctx);

static NTSTATUS DispExtBringupPipeline(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    NTSTATUS Status;
    int rc;
    ULONG Polls;
    uint8_t Req[128];
    uint8_t Resp[4096];
    size_t ReqLen, RespLen;
    uint8_t ConnCmd[ASI_DCPDPTX_CONNECTION_CMD_SIZE];
    uint8_t HpdCmd[ASI_DCPDPTX_HOTPLUG_CMD_SIZE];
    bool Hpd = false;
    uint32_t TimingCnt = 0, ColorCnt = 0;
    uint32_t BestIdx = 0;
    uint32_t BestScore = 0;
    uint32_t i;

    if (DISPEXT_ABORTED(Ctx) || Ctx->Retired || Ctx->Board == DISPEXT_BOARD_UNKNOWN ||
        Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR)
        return STATUS_DEVICE_CONFIGURATION_ERROR;

    /* Step 1: Map MMIO if not already mapped (J773G: dcpext0; T8142: Port 0 -> dcpext0,
     * Port 1 -> dcpext1) */
    if (Ctx->CoprocBase == NULL && Ctx->Board == DISPEXT_BOARD_J773G) {
        PHYSICAL_ADDRESS Pa;
        Ctx->Status.LastStep = STEP_MAP_MMIO;
        Ctx->MboxOff = T8132_DCPEXT0_MBOX_OFF;
        Pa.QuadPart = (LONGLONG)T8132_DCPEXT0_COPROC_PA;
        Ctx->CoprocSize = T8132_DCPEXT0_COPROC_SIZE;
        Ctx->CoprocBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->CoprocSize, PAGE_READWRITE | PAGE_NOCACHE);
        Pa.QuadPart = (LONGLONG)T8132_DART_DCPEXT0_PA;
        Ctx->DcpDartSize = T8132_DART_DCPEXT0_SIZE;
        Ctx->DcpDartBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->DcpDartSize, PAGE_READWRITE | PAGE_NOCACHE);
        Pa.QuadPart = (LONGLONG)T8132_DART_DISPEXT0_PA;
        Ctx->DispDartSize = T8132_DART_DISPEXT0_SIZE;
        Ctx->DispDartBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->DispDartSize, PAGE_READWRITE | PAGE_NOCACHE);
        Pa.QuadPart = (LONGLONG)T8132_PHY_CORE_PA;
        Ctx->PhyCore = (PUCHAR)MmMapIoSpaceEx(Pa, T8132_PHY_CORE_SIZE, PAGE_READWRITE | PAGE_NOCACHE);
        Pa.QuadPart = (LONGLONG)T8132_PHY_DPTX_PA;
        Ctx->PhyDptx = (PUCHAR)MmMapIoSpaceEx(Pa, T8132_PHY_DPTX_SIZE, PAGE_READWRITE | PAGE_NOCACHE);
        Pa.QuadPart = (LONGLONG)T8132_HPD_GPIO_PA;
        Ctx->HpdReg = (PULONG)MmMapIoSpaceEx(Pa, sizeof(ULONG), PAGE_READWRITE | PAGE_NOCACHE);
        if (!Ctx->CoprocBase || !Ctx->DcpDartBase || !Ctx->DispDartBase || !Ctx->PhyCore ||
            !Ctx->PhyDptx || !Ctx->HpdReg) {
            Ctx->Status.LastError = (int32_t)STATUS_INSUFFICIENT_RESOURCES;
            return STATUS_INSUFFICIENT_RESOURCES;
        }
    }
    if (Ctx->CoprocBase == NULL && Ctx->Board == DISPEXT_BOARD_T8142) {
        PHYSICAL_ADDRESS Pa;
        BOOLEAN IsPort0 = (Ctx->PortIndex == 0u);
        Ctx->Status.LastStep = STEP_MAP_MMIO;

        Pa.QuadPart = (LONGLONG)(IsPort0 ? T8142_DCPEXT0_COPROC_PA : T8142_DCPEXT1_COPROC_PA);
        Ctx->CoprocSize = IsPort0 ? T8142_DCPEXT0_COPROC_SIZE : T8142_DCPEXT1_COPROC_SIZE;
        Ctx->CoprocBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->CoprocSize, PAGE_READWRITE | PAGE_NOCACHE);

        Pa.QuadPart = (LONGLONG)(IsPort0 ? T8142_DART_DCPEXT0_PA : T8142_DART_DCPEXT1_PA);
        Ctx->DcpDartSize = IsPort0 ? T8142_DART_DCPEXT0_SIZE : T8142_DART_DCPEXT1_SIZE;
        Ctx->DcpDartBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->DcpDartSize, PAGE_READWRITE | PAGE_NOCACHE);

        Pa.QuadPart = (LONGLONG)(IsPort0 ? T8142_DART_DISPEXT0_PA : T8142_DART_DISPEXT1_PA);
        Ctx->DispDartSize = IsPort0 ? T8142_DART_DISPEXT0_SIZE : T8142_DART_DISPEXT1_SIZE;
        Ctx->DispDartBase = (PUCHAR)MmMapIoSpaceEx(Pa, Ctx->DispDartSize, PAGE_READWRITE | PAGE_NOCACHE);

        if (!Ctx->CoprocBase || !Ctx->DcpDartBase || !Ctx->DispDartBase) {
            Ctx->Status.LastError = (int32_t)STATUS_INSUFFICIENT_RESOURCES;
            return STATUS_INSUFFICIENT_RESOURCES;
        }
    }

    /* Step 2: Attach DARTs (non-destructive handoff) */
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    if (!Ctx->CoprocBase || !Ctx->DcpDartBase || !Ctx->DispDartBase ||
        (Ctx->Board == DISPEXT_BOARD_J773G && (!Ctx->PhyCore || !Ctx->PhyDptx || !Ctx->HpdReg)))
        return STATUS_DEVICE_NOT_READY;
    if (!Ctx->DcpDart.Attached) {
        Ctx->Status.LastStep = STEP_ATTACH_DARTS;
        Status = AppleDisplayDartPlatformAttach(&Ctx->DcpDart, Ctx->DcpDartBase, Ctx->DcpDartSize,
            Ctx->Board == DISPEXT_BOARD_J773G ? T8132_DART_DCPEXT0_SID : T8142_DART_DCPEXT1_SID);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }
        if (Ctx->Board != DISPEXT_BOARD_J773G) {
            /* Verify DART handoff map works on dart-dcpext0 before booting RTKit. Not on J773G
             * (V5): dart-dcpext0 is the live DCP's IOMMU, and a trial map + unmap there writes a
             * root entry, PTEs and a TLB invalidation while it scans out the boot picture. The
             * adoption checks the inherited tables read-only instead (DispExtAdoptSession),
             * and its first DART write is the OOL buffers' map, which fails closed. */
            DISPEXT_DMA_BUF Probe;
            uint8_t *Va = NULL;
            uint64_t *Phys = NULL;
            size_t Pages = 0, Rounded = 0;
            uint64_t TestIova = 0;
            int MapRc;
            RtlZeroMemory(&Probe, sizeof(Probe));
            if (DispExtAllocContigPages(16384u, MmNonCached, &Va, &Phys, &Pages, &Rounded) != 0) {
                Ctx->Status.LastError = -901;
                return STATUS_INSUFFICIENT_RESOURCES;
            }
            MapRc = ntasi_dart_handoff_map_pages(&Ctx->DcpDart.Runtime, Phys, Pages, &TestIova);
            Ctx->Status.FbIova[1] = TestIova;
            if (MapRc != 0) {
                Ctx->Status.LastError = -900 - MapRc;
                Ctx->Status.ActiveStride = (uint32_t)MapRc;
                Ctx->Status.FbIova[0] = Phys[0];
                DispExtFreeContigPages(Va, Phys, Pages);
                return STATUS_UNSUCCESSFUL;
            }
            (void)ntasi_dart_handoff_unmap(&Ctx->DcpDart.Runtime, TestIova, Rounded);
            DispExtFreeContigPages(Va, Phys, Pages);
        }
        Status = AppleDisplayDartPlatformAttach(&Ctx->DispDart, Ctx->DispDartBase, Ctx->DispDartSize,
            Ctx->Board == DISPEXT_BOARD_J773G ? T8132_DART_DISPEXT0_SID : T8142_DART_DISPEXT1_SID);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }
    }

    if (!Ctx->DispDart.Attached)
        return STATUS_DEVICE_NOT_READY;

    /* J773G: take the PHY the boot chain trained, or nothing. Reads only (INHERIT has no write path). */
    if (Ctx->Board == DISPEXT_BOARD_J773G && !Ctx->PhyAdopted) {
        struct asi_t6050_config PhyCfg;
        struct asi_t6050_ops PhyOps;
        RtlZeroMemory(&PhyOps, sizeof(PhyOps));
        PhyOps.read32 = DispExtPhyRead32;
        asi_t6050_config_j773g(&PhyCfg);
        (void)asi_t6050_init(&Ctx->Phy, &PhyCfg, &PhyOps, Ctx, ASI_T6050_POLICY_INHERIT);
        rc = asi_t6050_adopt(&Ctx->Phy);
        Ctx->Status.InheritedRateMbps = Ctx->Phy.inherited.rate_mbps;
        Ctx->Status.InheritedLanes = Ctx->Phy.inherited.lanes;
        if (rc != ASI_T6050_OK) {
            /* not a trained link: leave the DCP and the picture alone */
            Ctx->Status.LastError = -300 + rc;
            return STATUS_DEVICE_NOT_READY;
        }
        Ctx->PhyAdopted = TRUE;
        Ctx->LinkRateMbps = Ctx->Phy.rate;
        Ctx->LinkRateEnum = DispExtMbpsToRateEnum(Ctx->Phy.rate);
        Ctx->MaxLanes = Ctx->Phy.active_lanes;
        Ctx->ActiveLanes = Ctx->Phy.active_lanes;
        Ctx->Status.LinkRateMbps = Ctx->Phy.rate;
        Ctx->Status.ActiveLanes = Ctx->Phy.active_lanes;
    }

    /* Step 3: J773G adopts the boot owner's live session, sending nothing (H1); T8142 wakes
     * RTKit (NTASI_RTKIT_BOOT_MODE_WAKE) and starts its endpoints */
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    if (Ctx->Board == DISPEXT_BOARD_J773G && Ctx->Status.State < APPLE_DISPEXT_STATE_RTKIT_UP) {
        Status = DispExtAdoptSession(Ctx);
        if (!NT_SUCCESS(Status))
            return Status;
    }
    if (Ctx->Status.State < APPLE_DISPEXT_STATE_RTKIT_UP) {
        BOOLEAN J773g = (Ctx->Board == DISPEXT_BOARD_J773G);
        if (J773g) {
            /* DX-01: never WAKE, HELLO or start endpoints over the session dcpext0 runs */
            Ctx->Status.LastError = -311;
            return STATUS_DEVICE_NOT_READY;
        }
        uint64_t Adv;
        uint8_t DptxEp = DISPEXT_EP_DPTX;
        BOOLEAN AltEp = FALSE;
        BOOLEAN CtrlNeeded = TRUE;
        struct ntasi_asc_ops AscOps;
        struct asi_dcp_rtkit_transport_ops RtkitOps;
        struct asi_dcp_afk_transport_ops AfkOps;
        struct asi_dcp_iboot_runtime_ops IbootOps;

        Ctx->Status.LastStep = STEP_RTKIT_BOOT;
        RtlZeroMemory(&AscOps, sizeof(AscOps));
        AscOps.cpu_read32 = DispExtAscCpuRead32;
        AscOps.cpu_write32 = DispExtAscCpuWrite32;
        AscOps.mailbox_read32 = DispExtAscMboxRead32;
        AscOps.mailbox_read64 = DispExtAscMboxRead64;
        AscOps.mailbox_write64 = DispExtAscMboxWrite64;
        AscOps.mailbox_write_pair = DispExtAscMboxWritePair;
        AscOps.service = DispExtAscService;

        rc = ntasi_asc_init_variant(&Ctx->Asc, &AscOps, &ntasi_asc_hw_v4, Ctx, 200000u);
        if (rc != 0) {
            Ctx->Status.LastError = rc;
            return STATUS_UNSUCCESSFUL;
        }

        RtlZeroMemory(&RtkitOps, sizeof(RtkitOps));
        RtkitOps.allocate_pages = DispExtRtkitAllocPages;
        RtkitOps.release_pages = DispExtRtkitReleasePages;
        RtkitOps.crashed = DispExtRtkitCrashed;

        rc = asi_dcp_rtkit_transport_init(&Ctx->Rtkit, &Ctx->DcpDart.Runtime, &Ctx->Asc, &RtkitOps, Ctx, 200000u);
        if (rc != 0) {
            Ctx->Status.LastError = rc;
            return STATUS_UNSUCCESSFUL;
        }
        Ctx->Rtkit.rtkit.boot_mode =
            ((DispExtAscCpuRead32(Ctx, NTASI_ASC_CPU_CONTROL) & NTASI_ASC_CPU_CONTROL_START) != 0u)
                ? NTASI_RTKIT_BOOT_MODE_WAKE
                : NTASI_RTKIT_BOOT_MODE_COLD;
        /* Shared transport setting from the original port. T8132 compatibility unverified. */
        Ctx->Rtkit.rtkit.compat_flags = NTASI_RTKIT_COMPAT_LINUX_DCP_T8142;
        if (J773g && Ctx->Rtkit.rtkit.boot_mode != NTASI_RTKIT_BOOT_MODE_WAKE) {
            /* a cold dcpext0 would need CPU_CONTROL and iBoot's firmware setup: refused */
            Ctx->Status.LastError = -310;
            return STATUS_DEVICE_NOT_READY;
        }

        rc = asi_dcp_rtkit_transport_boot(&Ctx->Rtkit);
        if (rc != 0) {
            /* Encode rtkit boot_step (high 16 bits) + cpu_control (low 16 bits) in ActiveStride for debug */
            Ctx->Status.ActiveStride = ((uint32_t)Ctx->Rtkit.rtkit.boot_step << 16) |
                                       (Ctx->Rtkit.rtkit.cpu_control_before_start & 0xFFFFu);
            Ctx->Status.FbIova[0] = ((uint64_t)Ctx->Rtkit.rtkit.cpu_status_before_start << 32) |
                                    Ctx->Rtkit.rtkit.last_rx_endpoint;
            Ctx->Status.FbIova[1] = Ctx->Rtkit.rtkit.last_rx_payload;
            Ctx->Status.LastError = rc;
            return STATUS_UNSUCCESSFUL;
        }
        Ctx->Status.RtkitEndpointsMask =
            ((uint64_t)Ctx->Rtkit.rtkit.advertised_endpoints[1] << 32) |
            (uint64_t)Ctx->Rtkit.rtkit.advertised_endpoints[0];
        Ctx->Status.State = APPLE_DISPEXT_STATE_RTKIT_UP;
        Adv = Ctx->Status.RtkitEndpointsMask;
        if (J773g) {
            /* firmware 27 may serve the remote port on 0x2c, 0x2a, or both (aura's rule: start
             * both, keep the one that announces the port); 0x24 only if advertised */
            if ((Adv & (UINT64_C(1) << DISPEXT_EP_DPTX_V27)) != 0u) {
                DptxEp = DISPEXT_EP_DPTX_V27;
                AltEp = (Adv & (UINT64_C(1) << DISPEXT_EP_DPTX)) != 0u;
            }
            CtrlNeeded = (Adv & (UINT64_C(1) << DISPEXT_EP_DPTX_CTRL)) != 0u;
            Ctx->Status.DptxEndpoint = DptxEp;
        }

        /* Step 4: Start AFK on EP 0x20 (System), 0x23 (iBoot), 0x24 (DPTX Ctrl), 0x2a (DPTX) */
        if (DISPEXT_ABORTED(Ctx))
            return STATUS_DEVICE_NOT_READY;
        Ctx->Status.LastStep = STEP_START_AFK;
        RtlZeroMemory(&AfkOps, sizeof(AfkOps));
        AfkOps.allocate_pages = DispExtAfkAllocPages;
        AfkOps.release_pages = DispExtAfkReleasePages;
        AfkOps.send = DispExtAfkSend;
        AfkOps.read_barrier = DispExtMemoryBarrier;
        AfkOps.write_barrier = DispExtMemoryBarrier;

        (void)asi_dcp_afk_transport_init(&Ctx->AfkSystem, &Ctx->DcpDart.Runtime, DISPEXT_EP_SYSTEM, &AfkOps, Ctx);
        (void)asi_dcp_afk_transport_init(&Ctx->AfkIboot, &Ctx->DcpDart.Runtime, DISPEXT_EP_IBOOT, &AfkOps, Ctx);
        (void)asi_dcp_afk_transport_init(&Ctx->AfkDptxCtrl, &Ctx->DcpDart.Runtime, DISPEXT_EP_DPTX_CTRL, &AfkOps, Ctx);
        (void)asi_dcp_afk_transport_init(&Ctx->AfkDptx, &Ctx->DcpDart.Runtime, DptxEp, &AfkOps, Ctx);
        if (AltEp) {
            (void)asi_dcp_afk_transport_init(&Ctx->AfkDptxAlt, &Ctx->DcpDart.Runtime, DISPEXT_EP_DPTX, &AfkOps, Ctx);
        }
        Ctx->DptxSvc = &Ctx->AfkDptx;
        Ctx->DptxSvcEp = DptxEp;

        /* Start 0x2d remote allocator first if advertised (prevents DART faults on T8142) */
        if ((Ctx->Status.RtkitEndpointsMask & (UINT64_C(1) << DISPEXT_EP_REMOTE_ALLOC)) != 0u) {
            (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DISPEXT_EP_REMOTE_ALLOC);
        }
        (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DISPEXT_EP_SYSTEM);
        (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DISPEXT_EP_IBOOT);
        if (CtrlNeeded) {
            (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DISPEXT_EP_DPTX_CTRL);
        }
        (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DptxEp);
        if (AltEp) {
            (void)ntasi_rtkit_runtime_start_endpoint(&Ctx->Rtkit.rtkit, DISPEXT_EP_DPTX);
        }

        (void)asi_dcp_afk_transport_start(&Ctx->AfkSystem);
        (void)asi_dcp_afk_transport_start(&Ctx->AfkIboot);
        if (CtrlNeeded) {
            (void)asi_dcp_afk_transport_start(&Ctx->AfkDptxCtrl);
        }
        (void)asi_dcp_afk_transport_start(&Ctx->AfkDptx);
        if (AltEp) {
            (void)asi_dcp_afk_transport_start(&Ctx->AfkDptxAlt);
        }

        /* Wait for all 4 AFK endpoints (0x20, 0x23, 0x24, 0x2a) to reach STARTED */
        for (Polls = 0; Polls < 3000u && !Ctx->Stopping; Polls++) {
            DispExtPumpOnce(Ctx);
            if (Ctx->AfkSystem.afk.state == NTASI_AFK_STATE_STARTED &&
                Ctx->AfkIboot.afk.state == NTASI_AFK_STATE_STARTED &&
                (!CtrlNeeded || Ctx->AfkDptxCtrl.afk.state == NTASI_AFK_STATE_STARTED) &&
                Ctx->AfkDptx.afk.state == NTASI_AFK_STATE_STARTED) {
                break;
            }
            DispExtSleepMs(1u);
        }
        if (Ctx->AfkSystem.afk.state != NTASI_AFK_STATE_STARTED ||
            Ctx->AfkIboot.afk.state != NTASI_AFK_STATE_STARTED ||
            (CtrlNeeded && Ctx->AfkDptxCtrl.afk.state != NTASI_AFK_STATE_STARTED) ||
            Ctx->AfkDptx.afk.state != NTASI_AFK_STATE_STARTED) {
            Ctx->Status.ActiveStride =
                ((uint32_t)(Ctx->AfkSystem.afk.state & 0xFFu) << 24) |
                ((uint32_t)(Ctx->AfkIboot.afk.state & 0xFFu) << 16) |
                ((uint32_t)(Ctx->AfkDptxCtrl.afk.state & 0xFFu) << 8) |
                (uint32_t)(Ctx->AfkDptx.afk.state & 0xFFu);
            Ctx->Status.LastError = -152;
            return STATUS_IO_TIMEOUT;
        }

        /* Allocate OOL TX/RX buffers for EP 0x2a (DPTX) and EP 0x23 (iBoot AFKV2) */
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->DptxTxBuf);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->DptxRxBuf);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->IbootTxBuf);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->IbootRxBuf);
        if (!NT_SUCCESS(Status)) {
            Ctx->Status.LastError = (int32_t)Status;
            return Status;
        }

        /* Init iBoot runtime */
        RtlZeroMemory(&IbootOps, sizeof(IbootOps));
        IbootOps.allocate_pages = DispExtIbootAllocPages;
        IbootOps.release_pages = DispExtIbootReleasePages;
        IbootOps.pump = DispExtPumpOnce;
        IbootOps.read_barrier = DispExtMemoryBarrier;
        IbootOps.write_barrier = DispExtMemoryBarrier;

        rc = asi_dcp_iboot_runtime_init(&Ctx->Iboot, &Ctx->AfkIboot, &Ctx->DcpDart.Runtime, &IbootOps, Ctx, 200000u);
        if (rc != 0) {
            Ctx->Status.LastError = rc;
            return STATUS_UNSUCCESSFUL;
        }

        /* Step 5: Discover dcpdptx-port-epic:0 (0x2a) and disp0/dispext-service (0x23) */
        if (DISPEXT_ABORTED(Ctx))
            return STATUS_DEVICE_NOT_READY;
        Ctx->Status.LastStep = STEP_DISCOVER_SERVICES;
        for (Polls = 0; Polls < 2000u && !Ctx->Stopping && !Ctx->DptxAnnounced; Polls++) {
            DispExtPumpOnce(Ctx);
            DispExtDrainSystemRx(Ctx);
            DispExtDrainIbootRx(Ctx);
            DispExtDrainDptxCtrlRx(Ctx);
            DispExtDrainDptxRx(Ctx);
            if (!Ctx->DptxAnnounced) {
                DispExtSleepMs(1u);
            }
        }
        Ctx->Status.ActiveStride =
            ((Ctx->SysRxCount & 0xFFu) << 24) |
            ((Ctx->CtrlRxCount & 0xFFu) << 16) |
            ((Ctx->DptxRxCount & 0xFFu) << 8) |
            (Ctx->DptxAnnounced ? 0x80u : 0u) |
            (Ctx->DptxChannel & 0x7Fu);
        if (!Ctx->DptxAnnounced) {
            Ctx->Status.FbIova[0] = Ctx->FirstDptxHdr ? Ctx->FirstDptxHdr : Ctx->FirstCtrlHdr;
            Ctx->Status.LastError = -201;
            return STATUS_IO_TIMEOUT;
        }
        /* Brief settle so all 0x23/0x24/0x2a OPEN handshakes complete */
        for (Polls = 0; Polls < 200u && !DISPEXT_ABORTED(Ctx); Polls++) {
            DispExtPumpOnce(Ctx);
            DispExtDrainSystemRx(Ctx);
            DispExtDrainIbootRx(Ctx);
            DispExtDrainDptxCtrlRx(Ctx);
            DispExtDrainDptxRx(Ctx);
            DispExtSleepMs(1u);
        }
        if (DISPEXT_ABORTED(Ctx))
            return STATUS_DEVICE_NOT_READY; /* a crash keeps State=ERROR */
        Ctx->Status.State = APPLE_DISPEXT_STATE_DPTX_READY;
    }

    /* Step 6: Verify DP cable is connected, then DPTX validate_connection + connect */
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    {
        APPLE_TYPEC_DP_STATE_REQUEST SReq;
        APPLE_TYPEC_DP_STATE_RESPONSE SResp;
        RtlZeroMemory(&SReq, sizeof(SReq));
        RtlZeroMemory(&SResp, sizeof(SResp));
        SReq.PortIndex = Ctx->PortIndex;
        Status = DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_GET_STATE,
                                       &SReq, sizeof(SReq), &SResp, sizeof(SResp));
        if (!NT_SUCCESS(Status) || !SResp.DpConn) {
            Ctx->Status.DpConnected = 0u;
            return STATUS_DEVICE_NOT_CONNECTED;
        }
        if (Ctx->Board == DISPEXT_BOARD_J773G) {
            if (SResp.LinkRateMbps != Ctx->Phy.rate || SResp.MaxLanes != Ctx->Phy.active_lanes)
                return STATUS_DEVICE_NOT_READY;
            Ctx->Status.LinkRateMbps = Ctx->Phy.rate;
            Ctx->Status.ActiveLanes = Ctx->Phy.active_lanes;
        } else {
            /* Ensure ATCPHY AUX + DPXBAR are active before asserting HPD to dcpext0 */
            APPLE_TYPEC_DP_RATE_REQUEST RReq;
            RtlZeroMemory(&RReq, sizeof(RReq));
            RReq.PortIndex = Ctx->PortIndex;
            RReq.LinkRateMbps = (SResp.LinkRateMbps != 0u) ? SResp.LinkRateMbps : 5400u;
            RReq.BringXbarUp = 1u;
            (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_SET_RATE, &RReq, sizeof(RReq), NULL, 0);
            Ctx->LinkRateMbps = RReq.LinkRateMbps;
            Ctx->Status.LinkRateMbps = RReq.LinkRateMbps;
            Ctx->Status.ActiveLanes = (SResp.MaxLanes != 0u) ? SResp.MaxLanes : 2u;
        }
    }
    Ctx->Status.LastStep = STEP_DPTX_CONNECT;
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        /* adopted: the boot owner connected dfp 4, asked for the display and reported HPD on
         * this session; none of it is sent again (a reconnect can retrain the link INHERIT
         * cannot redo). Steps 6-8 below are the T8142 path. */
        Ctx->Status.DpConnected = 1u;
        goto IbootPower;
    }
    {
        /* J773G: the route is display-crossbar0 dfp 4 (lpdptx), and behind the PS190 the port
         * does not claim supportsHPD (attribute 0): the AP reports HPD (aura dptxport_connect) */
        BOOLEAN J773g = (Ctx->Board == DISPEXT_BOARD_J773G);
        uint8_t Dfp = J773g ? (uint8_t)T8132_LPDPTX_DFP : (uint8_t)Ctx->PortIndex;
        asi_dcpdptx_connection_cmd_pack(0x100u, asi_dcpdptx_target(0u, Dfp, 0u, true), ConnCmd);
        (VOID)DispExtDptxSvcCall(Ctx, 0u, 12u, ConnCmd, sizeof(ConnCmd), 40u, sizeof(ConnCmd), 40u);
        if (J773g) {
            asi_dcpdptx_connection_cmd_pack(0u, asi_dcpdptx_target(0u, Dfp, 0u, true), ConnCmd);
        }
    }
    Status = DispExtDptxSvcCall(Ctx, 0u, 11u, ConnCmd, sizeof(ConnCmd), 24u, sizeof(ConnCmd), 24u);
    if (NT_SUCCESS(Status)) {
        Ctx->Status.DpConnected = 1u;
    }

    if (Ctx->Board == DISPEXT_BOARD_J773G && !NT_SUCCESS(Status))
        return Status;

    /* Step 7: DPTX request_display */
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    Ctx->Status.LastStep = STEP_DPTX_REQUEST_DISP;
    (VOID)DispExtDptxSvcCall(Ctx, 0u, 6u, NULL, 0u, 16u, 0u, 16u);

    /* Step 8: DPTX set_hpd(true) + brief pump for initial DP link training callbacks (Step 10 keeps pumping) */
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    Ctx->Status.LastStep = STEP_DPTX_SET_HPD;
    asi_dcpdptx_hotplug_cmd_pack(Ctx->Board == DISPEXT_BOARD_J773G ? (DispExtJ773gHpd(Ctx) == 1) : true, HpdCmd);
    (VOID)DispExtDptxSvcCall(Ctx, 8u, 8u, HpdCmd, sizeof(HpdCmd), 12u, sizeof(HpdCmd), 12u);
    for (Polls = 0; Polls < 12u; Polls++) {
        DispExtPumpOnce(Ctx);
        DispExtDrainSystemRx(Ctx);
        DispExtDrainIbootRx(Ctx);
        DispExtDrainDptxCtrlRx(Ctx);
        DispExtDrainDptxRx(Ctx);
        DispExtSleepMs(1u);
    }

    /* Step 9: Discover 0x23 iBoot (AFKV2 or legacy v1) + SET_POWER(true); adopted J773G: the
     * service channel came with the descriptor, nothing is awaited */
IbootPower:
    if (DISPEXT_ABORTED(Ctx))
        return STATUS_DEVICE_NOT_READY;
    Ctx->Status.LastStep = STEP_IBOOT_SET_POWER;
    if (!Ctx->IbootAnnounced) {
        for (Polls = 0; Polls < 500u && !Ctx->IbootAnnounced; Polls++) {
            DispExtPumpOnce(Ctx);
            DispExtDrainIbootRx(Ctx);
            DispExtDrainDptxRx(Ctx);
            if (!Ctx->IbootAnnounced) {
                DispExtSleepMs(1u);
            }
        }
    }
    if (!Ctx->IbootWireV2 && !Ctx->Iboot.service_ready) {
        rc = asi_dcp_iboot_runtime_discover(&Ctx->Iboot);
        if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
            Ctx->Status.LastError = rc;
            return STATUS_IO_TIMEOUT;
        }
    }
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        /* the boot chain left the pipe powered and showing; SET_POWER only if it reports no modes */
        Ctx->Status.PowerOn = 1u;
    } else {
        ReqLen = asi_dcp_ib_set_power_pack(true, Req);
        rc = DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_POWER, Req, ReqLen, NULL, 0u, NULL, TRUE);
        if (rc == ASI_DCP_IBOOT_RUNTIME_OK) {
            Ctx->Status.PowerOn = 1u;
        } else {
            Ctx->Status.FbIova[1] = ((uint64_t)(uint32_t)rc << 32) | (uint64_t)Ctx->IbootReplyRetcode;
        }
    }

    /* Step 10: Wait for HPD + modes (pumping EP 0x2a callbacks while DP link trains!) */
    Ctx->Status.LastStep = STEP_IBOOT_WAIT_HPD;
    for (Polls = 0; Polls < 160u && !DISPEXT_ABORTED(Ctx); Polls++) {
        ULONG Sub;
        for (Sub = 0; Sub < 4u; Sub++) {
            DispExtPumpOnce(Ctx);
            DispExtDrainIbootRx(Ctx);
            DispExtDrainDptxRx(Ctx);
            DispExtSleepMs(1u);
        }

        ReqLen = asi_dcp_ib_get_hpd_pack(Req);
        RespLen = 0;
        rc = DispExtIbootCmd(
            Ctx, ASI_DCP_IB_OP_GET_HPD, Req, ReqLen, Resp, sizeof(Resp), &RespLen, FALSE);
        if (rc == ASI_DCP_IBOOT_RUNTIME_ERR_TIMEOUT) {
            Ctx->Status.LastError = rc;
            return STATUS_IO_TIMEOUT;
        }
        if (rc == ASI_DCP_IBOOT_RUNTIME_OK && RespLen >= ASI_DCP_IB_RXHDR_SIZE + ASI_DCP_GET_HPD_RESP_SIZE) {
            if (asi_dcp_ib_get_hpd_parse(
                    Resp + ASI_DCP_IB_RXHDR_SIZE, RespLen - ASI_DCP_IB_RXHDR_SIZE,
                    &Hpd, &TimingCnt, &ColorCnt) == ASI_DCP_OK) {
                Ctx->Status.Hpd = Hpd ? 1u : 0u;
                Ctx->Status.TimingModeCount = TimingCnt;
                Ctx->Status.ColorModeCount = ColorCnt;
                if (Hpd && TimingCnt > 0u) {
                    break;
                }
                if (Ctx->Board == DISPEXT_BOARD_J773G && Hpd && TimingCnt == 0u && Polls == 20u) {
                    ReqLen = asi_dcp_ib_set_power_pack(true, Req);
                    (VOID)DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_POWER, Req, ReqLen, NULL, 0u, NULL, TRUE);
                }
            }
        }
    }

    if (DISPEXT_ABORTED(Ctx) || Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR) return STATUS_DEVICE_NOT_READY;
    if (!Hpd || TimingCnt == 0u) {
        Ctx->Status.LastError = -202;
        /* J773G: the session is the boot chain's and shows its picture; a failed bring-up
         * sends it nothing (no set_hpd(false), no disconnect) and only forgets local state */
        if (Ctx->Board == DISPEXT_BOARD_J773G)
            DispExtForgetLink(Ctx);
        else
            DispExtTeardownLink(Ctx);
        return STATUS_DEVICE_NOT_CONNECTED;
    }
    RtlZeroMemory(Ctx->Status.Modes, sizeof(Ctx->Status.Modes));
    Ctx->Status.E1TimingCount = Ctx->Status.CatalogTimingCount = 0;

    /* Step 11: Query timing & color modes */
    Ctx->Status.LastStep = STEP_IBOOT_GET_MODES;
    ReqLen = asi_dcp_ib_get_timing_modes_pack(Req);
    RespLen = 0;
    rc = DispExtIbootCmd(
        Ctx, ASI_DCP_IB_OP_GET_TIMING_MODES, Req, ReqLen, Resp, sizeof(Resp), &RespLen, FALSE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK || RespLen <= ASI_DCP_IB_RXHDR_SIZE) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }
    {
        const uint8_t *Body = Resp + ASI_DCP_IB_RXHDR_SIZE;
        size_t BodyLen = RespLen - ASI_DCP_IB_RXHDR_SIZE;
        uint32_t Count = 0;
        if (asi_dcp_ib_timing_modes_count_parse(Body, BodyLen, &Count) != ASI_DCP_OK ||
            !Count || Count > APPLE_DISPEXT_MAX_MODES ||
            Count > (BodyLen - 4u) / ASI_DCP_TIMING_MODE_SIZE)
            return STATUS_INVALID_BUFFER_SIZE;
        Ctx->TimingModeCount = Count;
        Ctx->Status.TimingModeCount = Count;

        for (i = 0; i < Count; i++) {
            uint32_t Valid = 0, W = 0, H = 0, Fps = 0;
            if (asi_dcp_timing_mode_at_parse(Body, BodyLen, i, &Valid, &W, &H, &Fps) == ASI_DCP_OK) {
                uint32_t FpsInt = Fps >> 16;
                uint32_t Score = 0;
                Ctx->Status.Modes[i].Valid = Valid;
                Ctx->Status.Modes[i].Width = W;
                Ctx->Status.Modes[i].Height = H;
                Ctx->Status.Modes[i].FpsFrac = (uint16_t)(Fps & 0xFFFFu);
                Ctx->Status.Modes[i].FpsInt = (uint16_t)FpsInt;
                /* Preserve exact 24-byte record including firmware-owned padding */
                RtlCopyMemory(Ctx->RawTimingModes[i], Body + 4u + (size_t)i * ASI_DCP_TIMING_MODE_SIZE, ASI_DCP_TIMING_MODE_SIZE);

                if (Valid && W <= 2560u && H <= 1440u) {
                    if (W == 1920u && H == 1080u && FpsInt == 60u) {
                        Score = 10000000u;
                    } else if (W == 1920u && H == 1080u) {
                        Score = 5000000u + FpsInt;
                    } else {
                        Score = W * H + FpsInt;
                    }
                    if (Score > BestScore) {
                        BestScore = Score;
                        BestIdx = i;
                    }
                }
            }
        }
    }

    ReqLen = asi_dcp_ib_get_color_modes_pack(Req);
    RespLen = 0;
    rc = DispExtIbootCmd(
        Ctx, ASI_DCP_IB_OP_GET_COLOR_MODES, Req, ReqLen, Resp, sizeof(Resp), &RespLen, FALSE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK || RespLen <= ASI_DCP_IB_RXHDR_SIZE) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }
    {
        const uint8_t *Body = Resp + ASI_DCP_IB_RXHDR_SIZE;
        size_t BodyLen = RespLen - ASI_DCP_IB_RXHDR_SIZE;
        uint32_t Count = 0;
        uint32_t BestColor = 0;
        uint32_t BestColorScore = 0;
        if (asi_dcp_ib_color_modes_count_parse(Body, BodyLen, &Count) != ASI_DCP_OK ||
            !Count || Count > APPLE_DISPEXT_MAX_COLORS ||
            Count > (BodyLen - 4u) / ASI_DCP_COLOR_MODE_SIZE)
            return STATUS_INVALID_BUFFER_SIZE;
        Ctx->ColorModeCount = Count;
        Ctx->Status.ColorModeCount = Count;

        for (i = 0; i < Count; i++) {
            uint32_t Valid = 0, Col = 0, Eotf = 0, Enc = 0, Bpp = 0;
            if (asi_dcp_color_mode_at_parse(Body, BodyLen, i, &Valid, &Col, &Eotf, &Enc, &Bpp) == ASI_DCP_OK) {
                uint32_t CScore = 0;
                RtlCopyMemory(Ctx->RawColorModes[i], Body + 4u + (size_t)i * ASI_DCP_COLOR_MODE_SIZE, ASI_DCP_COLOR_MODE_SIZE);
                if (Valid) {
                    /*
                     * Prefer 8-bit SDR YCbCr 4:4:4 (Enc=3, Bpp=32) when advertised by DCP
                     * (required for accurate color on USB-C DP-to-HDMI bridges), falling back
                     * to 8-bit SDR RGB (Enc=1, Bpp=32) for native DisplayPort sinks.
                     */
                    if (Enc == ASI_DCP_ENC_YCBCR_444 && Col == ASI_DCP_CLR_BT601_709 &&
                        Eotf == ASI_DCP_EOTF_GAMMA_SDR && Bpp == 32u) {
                        CScore = 120u;
                    } else if (Enc == ASI_DCP_ENC_RGB) {
                        if (Col == ASI_DCP_CLR_BT601_709 && Eotf == ASI_DCP_EOTF_GAMMA_SDR && Bpp == 32u) {
                            CScore = 100u;
                        } else if (Bpp == 32u) {
                            CScore = 80u;
                        } else if (Bpp == 24u) {
                            CScore = 60u;
                        } else {
                            CScore = 20u;
                        }
                    }
                    if (CScore > BestColorScore) {
                        BestColorScore = CScore;
                        BestColor = i;
                    }
                }
            }
        }
        Ctx->ActiveColorIdx = BestColor;
    }

    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        /* no mode is set and nothing is swapped: the boot picture stays until the IddCx
         * monitor commits a mode (IOCTL_APPLE_DISPEXT_SET_MODE takes it from here) */
        DispExtClearActive(Ctx);
        DispExtJ773gFilterModes(Ctx);
        if (!Ctx->Status.E1TimingCount || !DispExtConnected(Ctx) || DISPEXT_ABORTED(Ctx)) {
            DispExtForgetLink(Ctx); /* nothing is sent to the inherited session */
            return STATUS_NOT_SUPPORTED;
        }
        if (++Ctx->Status.Generation == 0) Ctx->Status.Generation++;
        Ctx->Status.State = APPLE_DISPEXT_STATE_HPD_HIGH;
        Ctx->Status.LastStep = STEP_IBOOT_GET_MODES;
        Ctx->Status.LastError = 0;
        UNREFERENCED_PARAMETER(BestIdx);
        return STATUS_SUCCESS;
    }

    if (!BestScore || !DispExtUsable(&Ctx->Status.Modes[BestIdx]) ||
        !DispExtGet32(Ctx->RawColorModes[Ctx->ActiveColorIdx]))
        return STATUS_NOT_SUPPORTED;
    if (++Ctx->Status.Generation == 0) Ctx->Status.Generation++;
    Ctx->Status.LastStep = STEP_ALLOC_FB;
    Status = DispExtEnsureFramebuffers(Ctx);
    if (!NT_SUCCESS(Status))
        return Status;

    /* Step 12: SET_MODE */
    Ctx->Status.LastStep = STEP_IBOOT_SET_MODE;
    Ctx->ActiveTimingIdx = BestIdx;
    ReqLen = asi_dcp_ib_set_mode_pack(
        Ctx->RawTimingModes[Ctx->ActiveTimingIdx],
        Ctx->RawColorModes[Ctx->ActiveColorIdx],
        Req);
    rc = DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_MODE, Req, ReqLen, NULL, 0u, NULL, TRUE);
    if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
        Ctx->Status.LastError = rc;
        return STATUS_IO_DEVICE_ERROR;
    }

    Ctx->Status.ActiveWidth  = Ctx->Status.Modes[BestIdx].Width;
    Ctx->Status.ActiveHeight = Ctx->Status.Modes[BestIdx].Height;
    Ctx->Status.ActiveFps    = Ctx->Status.Modes[BestIdx].FpsInt;
    Ctx->Status.ActiveFpsFrac = Ctx->Status.Modes[BestIdx].FpsFrac;
    /* Align stride to 64 bytes */
    Ctx->Status.ActiveStride = DispExtStride(Ctx->Status.ActiveWidth, Ctx->Status.ActiveHeight);

    /* Draw the initial Type-C test pattern. */
    Ctx->Status.LastStep = STEP_INITIAL_SWAP;
    DispExtDrawTestPattern(
        Ctx->Fb[0].CpuVa, Ctx->Status.ActiveWidth, Ctx->Status.ActiveHeight, Ctx->Status.ActiveStride, 0u);
    Status = DispExtSwapBuffer(Ctx, 0u);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    Ctx->Status.LastStep = STEP_STREAMING;
    Ctx->Status.State = APPLE_DISPEXT_STATE_STREAMING;
    Ctx->Status.LastError = 0;
    return STATUS_SUCCESS;
}

static VOID DispExtTeardownLink(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    uint8_t ConnCmd[ASI_DCPDPTX_CONNECTION_CMD_SIZE];
    uint8_t HpdCmd[ASI_DCPDPTX_HOTPLUG_CMD_SIZE];
    uint8_t PwrReq[ASI_DCP_IB_SET_POWER_MSG_SIZE];
    APPLE_TYPEC_DP_RATE_REQUEST RateReq;
    uint32_t Polls;

    /* J773G: the session is adopted, not this driver's to reconnect. An unplug or a RECONNECT
     * gives the boot surface back and forgets local state; set_hpd(false) and the dfp 4
     * disconnect are not sent (H1; what a replug then needs is H5's). */
    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        DispExtForgetLink(Ctx);
        return;
    }
    if (!NT_SUCCESS(DispExtReturnBoot(Ctx)) || Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR ||
        Ctx->Status.State < APPLE_DISPEXT_STATE_DPTX_READY) {
        return;
    }

    /* Power down iBoot display pipeline cleanly before dropping HPD (not on J773G: whether
     * SET_POWER(false) is safe on this DCP is not measured; the pipe stays powered) */
    if (Ctx->Board != DISPEXT_BOARD_J773G && (Ctx->IbootWireV2 || Ctx->Iboot.service_ready)) {
        size_t PwrLen = asi_dcp_ib_set_power_pack(false, PwrReq);
        (VOID)DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_POWER, PwrReq, PwrLen, NULL, 0u, NULL, TRUE);
    }

    /* Drop HPD and inform dcpext0 that the DP sink detached */
    asi_dcpdptx_hotplug_cmd_pack(false, HpdCmd);
    (VOID)DispExtDptxSvcCall(Ctx, 8u, 8u, HpdCmd, sizeof(HpdCmd), 12u, sizeof(HpdCmd), 12u);

    asi_dcpdptx_connection_cmd_pack(Ctx->Board == DISPEXT_BOARD_J773G ? 0u : 0x100u,
        asi_dcpdptx_target(0u, Ctx->Board == DISPEXT_BOARD_J773G ? (uint8_t)T8132_LPDPTX_DFP : (uint8_t)Ctx->PortIndex,
                           0u, false), ConnCmd);
    (VOID)DispExtDptxSvcCall(Ctx, 0u, 11u, ConnCmd, sizeof(ConnCmd), 24u, sizeof(ConnCmd), 24u);

    for (Polls = 0; Polls < 10u; Polls++) {
        DispExtPumpOnce(Ctx);
        DispExtDrainSystemRx(Ctx);
        DispExtDrainIbootRx(Ctx);
        DispExtDrainDptxCtrlRx(Ctx);
        DispExtDrainDptxRx(Ctx);
        DispExtSleepMs(2u);
    }

    /* Release DPXBAR + DP link in AppleTypeC so replug starts clean */
    RtlZeroMemory(&RateReq, sizeof(RateReq));
    RateReq.PortIndex = Ctx->PortIndex;
    RateReq.LinkRateMbps = 0u;
    RateReq.BringXbarUp = 1u;
    (VOID)DispExtCallTypeCIoctl(Ctx, IOCTL_APPLE_TYPEC_DP_SET_RATE, &RateReq, sizeof(RateReq), NULL, 0);

    Ctx->Status.DpConnected = 0u;
    Ctx->Status.Hpd = 0u;
    Ctx->Status.PowerOn = 0u;
    Ctx->Status.LinkRateMbps = 0u;
    Ctx->Status.ActiveLanes = 0u;
    DispExtClearActive(Ctx);
    Ctx->Status.E1TimingCount = Ctx->Status.CatalogTimingCount = 0;
    Ctx->Status.TimingModeCount = 0u;
    Ctx->Status.ColorModeCount = 0u;
    Ctx->TimingModeCount = 0u;
    Ctx->ColorModeCount = 0u;
    Ctx->Status.State = APPLE_DISPEXT_STATE_DPTX_READY;
}

/* J773G bring-up failure: the inherited session gets no message (no set_hpd(false), no
 * disconnect of dfp 4, no SET_POWER); only what this driver learnt is dropped. The boot
 * surface is given back first if it was ever taken. */
static VOID DispExtForgetLink(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    if (!NT_SUCCESS(DispExtReturnBoot(Ctx)) || Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR ||
        Ctx->Crashed || Ctx->Status.State < APPLE_DISPEXT_STATE_DPTX_READY)
        return;
    Ctx->Status.Hpd = 0u;
    DispExtClearActive(Ctx);
    Ctx->Status.E1TimingCount = Ctx->Status.CatalogTimingCount = 0;
    Ctx->Status.TimingModeCount = 0u;
    Ctx->Status.ColorModeCount = 0u;
    Ctx->TimingModeCount = 0u;
    Ctx->ColorModeCount = 0u;
    Ctx->Status.State = APPLE_DISPEXT_STATE_DPTX_READY;
}

/* Bounded retries (omission 3): after DISPEXT_BRINGUP_MAX_TRIES failures in a row the worker
 * stops trying until HPD is seen low or a RECONNECT arrives; a crash stops it for good. */
static VOID DispExtTryBringup(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    if (Ctx->Crashed || Ctx->Retired || Ctx->BringupFailures >= DISPEXT_BRINGUP_MAX_TRIES ||
        (Ctx->Board == DISPEXT_BOARD_J773G && Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_READY &&
         Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_ADOPTED))
        return;
    if (NT_SUCCESS(DispExtBringupPipeline(Ctx)))
        Ctx->BringupFailures = 0u;
    else
        Ctx->BringupFailures++;
    if (Ctx->Crashed)
        Ctx->Status.State = APPLE_DISPEXT_STATE_ERROR;
}

/* One worker pass, lock held (split out of the thread so the host tests drive it: V-03).
 * WaitSt is what the 10 ms wait returned, STATUS_WAIT_1 being a RECONNECT. J773G: HPD is
 * believed low only once it has read low (0; -1 = unreadable does not count) for
 * DISPEXT_HPD_UNPLUG_MS, both to drop a link and to give a failed plug fresh tries. */
static VOID DispExtWorkerTick(_Inout_ PDISPEXT_CONTEXT Ctx, _In_ NTSTATUS WaitSt, _Inout_ uint32_t *HotplugTick)
{
    if (Ctx->Owner && (DispExtGetFile(Ctx->Owner)->Closing ||
                       Ctx->Status.State == APPLE_DISPEXT_STATE_ERROR))
        (VOID)DispExtReturnBoot(Ctx);
    if (Ctx->Crashed)
        Ctx->Status.State = APPLE_DISPEXT_STATE_ERROR;
    if (WaitSt == STATUS_WAIT_1) {
        KeClearEvent(&Ctx->ReconnectEvent);
        if (!Ctx->Crashed) {
            if (Ctx->Status.State == APPLE_DISPEXT_STATE_STREAMING ||
                Ctx->Status.State == APPLE_DISPEXT_STATE_HPD_HIGH) {
                DispExtTeardownLink(Ctx);
                DispExtSleepMs(100u);
            }
            Ctx->BringupFailures = 0u;
            DispExtTryBringup(Ctx);
        }
    } else if (Ctx->Status.State >= APPLE_DISPEXT_STATE_RTKIT_UP &&
               Ctx->Status.State != APPLE_DISPEXT_STATE_ERROR) {
        DispExtPumpOnce(Ctx);
        DispExtDrainIbootRx(Ctx);
        DispExtDrainDptxRx(Ctx);

        /* Ultra-fast hotplug poll: 50ms while streaming or waiting for replug (with backoff on failure) */
        (*HotplugTick)++;
        if (Ctx->Status.State >= APPLE_DISPEXT_STATE_DPTX_READY && *HotplugTick >= 1u) {
            APPLE_TYPEC_DP_STATE_REQUEST StateReq;
            APPLE_TYPEC_DP_STATE_RESPONSE StateResp;
            BOOLEAN HpdLowHeld = FALSE;
            *HotplugTick = 0;
            RtlZeroMemory(&StateReq, sizeof(StateReq));
            RtlZeroMemory(&StateResp, sizeof(StateResp));
            StateReq.PortIndex = Ctx->PortIndex;
            if (NT_SUCCESS(DispExtCallTypeCIoctl(Ctx,
                    IOCTL_APPLE_TYPEC_DP_GET_STATE,
                    &StateReq, sizeof(StateReq),
                    &StateResp, sizeof(StateResp)))) {
                if (Ctx->Board == DISPEXT_BOARD_J773G) {
                    /* the PS190 blinks HPD as it powers up and a monitor drops it for a
                     * second or so when it wakes or switches inputs (Linux dcp-hdmi.c/.h):
                     * an unplug is believed only after HPD read low (not unreadable) for
                     * DISPEXT_HPD_UNPLUG_MS, while a link is up and in DPTX_READY alike. The
                     * poll period is the loop's (about 10 ms), so this is measured in time,
                     * not samples. */
                    int Hpd = DispExtJ773gHpd(Ctx);
                    ULONGLONG Now = KeQueryInterruptTime();
                    if (Hpd != 0) {
                        Ctx->HpdLowSince = 0u;
                    } else if (Ctx->HpdLowSince == 0u) {
                        Ctx->HpdLowSince = Now ? Now : 1u;
                    }
                    HpdLowHeld = (Hpd == 0 &&
                                  Now - Ctx->HpdLowSince >= (ULONGLONG)DISPEXT_HPD_UNPLUG_MS * 10000u);
                    if (StateResp.DpConn == 0u && Ctx->Status.State != APPLE_DISPEXT_STATE_DPTX_READY &&
                        !HpdLowHeld) {
                        StateResp.DpConn = 1u;
                    }
                }
                if ((Ctx->Status.State == APPLE_DISPEXT_STATE_STREAMING ||
                     (Ctx->Board == DISPEXT_BOARD_J773G &&
                      Ctx->Status.State == APPLE_DISPEXT_STATE_HPD_HIGH)) &&
                    StateResp.DpConn == 0u) {
                    DispExtTeardownLink(Ctx);
                } else if (Ctx->Status.State == APPLE_DISPEXT_STATE_DPTX_READY && StateResp.DpConn != 0u) {
                    if (Ctx->BringupFailures < DISPEXT_BRINGUP_MAX_TRIES) {
                        DispExtSleepMs(5u);
                        DispExtTryBringup(Ctx);
                        if (Ctx->BringupFailures)
                            DispExtSleepMs(100u);
                    }
                } else if (Ctx->Status.State == APPLE_DISPEXT_STATE_DPTX_READY &&
                           (Ctx->Board != DISPEXT_BOARD_J773G || HpdLowHeld)) {
                    /* HPD low (J773G: held, V3): the next plug gets fresh tries. A blink or an
                     * unreadable sample does not, or a pulsing monitor retries forever. */
                    Ctx->BringupFailures = 0u;
                }
            }
        }
    }
}

static VOID DispExtWorkerThreadRoutine(_In_ PVOID StartContext)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)StartContext;
    uint32_t HotplugTick = 0;

    /* Short initial delay so AppleTypeC is up first */
    DispExtSleepMs(250u);

    if (DispExtLock(Ctx, 1000)) {
        if (!Ctx->Stopping) DispExtTryBringup(Ctx);
        KeReleaseMutex(&Ctx->Lock, FALSE);
    }

    while (!InterlockedCompareExchange(&Ctx->Stopping, 0, 0)) {
        LARGE_INTEGER Timeout;
        NTSTATUS WaitSt;
        PVOID Events[2] = { &Ctx->StopEvent, &Ctx->ReconnectEvent };

        Timeout.QuadPart = -(10LL * 10000LL); /* 10 ms poll */
        WaitSt = KeWaitForMultipleObjects(2, Events, WaitAny, Executive, KernelMode, FALSE, &Timeout, NULL);
        if (WaitSt == STATUS_WAIT_0) {
            break;
        }

        if (!DispExtLock(Ctx, 100))
            continue;
        DispExtWorkerTick(Ctx, WaitSt, &HotplugTick);
        KeReleaseMutex(&Ctx->Lock, FALSE);
    }

    PsTerminateSystemThread(STATUS_SUCCESS);
}

/* -------------------------------------------------------------------------
 * Live-session adoption (H1): descriptor, inert start, adoption, boot surface
 * ------------------------------------------------------------------------- */

/* The record's ACPI path must parse the WDK's layout, not just the host copy in the core. */
C_ASSERT(ACPI_EVAL_OUTPUT_BUFFER_SIGNATURE == DISPEXT_ACPI_OUT_SIGNATURE);
C_ASSERT(FIELD_OFFSET(ACPI_EVAL_OUTPUT_BUFFER, Argument) == DISPEXT_ACPI_OUT_HEADER);
C_ASSERT(FIELD_OFFSET(ACPI_METHOD_ARGUMENT, Data) == DISPEXT_ACPI_ARG_HEADER);
C_ASSERT(ACPI_METHOD_ARGUMENT_STRING == DISPEXT_ACPI_ARG_STRING);
C_ASSERT(ACPI_METHOD_ARGUMENT_BUFFER == DISPEXT_ACPI_ARG_BUFFER);
C_ASSERT(ACPI_METHOD_ARGUMENT_PACKAGE == DISPEXT_ACPI_ARG_PACKAGE);

#define DISPEXT_ADOPT_DSD_CAP 4096u

/* Evaluate DCX0's _DSD through the ACPI driver below this FDO. */
static NTSTATUS DispExtAdoptEvalDsd(WDFDEVICE Device, uint8_t *Out, ULONG Cap, ULONG *Len)
{
    ACPI_EVAL_INPUT_BUFFER In;
    WDF_MEMORY_DESCRIPTOR InDesc, OutDesc;
    ULONG_PTR Bytes = 0;
    NTSTATUS Status;

    RtlZeroMemory(&In, sizeof(In));
    In.Signature = ACPI_EVAL_INPUT_BUFFER_SIGNATURE;
    In.MethodNameAsUlong = (ULONG)'DSD_';
    WDF_MEMORY_DESCRIPTOR_INIT_BUFFER(&InDesc, &In, sizeof(In));
    WDF_MEMORY_DESCRIPTOR_INIT_BUFFER(&OutDesc, Out, Cap);
    Status = WdfIoTargetSendIoctlSynchronously(WdfDeviceGetIoTarget(Device), NULL,
                                               IOCTL_ACPI_EVAL_METHOD, &InDesc, &OutDesc, NULL, &Bytes);
    *Len = (NT_SUCCESS(Status) && Bytes <= Cap) ? (ULONG)Bytes : 0u;
    return Status;
}

/* One adoption per boot: the nonce is kept in a volatile subkey of the service's Parameters
 * key (HKLM\...\Services\AppleDisplayExt\Parameters\AdoptThisBoot), which the next boot does
 * not have. Not the devnode's hardware key: uninstalling the device and scanning for hardware
 * in the same boot drops that key with the devnode, and the new devnode would adopt the same
 * descriptor again with stale seq/CmdId (V-02). *Fresh is TRUE only if this call recorded it. */
static NTSTATUS DispExtAdoptConsume(WDFDEVICE Device, uint64_t Nonce, BOOLEAN *Fresh)
{
    WDFKEY Params = NULL, Boot = NULL;
    DECLARE_CONST_UNICODE_STRING(Sub, L"AdoptThisBoot");
    DECLARE_CONST_UNICODE_STRING(Val, L"Nonce");
    ULONG64 Seen = 0;
    ULONG Len = 0, Type = 0;
    NTSTATUS Status;

    UNREFERENCED_PARAMETER(Device);
    *Fresh = FALSE;
    Status = WdfDriverOpenParametersRegistryKey(WdfGetDriver(), KEY_ALL_ACCESS,
                                                WDF_NO_OBJECT_ATTRIBUTES, &Params);
    if (!NT_SUCCESS(Status))
        return Status;
    Status = WdfRegistryCreateKey(Params, &Sub, KEY_ALL_ACCESS, REG_OPTION_VOLATILE, NULL,
                                  WDF_NO_OBJECT_ATTRIBUTES, &Boot);
    if (NT_SUCCESS(Status)) {
        Status = WdfRegistryQueryValue(Boot, &Val, sizeof(Seen), &Seen, &Len, &Type);
        if (NT_SUCCESS(Status) && Type == REG_BINARY && Len == sizeof(Seen) && Seen == Nonce) {
            Status = STATUS_SUCCESS; /* already adopted this boot */
        } else {
            Status = WdfRegistryAssignValue(Boot, &Val, REG_BINARY, sizeof(Nonce), &Nonce);
            *Fresh = NT_SUCCESS(Status);
        }
        WdfRegistryClose(Boot);
    }
    WdfRegistryClose(Params);
    return Status;
}

/* PrepareHardware, J773G: read and check the boot owner's descriptor. Leaves AdoptState READY
 * (the worker adopts) or INERT with the reason; maps nothing and never reaches the DCP. */
static VOID DispExtAdoptPrepare(WDFDEVICE Device, PDISPEXT_CONTEXT Ctx)
{
    static const DISPEXT_ADOPT_EXPECT Expect = {
        T8132_DCPEXT0_COPROC_PA, T8132_DART_DCPEXT0_SID, T8132_DART_DISPEXT0_SID
    };
    uint8_t Raw[sizeof(DISPEXT_ADOPT_DESC)];
    uint8_t *Out;
    ULONG OutLen = 0;
    const char *Hex = NULL;
    size_t HexLen = 0, RawLen = 0;
    uint32_t Reason, Detail = 0;
    BOOLEAN Fresh = FALSE;
    NTSTATUS Status;

    RtlZeroMemory(&Ctx->Adopt, sizeof(Ctx->Adopt));
    Ctx->Status.AdoptState = APPLE_DISPEXT_ADOPT_INERT;
    Ctx->Status.AdoptLiveEndpoints = 0u;
    Ctx->Status.AdoptNonce = 0u;
    Ctx->Status.HandoffAvailable = 0u;
    Out = (uint8_t *)ExAllocatePool2(POOL_FLAG_PAGED, DISPEXT_ADOPT_DSD_CAP, DISPEXT_TAG);
    if (Out == NULL) {
        Reason = APPLE_DISPEXT_ADOPT_R_ACPI;
        Detail = (uint32_t)STATUS_INSUFFICIENT_RESOURCES;
    } else {
        Status = DispExtAdoptEvalDsd(Device, Out, DISPEXT_ADOPT_DSD_CAP, &OutLen);
        if (!NT_SUCCESS(Status)) {
            Reason = APPLE_DISPEXT_ADOPT_R_ACPI;
            Detail = (uint32_t)Status;
        } else {
            Reason = DispExtAdoptFindDsdString(Out, OutLen, DISPEXT_ADOPT_PROPERTY, &Hex, &HexLen);
            if (Reason == APPLE_DISPEXT_ADOPT_R_OK)
                Reason = DispExtAdoptHexDecode(Hex, HexLen, Raw, sizeof(Raw), &RawLen);
            if (Reason == APPLE_DISPEXT_ADOPT_R_OK)
                Reason = DispExtAdoptValidate(Raw, RawLen, &Expect, &Ctx->Adopt, &Detail);
        }
        ExFreePoolWithTag(Out, DISPEXT_TAG);
    }
    if (Reason == APPLE_DISPEXT_ADOPT_R_OK) {
        Ctx->Status.AdoptNonce = Ctx->Adopt.BootNonce;
        Status = DispExtAdoptConsume(Device, Ctx->Adopt.BootNonce, &Fresh);
        if (!Fresh) {
            Reason = APPLE_DISPEXT_ADOPT_R_CONSUMED;
            Detail = (uint32_t)Status;
        }
    }
    Ctx->Status.AdoptReason = Reason;
    Ctx->Status.AdoptDetail = Detail;
    if (Reason != APPLE_DISPEXT_ADOPT_R_OK) {
        RtlZeroMemory(&Ctx->Adopt, sizeof(Ctx->Adopt));
        KdPrintEx((DPFLTR_IHVDRIVER_ID, DPFLTR_WARNING_LEVEL,
                   "AppleDisplayExt: dcpext0 not adopted (reason %u, detail 0x%x): inert\n", Reason, Detail));
        return;
    }
    Ctx->Status.AdoptLiveEndpoints = Ctx->Adopt.AfkLive;
    Ctx->Status.BootSurfaceIova = Ctx->Adopt.Surface.Iova;
    Ctx->Status.BootSurfaceWidth = Ctx->Adopt.Surface.Width;
    Ctx->Status.BootSurfaceHeight = Ctx->Adopt.Surface.Height;
    Ctx->Status.AdoptState = APPLE_DISPEXT_ADOPT_READY;
}

/* The descriptor is the boot-handoff provider: the surface to give back is the boot owner's. */
static NTSTATUS DispExtAdoptAcquire(PVOID Context, DISPEXT_SCANOUT *Previous)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Context;
    const DISPEXT_ADOPT_SURFACE *S = &Ctx->Adopt.Surface;
    if (Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_ADOPTED)
        return STATUS_DEVICE_NOT_READY;
    RtlCopyMemory(Previous->Timing, S->Timing, sizeof(Previous->Timing));
    RtlCopyMemory(Previous->Color, S->Color, sizeof(Previous->Color));
    Previous->Iova = S->Iova;
    Previous->Width = S->Width;
    Previous->Height = S->Height;
    Previous->Stride = S->Stride;
    Previous->Format = S->Format;
    Previous->Colorspace = S->Colorspace;
    Previous->Eotf = S->Eotf;
    return STATUS_SUCCESS;
}

/* Not restored: the boot surface is not known to be on screen any more, so no second take-over. */
static VOID DispExtAdoptFinish(PVOID Context, BOOLEAN Restored)
{
    PDISPEXT_CONTEXT Ctx = (PDISPEXT_CONTEXT)Context;
    if (!Restored)
        Ctx->Status.HandoffAvailable = 0u;
}

static VOID DispExtAdoptUnmapViews(PDISPEXT_CONTEXT Ctx)
{
    uint32_t i;
    for (i = 0; i < DISPEXT_ADOPT_MAX_AFK; i++) {
        if (Ctx->AdoptView[i] != NULL)
            MmUnmapIoSpace(Ctx->AdoptView[i], Ctx->AdoptViewSize[i]);
        Ctx->AdoptView[i] = NULL;
        Ctx->AdoptViewSize[i] = 0;
    }
}

/* Lock held. The boot surface was given back before this; the live rings stay the firmware's
 * (DX-04): only this driver's CPU views of them go. */
static VOID DispExtAdoptRelease(PDISPEXT_CONTEXT Ctx)
{
    DispExtAdoptUnmapViews(Ctx);
    if (Ctx->Status.AdoptState == APPLE_DISPEXT_ADOPT_ADOPTED ||
        Ctx->Status.AdoptState == APPLE_DISPEXT_ADOPT_READY)
        Ctx->Status.AdoptState = APPLE_DISPEXT_ADOPT_RETURNED;
    Ctx->Status.HandoffAvailable = 0u;
}

/* Sticky: nothing was sent, nothing is retried on this context. */
static NTSTATUS DispExtAdoptFail(PDISPEXT_CONTEXT Ctx, uint32_t Reason, uint32_t Detail)
{
    DispExtAdoptUnmapViews(Ctx);
    Ctx->Status.AdoptState = APPLE_DISPEXT_ADOPT_FAILED;
    Ctx->Status.AdoptReason = Reason;
    Ctx->Status.AdoptDetail = Detail;
    Ctx->Status.LastError = -320 - (int32_t)Reason;
    Ctx->Status.HandoffAvailable = 0u;
    KdPrintEx((DPFLTR_IHVDRIVER_ID, DPFLTR_ERROR_LEVEL,
               "AppleDisplayExt: dcpext0 adoption refused (reason %u, detail 0x%x)\n", Reason, Detail));
    return STATUS_DEVICE_NOT_READY;
}

static struct asi_dcp_afk_transport *DispExtAdoptTransport(PDISPEXT_CONTEXT Ctx, const DISPEXT_ADOPT_AFK *E)
{
    switch (E->Ep) {
    case DISPEXT_EP_SYSTEM:    return &Ctx->AfkSystem;
    case DISPEXT_EP_IBOOT:     return &Ctx->AfkIboot;
    case DISPEXT_EP_DPTX_CTRL: return &Ctx->AfkDptxCtrl;
    default:
        return E->Service == DISPEXT_ADOPT_SVC_DPTX_PORT ? &Ctx->AfkDptx : &Ctx->AfkDptxAlt;
    }
}

/*
 * Step 3 on J773G, lock held, windows mapped, DARTs attached, PHY adopted. The RTKit and AFK
 * runtimes are set to the state the boot owner's handshake left (AppleDisplayExtAdoptCore.h):
 * the only DCP access is one read of CPU_CONTROL. On success the session is this driver's
 * (State DPTX_READY, services known, the descriptor's surface the one to give back).
 */
static NTSTATUS DispExtAdoptSession(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    const DISPEXT_ADOPT_DESC *D = &Ctx->Adopt;
    struct ntasi_asc_ops AscOps;
    struct asi_dcp_rtkit_transport_ops RtkitOps;
    struct asi_dcp_afk_transport_ops AfkOps;
    struct asi_dcp_iboot_runtime_ops IbootOps;
    uint32_t i, Cpu;
    int rc;
    NTSTATUS Status;

    if (Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_READY)
        return STATUS_DEVICE_NOT_READY;
    Ctx->Status.LastStep = STEP_RTKIT_BOOT;
    if (!Ctx->PhyAdopted || Ctx->Phy.rate != D->LinkRateMbps || Ctx->Phy.active_lanes != D->Lanes)
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_LINK, Ctx->Phy.rate << 8 | Ctx->Phy.active_lanes);
    Cpu = DispExtAscCpuRead32(Ctx, NTASI_ASC_CPU_CONTROL);
    if ((Cpu & NTASI_ASC_CPU_CONTROL_START) == 0u)
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_CPU, Cpu);

    RtlZeroMemory(&AscOps, sizeof(AscOps));
    AscOps.cpu_read32 = DispExtAscCpuRead32;
    AscOps.cpu_write32 = DispExtAscCpuWrite32;
    AscOps.mailbox_read32 = DispExtAscMboxRead32;
    AscOps.mailbox_read64 = DispExtAscMboxRead64;
    AscOps.mailbox_write64 = DispExtAscMboxWrite64;
    AscOps.mailbox_write_pair = DispExtAscMboxWritePair;
    AscOps.service = DispExtAscService;
    rc = ntasi_asc_init_variant(&Ctx->Asc, &AscOps, &ntasi_asc_hw_v4, Ctx, 200000u);
    if (rc != 0)
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_RTKIT, (uint32_t)rc);
    RtlZeroMemory(&RtkitOps, sizeof(RtkitOps));
    RtkitOps.allocate_pages = DispExtRtkitAllocPages;
    RtkitOps.release_pages = DispExtRtkitReleasePages;
    RtkitOps.crashed = DispExtRtkitCrashed;
    rc = asi_dcp_rtkit_transport_init(&Ctx->Rtkit, &Ctx->DcpDart.Runtime, &Ctx->Asc, &RtkitOps, Ctx, 200000u);
    if (rc != 0)
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_RTKIT, (uint32_t)rc);
    Ctx->Rtkit.rtkit.compat_flags = NTASI_RTKIT_COMPAT_LINUX_DCP_T8142;
    DispExtAdoptRtkit(&Ctx->Rtkit.rtkit, D);
    Ctx->Status.RtkitEndpointsMask =
        ((uint64_t)Ctx->Rtkit.rtkit.advertised_endpoints[1] << 32) |
        (uint64_t)Ctx->Rtkit.rtkit.advertised_endpoints[0];

    Ctx->Status.LastStep = STEP_START_AFK;
    RtlZeroMemory(&AfkOps, sizeof(AfkOps));
    AfkOps.allocate_pages = DispExtAfkAllocPages;
    AfkOps.release_pages = DispExtAfkReleasePages;
    AfkOps.send = DispExtAfkSend;
    AfkOps.read_barrier = DispExtMemoryBarrier;
    AfkOps.write_barrier = DispExtMemoryBarrier;
    for (i = 0; i < D->NAfk; i++) {
        const DISPEXT_ADOPT_AFK *E = &D->Afk[i];
        struct asi_dcp_afk_transport *T = DispExtAdoptTransport(Ctx, E);
        PHYSICAL_ADDRESS Pa;
        uint64_t Dva = 0;
        /* V4: the CPU view must be the memory the DCP reads. Read-only walk of the inherited
         * dart-dcpext0 tables: [Iova, Iova+Size) has to translate page by page to
         * [Phys, Phys+Size). The root encodes the DVA bits below its span only; the bits
         * above it are not in the tables and are taken from the record. */
        if (!NT_SUCCESS(AppleDisplayDartPlatformFindInheritedMapping(&Ctx->DcpDart, E->Phys, E->Size, &Dva)) ||
            (Dva & (NTASI_DART_INHERITED_ROOT_SPAN - 1u)) != (E->Iova & (NTASI_DART_INHERITED_ROOT_SPAN - 1u)))
            return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_MAP, 0x100u | E->Ep);
        Pa.QuadPart = (LONGLONG)E->Phys;
        Ctx->AdoptView[i] = (PUCHAR)MmMapIoSpaceEx(Pa, E->Size, PAGE_READWRITE | PAGE_NOCACHE);
        if (Ctx->AdoptView[i] == NULL)
            return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_MAP, E->Ep);
        Ctx->AdoptViewSize[i] = E->Size;
        if (asi_dcp_afk_transport_init(T, &Ctx->DcpDart.Runtime, E->Ep, &AfkOps, Ctx) != 0)
            return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_AFK, E->Ep);
        if (DispExtAdoptAfk(&T->afk, Ctx->AdoptView[i], E) != APPLE_DISPEXT_ADOPT_R_OK)
            return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_RING, E->Ep);
        /* the DART mapping is the boot owner's: recorded, never unmapped by this driver */
        T->iova = E->Iova;
        T->mapped_length = E->Size;
        T->firmware_has_buffer = 1u;
        switch (E->Service) {
        case DISPEXT_ADOPT_SVC_IBOOT:
            Ctx->IbootAnnounced = TRUE;
            Ctx->IbootWireV2 = TRUE;
            Ctx->IbootChannel = E->Channel;
            Ctx->IbootSeq = E->NextSeq;
            Ctx->IbootCmdId = (uint8_t)(E->NextCmdId - 1u); /* DispExtIbootCmd pre-increments */
            break;
        case DISPEXT_ADOPT_SVC_DPTX_PORT:
            Ctx->DptxAnnounced = TRUE;
            Ctx->DptxWireV2 = TRUE;
            Ctx->DptxChannel = E->Channel;
            Ctx->DptxSeq = E->NextSeq;
            Ctx->DptxCmdId = (uint8_t)(E->NextCmdId - 1u);
            Ctx->DptxSvc = &Ctx->AfkDptx;
            Ctx->DptxSvcEp = E->Ep;
            Ctx->Status.DptxEndpoint = E->Ep;
            break;
        case DISPEXT_ADOPT_SVC_DPTX_CTRL:
            Ctx->CtrlSeq = E->NextSeq;
            break;
        default:
            break;
        }
    }

    /* this driver's OOL buffers, passed by IOVA with each command */
    Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->DptxTxBuf);
    if (NT_SUCCESS(Status))
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->DptxRxBuf);
    if (NT_SUCCESS(Status))
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->IbootTxBuf);
    if (NT_SUCCESS(Status))
        Status = DispExtAllocAndMapDmaBuf(&Ctx->DcpDart.Runtime, DISPEXT_OOL_BUF_SIZE, MmNonCached, &Ctx->IbootRxBuf);
    if (!NT_SUCCESS(Status))
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_MAP, (uint32_t)Status);
    RtlZeroMemory(&IbootOps, sizeof(IbootOps));
    IbootOps.allocate_pages = DispExtIbootAllocPages;
    IbootOps.release_pages = DispExtIbootReleasePages;
    IbootOps.pump = DispExtPumpOnce;
    IbootOps.read_barrier = DispExtMemoryBarrier;
    IbootOps.write_barrier = DispExtMemoryBarrier;
    rc = asi_dcp_iboot_runtime_init(&Ctx->Iboot, &Ctx->AfkIboot, &Ctx->DcpDart.Runtime, &IbootOps, Ctx, 200000u);
    if (rc != 0)
        return DispExtAdoptFail(Ctx, APPLE_DISPEXT_ADOPT_R_SERVICE, (uint32_t)rc);

    RtlZeroMemory(&Ctx->Handoff, sizeof(Ctx->Handoff));
    Ctx->Handoff.Interface.Context = Ctx;
    Ctx->Handoff.Acquire = DispExtAdoptAcquire;
    Ctx->Handoff.Finish = DispExtAdoptFinish;
    Ctx->Status.HandoffAvailable = 1u;
    Ctx->Status.AdoptState = APPLE_DISPEXT_ADOPT_ADOPTED;
    Ctx->Status.AdoptReason = APPLE_DISPEXT_ADOPT_R_OK;
    Ctx->Status.State = APPLE_DISPEXT_STATE_DPTX_READY;
    Ctx->Status.LastStep = STEP_DISCOVER_SERVICES;
    return STATUS_SUCCESS;
}

/* -------------------------------------------------------------------------
 * IOCTL Dispatch
 * ------------------------------------------------------------------------- */

static VOID DispExtEvtIoDeviceControl(
    _In_ WDFQUEUE Queue,
    _In_ WDFREQUEST Request,
    _In_ size_t OutputBufferLength,
    _In_ size_t InputBufferLength,
    _In_ ULONG IoControlCode)
{
    WDFDEVICE Device = WdfIoQueueGetDevice(Queue);
    PDISPEXT_CONTEXT Ctx = DispExtGetContext(Device);
    NTSTATUS Status = STATUS_SUCCESS;
    size_t BytesReturned = 0;

    WDFFILEOBJECT File = WdfRequestGetFileObject(Request);

    /* Serialize snapshots with catalog construction, swaps and unplug.
     * A busy snapshot is transient, never a monitor departure. */
    if (!DispExtLock(Ctx, IoControlCode == IOCTL_APPLE_DISPEXT_RELEASE_MODE ? 3000 : 100)) {
        WdfRequestComplete(Request, STATUS_DEVICE_BUSY);
        return;
    }
    /* After ReleaseHardware the register windows are unmapped: only the snapshot is served. */
    /* J773G without an adopted session (inert, failed, released): only the status is served */
    if ((Ctx->Retired || (Ctx->Board == DISPEXT_BOARD_J773G &&
                          Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_ADOPTED)) &&
        IoControlCode != IOCTL_APPLE_DISPEXT_GET_STATUS) {
        KeReleaseMutex(&Ctx->Lock, FALSE);
        WdfRequestComplete(Request, STATUS_DEVICE_NOT_READY);
        return;
    }
    switch (IoControlCode) {
    case IOCTL_APPLE_DISPEXT_GET_STATUS: {
        APPLE_DISPEXT_STATUS *OutStatus = NULL;
        if (OutputBufferLength < sizeof(APPLE_DISPEXT_STATUS)) {
            Status = STATUS_BUFFER_TOO_SMALL;
            break;
        }
        Status = WdfRequestRetrieveOutputBuffer(Request, sizeof(APPLE_DISPEXT_STATUS), (PVOID *)&OutStatus, NULL);
        if (!NT_SUCCESS(Status)) break;

        RtlCopyMemory(OutStatus, &Ctx->Status, sizeof(APPLE_DISPEXT_STATUS));
        BytesReturned = sizeof(APPLE_DISPEXT_STATUS);
        break;
    }

    case IOCTL_APPLE_DISPEXT_TEST_PATTERN: {
        if (Ctx->Board == DISPEXT_BOARD_J773G) {
            Status = STATUS_NOT_SUPPORTED;
            break;
        }
        uint32_t Variant = 0;
        uint32_t *InVar = NULL;
        if (InputBufferLength >= sizeof(uint32_t) &&
            NT_SUCCESS(WdfRequestRetrieveInputBuffer(Request, sizeof(uint32_t), (PVOID *)&InVar, NULL))) {
            Variant = *InVar;
        }
        if (!DispExtMayPresent(Ctx, File)) {
            Status = STATUS_DEVICE_NOT_READY;
        } else {
            uint32_t Back = (Ctx->FrontFb + 1u) % DISPEXT_FB_COUNT;
            DispExtDrawTestPattern(
                Ctx->Fb[Back].CpuVa, Ctx->Status.ActiveWidth, Ctx->Status.ActiveHeight,
                Ctx->Status.ActiveStride, Variant);
            Status = DispExtSwapBuffer(Ctx, Back);
        }
        break;
    }

    case IOCTL_APPLE_DISPEXT_PRESENT_FRAME: {
        APPLE_DISPEXT_PRESENT_REQ *ReqHdr = NULL;
        uint8_t *PixelBuf = NULL;
        size_t PixelLen = 0;

        if (InputBufferLength < sizeof(APPLE_DISPEXT_PRESENT_REQ)) {
            Status = STATUS_BUFFER_TOO_SMALL;
            break;
        }
        Status = WdfRequestRetrieveInputBuffer(Request, sizeof(APPLE_DISPEXT_PRESENT_REQ), (PVOID *)&ReqHdr, NULL);
        if (!NT_SUCCESS(Status)) break;

        if ((ReqHdr->Flags & APPLE_DISPEXT_PRESENT_FLAG_BLANK) != 0u) {
            if (!DispExtMayPresent(Ctx, File)) {
                Status = STATUS_DEVICE_NOT_READY;
            } else {
                uint32_t Back = (Ctx->FrontFb + 1u) % DISPEXT_FB_COUNT;
                uint32_t y, x;
                uint32_t W = Ctx->Status.ActiveWidth;
                uint32_t H = Ctx->Status.ActiveHeight;
                uint32_t Stride = Ctx->Status.ActiveStride;
                if (!Ctx->Fb[Back].Mapped || Ctx->Fb[Back].CpuVa == NULL ||
                    W == 0u || H == 0u || (uint64_t)W * 4u > (uint64_t)Stride ||
                    (uint64_t)H * (uint64_t)Stride > (uint64_t)Ctx->Fb[Back].Size) {
                    Status = STATUS_DEVICE_NOT_READY;
                } else {
                    for (y = 0; y < H; y++) {
                        uint32_t *Row = (uint32_t *)(Ctx->Fb[Back].CpuVa + (size_t)y * Stride);
                        for (x = 0; x < W; x++) Row[x] = 0xFF000000u;
                    }
                    KeMemoryBarrier();
                    Status = DispExtSwapBuffer(Ctx, Back);
                }
            }
            break;
        }

        Status = WdfRequestRetrieveOutputBuffer(Request, 4u, (PVOID *)&PixelBuf, &PixelLen);
        if (!NT_SUCCESS(Status)) break;

        if (!DispExtMayPresent(Ctx, File)) {
            Status = STATUS_DEVICE_NOT_READY;
        } else if (ReqHdr->Width == 0u || ReqHdr->Height == 0u ||
                   Ctx->Status.ActiveWidth == 0u || Ctx->Status.ActiveHeight == 0u) {
            Status = STATUS_INVALID_PARAMETER;
        } else {
            uint32_t Back = (Ctx->FrontFb + 1u) % DISPEXT_FB_COUNT;
            uint32_t ActiveW = Ctx->Status.ActiveWidth;
            uint32_t ActiveH = Ctx->Status.ActiveHeight;
            uint32_t CopyW = (ReqHdr->Width < ActiveW) ? ReqHdr->Width : ActiveW;
            uint32_t CopyH = (ReqHdr->Height < ActiveH) ? ReqHdr->Height : ActiveH;
            uint64_t SrcPitch64 = ReqHdr->Pitch ? (uint64_t)ReqHdr->Pitch : ((uint64_t)ReqHdr->Width * 4ull);
            uint32_t DstStride = Ctx->Status.ActiveStride;
            uint64_t RowBytes64 = (uint64_t)CopyW * 4ull;
            uint64_t ActiveRowBytes64 = (uint64_t)ActiveW * 4ull;
            uint64_t NeededSrc = (uint64_t)(CopyH - 1u) * SrcPitch64 + RowBytes64;
            uint64_t NeededDst = (uint64_t)ActiveH * (uint64_t)DstStride;
            uint8_t *Dst = Ctx->Fb[Back].CpuVa;
            uint32_t y;

            /* B's bounds (64-bit NeededSrc/NeededDst, pitch and stride) plus gpu-02's
             * exact-size rule: the frame must match the committed mode. */
            if (Dst == NULL || !Ctx->Fb[Back].Mapped ||
                ReqHdr->Width != ActiveW || ReqHdr->Height != ActiveH ||
                SrcPitch64 < RowBytes64 || ActiveRowBytes64 > (uint64_t)DstStride ||
                NeededDst > (uint64_t)Ctx->Fb[Back].Size ||
                NeededSrc > (uint64_t)PixelLen) {
                Status = STATUS_INVALID_BUFFER_SIZE;
            } else {
                size_t SrcPitch = (size_t)SrcPitch64;
                size_t RowBytes = (size_t)RowBytes64;
                if (CopyW == ActiveW && CopyH == ActiveH &&
                    SrcPitch == (size_t)DstStride && RowBytes == (size_t)DstStride) {
                    RtlCopyMemory(Dst, PixelBuf, (size_t)NeededDst);
                } else {
                    for (y = 0; y < CopyH; y++) {
                        uint8_t *DstRow = Dst + (size_t)y * DstStride;
                        RtlCopyMemory(DstRow, PixelBuf + (size_t)y * SrcPitch, RowBytes);
                        if (CopyW < ActiveW) {
                            RtlZeroMemory(DstRow + RowBytes, (size_t)(ActiveW - CopyW) * 4u);
                        }
                    }
                    for (y = CopyH; y < ActiveH; y++) {
                        RtlZeroMemory(Dst + (size_t)y * DstStride, (size_t)ActiveW * 4u);
                    }
                }
                KeMemoryBarrier();
                Status = DispExtSwapBuffer(Ctx, Back);
            }
        }
        break;
    }

    case IOCTL_APPLE_DISPEXT_SET_MODE: {
        APPLE_DISPEXT_SET_MODE_REQ *ModeReq;
        Status = WdfRequestRetrieveInputBuffer(Request, sizeof(*ModeReq), (PVOID *)&ModeReq, NULL);
        if (!NT_SUCCESS(Status)) break;
        Status = DispExtCommit(Ctx, File, ModeReq);
        break;
    }
    case IOCTL_APPLE_DISPEXT_RELEASE_MODE:
        if (File && Ctx->Owner == File)
            Status = DispExtReturnBoot(Ctx);
        else if (Ctx->Owner)
            Status = STATUS_DEVICE_NOT_READY;
        break;

    case IOCTL_APPLE_DISPEXT_RECONNECT:
        if (Ctx->Crashed) {
            Status = STATUS_DEVICE_NOT_READY; /* no cold start from Windows (DX-07) */
            break;
        }
        if (Ctx->Owner && Ctx->Owner != File) {
            Status = STATUS_DEVICE_BUSY;
            break;
        }
        KeSetEvent(&Ctx->ReconnectEvent, IO_NO_INCREMENT, FALSE);
        Status = STATUS_SUCCESS;
        break;

    case IOCTL_APPLE_DISPEXT_GET_COLOR_INFO: {
        APPLE_DISPEXT_COLOR_INFO *OutInfo = NULL;
        uint32_t i;
        if (OutputBufferLength < sizeof(APPLE_DISPEXT_COLOR_INFO)) {
            Status = STATUS_BUFFER_TOO_SMALL;
            break;
        }
        Status = WdfRequestRetrieveOutputBuffer(Request, sizeof(APPLE_DISPEXT_COLOR_INFO), (PVOID *)&OutInfo, NULL);
        if (!NT_SUCCESS(Status)) break;
        RtlZeroMemory(OutInfo, sizeof(*OutInfo));
        OutInfo->ActiveColorIdx  = Ctx->ActiveColorIdx;
        OutInfo->ColorModeCount  = Ctx->ColorModeCount;
        OutInfo->LayerFmt        = Ctx->LayerFmt ? Ctx->LayerFmt : ASI_DCP_FMT_BGRA;
        OutInfo->LayerColorspace = Ctx->LayerFmt ? Ctx->LayerColorspace : 2u;
        OutInfo->LayerEotf       = Ctx->LayerEotf ? Ctx->LayerEotf : ASI_DCP_EOTF_GAMMA_SDR;
        OutInfo->UseSetSurface   = Ctx->UseSetSurface;
        for (i = 0; i < Ctx->ColorModeCount && i < APPLE_DISPEXT_MAX_COLORS; i++) {
            const uint8_t *m = Ctx->RawColorModes[i];
            OutInfo->Modes[i].Valid       = *(const uint32_t *)(m + 0);
            OutInfo->Modes[i].Colorimetry = *(const uint32_t *)(m + 4);
            OutInfo->Modes[i].Eotf        = *(const uint32_t *)(m + 8);
            OutInfo->Modes[i].Encoding    = *(const uint32_t *)(m + 12);
            OutInfo->Modes[i].Bpp         = *(const uint32_t *)(m + 16);
            OutInfo->Modes[i].Pad         = *(const uint32_t *)(m + 20);
        }
        BytesReturned = sizeof(APPLE_DISPEXT_COLOR_INFO);
        break;
    }

    case IOCTL_APPLE_DISPEXT_SET_COLOR_CFG: {
        if (Ctx->Board == DISPEXT_BOARD_J773G) {
            /* DualBootM4: on J773G the colour mode goes through the same commit as a
             * mode set (catalogue check, pinned old mapping, restore on failure).
             * ColorIdx: 0xFFFFFFFE = pick HDR, 0xFFFFFFFD = pick SDR, 0xFFFFFFFF = keep,
             * anything else = that index if it fits the active timing. */
            APPLE_DISPEXT_COLOR_CFG *JCfg = NULL;
            APPLE_DISPEXT_SET_MODE_REQ JReq;
            uint32_t OldOverride = Ctx->ColorOverride, OldFmt = Ctx->LayerFmt;
            uint32_t OldCs = Ctx->LayerColorspace, OldEotf = Ctx->LayerEotf;
            uint32_t OldColor = Ctx->ActiveColorIdx;
            BOOLEAN OldSet = Ctx->ColorOverrideSet, OldHdr = Ctx->HdrWanted;
            if (InputBufferLength < sizeof(APPLE_DISPEXT_COLOR_CFG)) {
                Status = STATUS_BUFFER_TOO_SMALL;
                break;
            }
            Status = WdfRequestRetrieveInputBuffer(Request, sizeof(APPLE_DISPEXT_COLOR_CFG), (PVOID *)&JCfg, NULL);
            if (!NT_SUCCESS(Status)) break;
            if (Ctx->Status.State != APPLE_DISPEXT_STATE_STREAMING || !Ctx->Owner ||
                Ctx->ActiveTimingIdx >= Ctx->TimingModeCount ||
                Ctx->ActiveTimingIdx >= Ctx->Status.TimingModeCount || !DispExtConnected(Ctx)) {
                Status = STATUS_DEVICE_NOT_READY;
                break;
            }
            if (JCfg->ColorIdx == 0xFFFFFFFEu) {
                Ctx->HdrWanted = TRUE; Ctx->ColorOverrideSet = FALSE;
            } else if (JCfg->ColorIdx == 0xFFFFFFFDu) {
                Ctx->HdrWanted = FALSE; Ctx->ColorOverrideSet = FALSE;
            } else if (JCfg->ColorIdx != 0xFFFFFFFFu) {
                if (JCfg->ColorIdx >= Ctx->ColorModeCount) {
                    Status = STATUS_INVALID_PARAMETER;
                    break;
                }
                Ctx->ColorOverride = JCfg->ColorIdx; Ctx->ColorOverrideSet = TRUE;
            }
            /* 1) colour mode first, with the layer description that is known to work:
             *    DispExtCommit pins and restores the old scanout with these values. */
            JReq.Width = Ctx->Status.ActiveWidth;
            JReq.Height = Ctx->Status.ActiveHeight;
            JReq.RefreshQ16 = DispExtRefresh(&Ctx->Status.Modes[Ctx->ActiveTimingIdx]);
            JReq.Generation = Ctx->Status.Generation;
            JReq.TimingIndex = Ctx->ActiveTimingIdx;
            Status = DispExtCommit(Ctx, Ctx->Owner, &JReq);
            if (!NT_SUCCESS(Status)) {
                Ctx->ColorOverride = OldOverride; Ctx->ColorOverrideSet = OldSet; Ctx->HdrWanted = OldHdr;
                break;
            }
            /* 2) then the layer description, as one re-latch of the front buffer. A
             *    description the DCP refuses is undone and reported; it never reaches
             *    the restore path. */
            {
                uint32_t NewFmt = JCfg->LayerFmt != 0u ? JCfg->LayerFmt : Ctx->LayerFmt;
                uint32_t NewCs = JCfg->LayerColorspace != 0xFFFFFFFFu ? JCfg->LayerColorspace : Ctx->LayerColorspace;
                uint32_t NewEotf = JCfg->LayerEotf != 0u ? JCfg->LayerEotf : Ctx->LayerEotf;
                if (JCfg->LayerColorspace != 0xFFFFFFFFu && !NewFmt) NewFmt = ASI_DCP_FMT_BGRA;
                if (NewFmt != OldFmt || NewCs != OldCs || NewEotf != OldEotf) {
                    Ctx->LayerFmt = NewFmt; Ctx->LayerColorspace = NewCs; Ctx->LayerEotf = NewEotf;
                    Status = DispExtSwapBuffer(Ctx, Ctx->FrontFb);
                    if (!NT_SUCCESS(Status)) {
                        Ctx->LayerFmt = OldFmt; Ctx->LayerColorspace = OldCs; Ctx->LayerEotf = OldEotf;
                        (VOID)DispExtSwapBuffer(Ctx, Ctx->FrontFb);
                        Status = STATUS_NOT_SUPPORTED;
                    }
                }
            }
            UNREFERENCED_PARAMETER(OldColor);
            break;
        }
        APPLE_DISPEXT_COLOR_CFG *Cfg = NULL;
        if (InputBufferLength < sizeof(APPLE_DISPEXT_COLOR_CFG)) {
            Status = STATUS_BUFFER_TOO_SMALL;
            break;
        }
        Status = WdfRequestRetrieveInputBuffer(Request, sizeof(APPLE_DISPEXT_COLOR_CFG), (PVOID *)&Cfg, NULL);
        if (!NT_SUCCESS(Status)) break;

        if (!DispExtMayPresent(Ctx, File)) {
            Status = STATUS_DEVICE_NOT_READY;
        } else {
            if (Cfg->LayerFmt != 0u)        Ctx->LayerFmt = Cfg->LayerFmt;
            if (Cfg->LayerColorspace != 0xFFFFFFFFu) {
                if (!Ctx->LayerFmt) Ctx->LayerFmt = ASI_DCP_FMT_BGRA;
                Ctx->LayerColorspace = Cfg->LayerColorspace;
            }
            if (Cfg->LayerEotf != 0u)       Ctx->LayerEotf = Cfg->LayerEotf;
            Ctx->UseSetSurface = Cfg->UseSetSurface;

            if (Cfg->ColorIdx != 0xFFFFFFFFu && Cfg->ColorIdx < Ctx->ColorModeCount) {
                uint8_t Req[128];
                size_t ReqLen = asi_dcp_ib_set_mode_pack(
                    Ctx->RawTimingModes[Ctx->ActiveTimingIdx],
                    Ctx->RawColorModes[Cfg->ColorIdx],
                    Req);
                int rc = DispExtIbootCmd(Ctx, ASI_DCP_IB_OP_SET_MODE, Req, ReqLen, NULL, 0u, NULL, TRUE);
                if (rc != ASI_DCP_IBOOT_RUNTIME_OK) {
                    Ctx->Status.LastError = rc;
                    Status = STATUS_IO_DEVICE_ERROR;
                } else {
                    Ctx->ActiveColorIdx = Cfg->ColorIdx;
                }
            }
            if (NT_SUCCESS(Status)) {
                Status = DispExtSwapBuffer(Ctx, Ctx->FrontFb);
            }
        }
        break;
    }

    default:
        Status = STATUS_INVALID_DEVICE_REQUEST;
        break;
    }

    /* A failed END may already have latched the back buffer. Do not
     * overwrite either surface until the boot owner has it back. */
    if (IoControlCode == IOCTL_APPLE_DISPEXT_PRESENT_FRAME && Status == STATUS_IO_DEVICE_ERROR &&
        Ctx->BootHeld) {
        if (NT_SUCCESS(DispExtReturnBoot(Ctx)) && ++Ctx->Status.Generation == 0)
            Ctx->Status.Generation++;
    }
    KeReleaseMutex(&Ctx->Lock, FALSE);
    WdfRequestCompleteWithInformation(Request, Status, BytesReturned);
}

/* -------------------------------------------------------------------------
 * WDF Driver / Device Lifecycle
 * ------------------------------------------------------------------------- */

/* PnP hardware IDs are a bounded MULTI_SZ. Only the INF's two ACPI
 * bindings are accepted. Neither an absent window nor an unknown ID
 * authorizes the legacy fixed-address path. ROOT\AURA8181 is refused
 * outright: a root device has no resources and would map the T8142
 * addresses on whatever machine it is created (DX-08). The hardware ID
 * alone is not enough: a root devnode can carry ACPI\AURA8181 as its ID
 * (devcon/dispext_ctl install-root), so the device must also have been
 * enumerated by the ACPI driver (V-01). */
static NTSTATUS DispExtIdentifyBoard(WDFDEVICE Device, DISPEXT_BOARD *Board)
{
    WCHAR Ids[512];
    WCHAR Enumerator[16];
    ULONG Bytes, Pos = 0, Count;
    NTSTATUS Status;
    UNICODE_STRING Bus;
    DECLARE_CONST_UNICODE_STRING(Acpi, L"ACPI");
    DECLARE_CONST_UNICODE_STRING(Hdmi, L"ACPI\\AURA8182");
    DECLARE_CONST_UNICODE_STRING(Dp, L"ACPI\\AURA8181");
    DECLARE_CONST_UNICODE_STRING(Root, L"ROOT\\AURA8181");

    *Board = DISPEXT_BOARD_UNKNOWN;
    Status = WdfDeviceQueryProperty(Device, DevicePropertyEnumeratorName, sizeof(Enumerator),
                                    Enumerator, &Bytes);
    if (!NT_SUCCESS(Status) || Bytes < sizeof(WCHAR) || Bytes > sizeof(Enumerator) ||
        Bytes % sizeof(WCHAR) || Enumerator[Bytes / sizeof(WCHAR) - 1u] != L'\0')
        return STATUS_DEVICE_CONFIGURATION_ERROR;
    RtlInitUnicodeString(&Bus, Enumerator);
    if (!RtlEqualUnicodeString(&Bus, &Acpi, TRUE))
        return STATUS_DEVICE_CONFIGURATION_ERROR;
    Status = WdfDeviceQueryProperty(Device, DevicePropertyHardwareID, sizeof(Ids), Ids, &Bytes);
    if (!NT_SUCCESS(Status) || Bytes > sizeof(Ids) || Bytes % sizeof(WCHAR))
        return STATUS_DEVICE_CONFIGURATION_ERROR;
    Count = Bytes / sizeof(WCHAR);
    while (Pos < Count && Ids[Pos]) {
        UNICODE_STRING Id;
        DISPEXT_BOARD Found;
        ULONG Start = Pos;
        while (Pos < Count && Ids[Pos])
            Pos++;
        if (Pos == Count)
            return STATUS_DEVICE_CONFIGURATION_ERROR;
        RtlInitUnicodeString(&Id, &Ids[Start]);
        Pos++;
        if (RtlEqualUnicodeString(&Id, &Root, TRUE))
            return STATUS_DEVICE_CONFIGURATION_ERROR;
        if (RtlEqualUnicodeString(&Id, &Hdmi, TRUE))
            Found = DISPEXT_BOARD_J773G;
        else if (RtlEqualUnicodeString(&Id, &Dp, TRUE))
            Found = DISPEXT_BOARD_T8142;
        else
            continue;
        if (*Board != DISPEXT_BOARD_UNKNOWN && *Board != Found)
            return STATUS_DEVICE_CONFIGURATION_ERROR;
        *Board = Found;
    }
    if (Pos + 1u != Count || *Board == DISPEXT_BOARD_UNKNOWN)
        return STATUS_DEVICE_CONFIGURATION_ERROR;
    return STATUS_SUCCESS;
}

static NTSTATUS DispExtEvtDevicePrepareHardware(
    _In_ WDFDEVICE Device,
    _In_ WDFCMRESLIST ResourcesRaw,
    _In_ WDFCMRESLIST ResourcesTranslated)
{
    PDISPEXT_CONTEXT Ctx = DispExtGetContext(Device);
    HANDLE ThreadHandle = NULL;
    NTSTATUS Status;

    UNREFERENCED_PARAMETER(ResourcesRaw);

    if (Ctx->WorkerThread)
        return STATUS_DEVICE_BUSY;
    /* A context whose windows were unmapped is not restarted: a second WAKE + AFK start on
     * the endpoints this driver left running is exactly DX-01 (fail closed). */
    if (Ctx->Retired)
        return STATUS_DEVICE_CONFIGURATION_ERROR;
    Status = DispExtIdentifyBoard(Device, &Ctx->Board);
    if (!NT_SUCCESS(Status))
        return Status;

    /* ACPI\AURA8182 (Mu's J773g DCP SSDT) claims disp-3, which holds dcpext0's ASC; its _CRS
     * must also carry both DARTs and both PHY banks, or the device does not start. */
    {
        ULONG Count = WdfCmResourceListGetCount(ResourcesTranslated);
        ULONG Idx;
        uint32_t Seen = 0u;
        for (Idx = 0; Idx < Count; Idx++) {
            PCM_PARTIAL_RESOURCE_DESCRIPTOR D = WdfCmResourceListGetDescriptor(ResourcesTranslated, Idx);
            uint64_t Start;
            if (D == NULL || D->Type != CmResourceTypeMemory) {
                continue;
            }
            Start = (uint64_t)D->u.Memory.Start.QuadPart;
            if (Start == T8132_DISP3_PA && D->u.Memory.Length >= T8132_DISP3_SIZE) Seen |= 1u;
            if (Start == T8132_DART_DCPEXT0_PA && D->u.Memory.Length >= T8132_DART_DCPEXT0_SIZE) Seen |= 2u;
            if (Start == T8132_DART_DISPEXT0_PA && D->u.Memory.Length >= T8132_DART_DISPEXT0_SIZE) Seen |= 4u;
            if (Start == T8132_PHY_CORE_PA && D->u.Memory.Length >= T8132_PHY_CORE_SIZE) Seen |= 8u;
            if (Start == T8132_PHY_DPTX_PA && D->u.Memory.Length >= T8132_PHY_DPTX_SIZE) Seen |= 16u;
        }
        if ((Ctx->Board == DISPEXT_BOARD_J773G && Seen != 31u) ||
            (Ctx->Board == DISPEXT_BOARD_T8142 && Seen != 0u))
            return STATUS_DEVICE_CONFIGURATION_ERROR;
        Ctx->Status.Board = Ctx->Board;
    }

    if (Ctx->Board == DISPEXT_BOARD_J773G) {
        /* H1: the boot owner's descriptor, from ACPI only. Without a valid one the device
         * starts inert: no worker thread, no mapping, no MMIO; GET_STATUS says why. */
        DispExtAdoptPrepare(Device, Ctx);
        if (Ctx->Status.AdoptState != APPLE_DISPEXT_ADOPT_READY)
            return STATUS_SUCCESS;
    }

    InterlockedExchange(&Ctx->Stopping, 0);
    KeClearEvent(&Ctx->StopEvent);
    KeClearEvent(&Ctx->ReconnectEvent);

    WdfObjectReference(Device);
    Status = PsCreateSystemThread(
        &ThreadHandle,
        THREAD_ALL_ACCESS,
        NULL,
        NULL,
        NULL,
        DispExtWorkerThreadRoutine,
        Ctx);
    if (!NT_SUCCESS(Status)) {
        WdfObjectDereference(Device);
        return Status;
    }
    Ctx->WorkerThread = ThreadHandle;
    return STATUS_SUCCESS;
}

/* Upstream b8966964 plus the J773G PHY and HPD windows: drop the CPU views of the register
 * windows and of both DART L1 tables (RootVa). Lock held, worker joined, boot surface given
 * back. Deliberately NOT freed (DX-04): the framebuffers, the RTKit/AFK/OOL rings and the DART
 * page tables. The DCP keeps running after unload (no reset, no CPU_CONTROL write from
 * Windows) and may still scan out or write them; freeing them would hand live DMA targets to
 * the pool. The leak is per PnP stop of this context, which is Retired and not restarted. */
static VOID DispExtUnmapWindows(_Inout_ PDISPEXT_CONTEXT Ctx)
{
    if (Ctx->DcpDart.RootVa != NULL)
        MmUnmapIoSpace(Ctx->DcpDart.RootVa, NTASI_DART_PAGE_SIZE);
    RtlZeroMemory(&Ctx->DcpDart, sizeof(Ctx->DcpDart));
    if (Ctx->DispDart.RootVa != NULL)
        MmUnmapIoSpace(Ctx->DispDart.RootVa, NTASI_DART_PAGE_SIZE);
    RtlZeroMemory(&Ctx->DispDart, sizeof(Ctx->DispDart));
    if (Ctx->CoprocBase != NULL)
        MmUnmapIoSpace(Ctx->CoprocBase, Ctx->CoprocSize);
    if (Ctx->DcpDartBase != NULL)
        MmUnmapIoSpace(Ctx->DcpDartBase, Ctx->DcpDartSize);
    if (Ctx->DispDartBase != NULL)
        MmUnmapIoSpace(Ctx->DispDartBase, Ctx->DispDartSize);
    if (Ctx->PhyCore != NULL)
        MmUnmapIoSpace(Ctx->PhyCore, T8132_PHY_CORE_SIZE);
    if (Ctx->PhyDptx != NULL)
        MmUnmapIoSpace(Ctx->PhyDptx, T8132_PHY_DPTX_SIZE);
    if (Ctx->HpdReg != NULL)
        MmUnmapIoSpace(Ctx->HpdReg, sizeof(ULONG));
    Ctx->CoprocBase = Ctx->DcpDartBase = Ctx->DispDartBase = NULL;
    Ctx->CoprocSize = Ctx->DcpDartSize = Ctx->DispDartSize = 0;
    Ctx->PhyCore = Ctx->PhyDptx = NULL;
    Ctx->HpdReg = NULL;
    Ctx->Retired = TRUE;
}

static NTSTATUS DispExtEvtDeviceReleaseHardware(
    _In_ WDFDEVICE Device,
    _In_ WDFCMRESLIST ResourcesTranslated)
{
    PDISPEXT_CONTEXT Ctx = DispExtGetContext(Device);
    UNREFERENCED_PARAMETER(ResourcesTranslated);

    InterlockedExchange(&Ctx->Stopping, 1);
    KeSetEvent(&Ctx->StopEvent, IO_NO_INCREMENT, FALSE);
    if (Ctx->WorkerThread != NULL) {
        /* The worker does not wait for a monitor or a commit. Join before
         * releasing the device context or the borrowed boot interface. */
        LARGE_INTEGER Timeout;
        Timeout.QuadPart = -(30000LL * 10000LL);
        if (ZwWaitForSingleObject(Ctx->WorkerThread, FALSE, &Timeout) != STATUS_SUCCESS)
            return STATUS_IO_TIMEOUT; /* Pin context and prohibit restart under a live worker. */
        ZwClose(Ctx->WorkerThread);
        Ctx->WorkerThread = NULL;
        WdfObjectDereference(Device);
    }
    if (!DispExtLock(Ctx, 30000))
        return STATUS_IO_TIMEOUT;
    NTSTATUS Restore = DispExtReturnBoot(Ctx);
    DispExtAdoptRelease(Ctx);
    RtlZeroMemory(&Ctx->Handoff, sizeof(Ctx->Handoff));
    Ctx->Status.HandoffAvailable = 0;
    if (Ctx->Board == DISPEXT_BOARD_J773G && Ctx->Status.State == APPLE_DISPEXT_STATE_HPD_HIGH) {
        Ctx->Status.Hpd = 0;
        Ctx->Status.State = APPLE_DISPEXT_STATE_DPTX_READY;
    }
    DispExtUnmapWindows(Ctx);
    KeReleaseMutex(&Ctx->Lock, FALSE);
    return Restore;
}

static VOID DispExtFileCleanup(WDFFILEOBJECT File)
{
    PDISPEXT_CONTEXT Ctx = DispExtGetContext(WdfFileObjectGetDevice(File));
    InterlockedExchange(&DispExtGetFile(File)->Closing, 1);
    if (!DispExtLock(Ctx, 100))
        return; /* Worker observes Closing even if it raced the first commit. */
    if (Ctx->Owner == File)
        (VOID)DispExtReturnBoot(Ctx);
    KeReleaseMutex(&Ctx->Lock, FALSE);
}

static NTSTATUS DispExtEvtDeviceAdd(
    _In_ WDFDRIVER Driver,
    _Inout_ PWDFDEVICE_INIT DeviceInit)
{
    WDF_OBJECT_ATTRIBUTES Attr;
    WDF_PNPPOWER_EVENT_CALLBACKS PnpCallbacks;
    WDF_IO_QUEUE_CONFIG QueueConfig;
    WDF_FILEOBJECT_CONFIG FileConfig;
    WDFDEVICE Device;
    PDISPEXT_CONTEXT Ctx;
    DECLARE_CONST_UNICODE_STRING(NtName, APPLE_DISPEXT_NT_DEVICE_NAME);
    DECLARE_CONST_UNICODE_STRING(DosName, APPLE_DISPEXT_DOS_DEVICE_NAME);
    NTSTATUS Status;

    UNREFERENCED_PARAMETER(Driver);

    Status = WdfDeviceInitAssignName(DeviceInit, &NtName);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    WDF_PNPPOWER_EVENT_CALLBACKS_INIT(&PnpCallbacks);
    PnpCallbacks.EvtDevicePrepareHardware = DispExtEvtDevicePrepareHardware;
    PnpCallbacks.EvtDeviceReleaseHardware = DispExtEvtDeviceReleaseHardware;
    WdfDeviceInitSetPnpPowerEventCallbacks(DeviceInit, &PnpCallbacks);

    WDF_FILEOBJECT_CONFIG_INIT(&FileConfig, WDF_NO_EVENT_CALLBACK, WDF_NO_EVENT_CALLBACK,
                               DispExtFileCleanup);
    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&Attr, DISPEXT_FILE);
    WdfDeviceInitSetFileObjectConfig(DeviceInit, &FileConfig, &Attr);
    WDF_OBJECT_ATTRIBUTES_INIT_CONTEXT_TYPE(&Attr, DISPEXT_CONTEXT);
    Attr.ExecutionLevel = WdfExecutionLevelPassive;
    Status = WdfDeviceCreate(&DeviceInit, &Attr, &Device);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    Status = WdfDeviceCreateSymbolicLink(Device, &DosName);
    if (!NT_SUCCESS(Status)) {
        return Status;
    }

    Ctx = DispExtGetContext(Device);
    RtlZeroMemory(Ctx, sizeof(*Ctx));
    Ctx->Device = Device;
    KeInitializeMutex(&Ctx->Lock, 0u);
    KeInitializeEvent(&Ctx->StopEvent, NotificationEvent, FALSE);
    KeInitializeEvent(&Ctx->ReconnectEvent, NotificationEvent, FALSE);

    Ctx->PortIndex = 0u;
    Ctx->Board = DISPEXT_BOARD_UNKNOWN;
    Ctx->MboxOff = T8142_DCPEXT0_MBOX_OFF;
    Ctx->LinkRateEnum = ASI_DCPDPTX_LINK_RATE_HBR2;
    Ctx->LinkRateMbps = 5400u;
    Ctx->MaxLanes = 2u;
    Ctx->ActiveLanes = 2u;
    Ctx->Status.Version = APPLE_DISPEXT_STATUS_VERSION;
    Ctx->Status.PortIndex = 0u;
    Ctx->Status.LinkRateMbps = 5400u;
    Ctx->Status.ActiveLanes = 2u;

    WDF_IO_QUEUE_CONFIG_INIT_DEFAULT_QUEUE(&QueueConfig, WdfIoQueueDispatchSequential);
    QueueConfig.EvtIoDeviceControl = DispExtEvtIoDeviceControl;
    Status = WdfIoQueueCreate(Device, &QueueConfig, WDF_NO_OBJECT_ATTRIBUTES, NULL);
    return Status;
}

NTSTATUS DriverEntry(
    _In_ PDRIVER_OBJECT DriverObject,
    _In_ PUNICODE_STRING RegistryPath)
{
    WDF_DRIVER_CONFIG Config;
    WDF_DRIVER_CONFIG_INIT(&Config, DispExtEvtDeviceAdd);
    return WdfDriverCreate(DriverObject, RegistryPath, WDF_NO_OBJECT_ATTRIBUTES, &Config, WDF_NO_HANDLE);
}
