/* SPDX-License-Identifier: MIT */
#pragma once

#include <stdint.h>

#ifndef CTL_CODE
#define FILE_DEVICE_UNKNOWN 0x00000022
#define METHOD_BUFFERED     0
#define METHOD_IN_DIRECT    1
#define FILE_ANY_ACCESS     0
#define CTL_CODE(DeviceType, Function, Method, Access) \
    (((DeviceType) << 16) | ((Access) << 14) | ((Function) << 2) | (Method))
#endif

#define APPLE_DISPEXT_NT_DEVICE_NAME      L"\\Device\\AppleDisplayExt"
#define APPLE_DISPEXT_DOS_DEVICE_NAME     L"\\DosDevices\\AppleDisplayExt"
#define APPLE_DISPEXT_WIN32_DEVICE_NAME   "\\\\.\\AppleDisplayExt"
#define APPLE_DISPEXT_WIN32_DEVICE_NAME_W L"\\\\.\\AppleDisplayExt"

/*
 * Contract between AppleDisplayExt.sys, AppleDisplayExtIdd.dll and dispext_ctl.exe. The three
 * are built from this header and ship in one package: APPLE_DISPEXT_PACKAGE_VERSION equals
 * DriverVer in both INX files (DX-14; checked by tests/run-host.py), and every client refuses a
 * status whose Version is not APPLE_DISPEXT_CONTRACT_VERSION instead of guessing a layout.
 *   contract 3: STATUS v3 (Generation, ActiveFpsFrac, RecoveryError, HandoffAvailable in the v2
 *               reserved words), SET_MODE moves to 0x808 with a 16.16 rate, the generation and
 *               the firmware timing index; RELEASE_MODE 0x809; 0x802 is retired (an old
 *               integer-Hz client gets STATUS_INVALID_DEVICE_REQUEST); COLOR_INFO carries 64
 *               colour modes. MAX_MODES stays 64 and the access bits stay FILE_ANY_ACCESS.
 *   contract 4: STATUS v4 appends the live-session adoption state after Modes (H1: AdoptState,
 *               AdoptReason, AdoptDetail, AdoptLiveEndpoints, AdoptNonce, the boot surface).
 *               In the INERT and FAILED states every IOCTL but GET_STATUS returns
 *               STATUS_DEVICE_NOT_READY. Nothing else moves.
 */
#define APPLE_DISPEXT_CONTRACT_VERSION    4u
#define APPLE_DISPEXT_PACKAGE_VERSION     "0.1.26.0"
#define APPLE_DISPEXT_PACKAGE_DATE        "12/18/2026"

/* 64 since status version 2 (J773g's DCP catalog has more than 32 timings) */
#define APPLE_DISPEXT_MAX_MODES           64u
#define APPLE_DISPEXT_MAX_COLORS          64u
#define APPLE_DISPEXT_STATUS_VERSION      APPLE_DISPEXT_CONTRACT_VERSION

/* J773G live-session adoption (H1; AppleDisplayExtAdoptCore.h, CONTRATO-ADOPCION.md) */
#define APPLE_DISPEXT_ADOPT_NONE          0u  /* T8142: not applicable */
#define APPLE_DISPEXT_ADOPT_INERT         1u  /* no valid descriptor: the DCP is not touched */
#define APPLE_DISPEXT_ADOPT_READY         2u  /* descriptor valid, the worker adopts next */
#define APPLE_DISPEXT_ADOPT_ADOPTED       3u  /* the session is this driver's; boot surface known */
#define APPLE_DISPEXT_ADOPT_FAILED        4u  /* refused while adopting; sticky, nothing was sent */
#define APPLE_DISPEXT_ADOPT_RETURNED      5u  /* disabled: boot surface given back, views unmapped */

#define APPLE_DISPEXT_ADOPT_R_OK          0u
#define APPLE_DISPEXT_ADOPT_R_ABSENT      1u  /* _DSD or its aura,dcp-adopt-v1 property missing */
#define APPLE_DISPEXT_ADOPT_R_FORMAT      2u  /* not a well-formed _DSD / hex string */
#define APPLE_DISPEXT_ADOPT_R_MAGIC       3u
#define APPLE_DISPEXT_ADOPT_R_VERSION     4u
#define APPLE_DISPEXT_ADOPT_R_SIZE        5u
#define APPLE_DISPEXT_ADOPT_R_CRC         6u
#define APPLE_DISPEXT_ADOPT_R_OWNER       7u  /* owner, LIVE state or boot nonce */
#define APPLE_DISPEXT_ADOPT_R_IDENTITY    8u  /* alias, ASC address or DART SIDs not dcpext0's */
#define APPLE_DISPEXT_ADOPT_R_RTKIT       9u  /* RTKit version, endpoint map or system buffers */
#define APPLE_DISPEXT_ADOPT_R_AFK         10u /* live mask, unknown live endpoint, buffer bounds */
#define APPLE_DISPEXT_ADOPT_R_SERVICE     11u /* iBoot / dptx-port services not exactly one each */
#define APPLE_DISPEXT_ADOPT_R_SURFACE     12u /* boot surface not restorable */
#define APPLE_DISPEXT_ADOPT_R_LINK        13u /* link not one the PHY can have / not the trained one */
#define APPLE_DISPEXT_ADOPT_R_CONSUMED    14u /* this boot's descriptor was adopted already */
#define APPLE_DISPEXT_ADOPT_R_CPU         15u /* CPU_CONTROL.START clear: dcpext0 is not running */
#define APPLE_DISPEXT_ADOPT_R_RING        16u /* a live ring header does not match the record */
#define APPLE_DISPEXT_ADOPT_R_MAP         17u /* no CPU view of a live buffer / no OOL buffer */
#define APPLE_DISPEXT_ADOPT_R_ACPI        18u /* _DSD could not be evaluated */

/* Driver state machine values */
#define APPLE_DISPEXT_STATE_INIT          0u
#define APPLE_DISPEXT_STATE_RTKIT_UP      1u
#define APPLE_DISPEXT_STATE_DPTX_READY    2u
#define APPLE_DISPEXT_STATE_HPD_HIGH      3u
#define APPLE_DISPEXT_STATE_STREAMING     4u
#define APPLE_DISPEXT_STATE_ERROR         5u

typedef struct _APPLE_DISPEXT_TIMING_MODE {
    uint32_t Valid;
    uint32_t Width;
    uint32_t Height;
    uint16_t FpsFrac;
    uint16_t FpsInt;
    uint32_t Reserved[2];
} APPLE_DISPEXT_TIMING_MODE;

typedef struct _APPLE_DISPEXT_STATUS {
    uint32_t Version;
    uint32_t State;
    uint32_t PortIndex;
    uint32_t DpConnected;
    uint32_t Hpd;
    uint32_t PowerOn;
    uint32_t LinkRateMbps;
    uint32_t ActiveLanes;
    uint32_t TimingModeCount;
    uint32_t ColorModeCount;
    uint32_t ActiveWidth;
    uint32_t ActiveHeight;
    uint32_t ActiveFps;
    uint32_t ActiveStride;
    uint32_t SwapCount;
    uint32_t DptxApCallCount;
    int32_t  LastError;
    uint32_t LastStep;
    uint64_t RtkitEndpointsMask;
    uint64_t FbIova[2];
    /* version 2 */
    uint32_t Board;              /* 0 T8142 (Type-C), 1 J773G (HDMI, LPDPTX inherit) */
    uint32_t DptxEndpoint;       /* 0x2a or 0x2c */
    uint32_t InheritedRateMbps;  /* J773G: the link iBoot trained */
    uint32_t InheritedLanes;
    uint32_t LinkRefusals;       /* J773G: firmware requests for another rate/lane count */
    uint32_t HpdPinRaw;          /* J773G: AOP GPIO 41 pin register as last read */
    uint32_t CatalogTimingCount; /* firmware timings before the E1 filter */
    uint32_t E1TimingCount;      /* timings left valid (no DSC, no FRL) */
    /* version 3, in the v2 reserved space */
    uint32_t Generation;
    uint32_t ActiveFpsFrac;
    int32_t  RecoveryError;
    uint32_t HandoffAvailable;
    APPLE_DISPEXT_TIMING_MODE Modes[APPLE_DISPEXT_MAX_MODES];
    /* version 4 (H1) */
    uint32_t AdoptState;         /* APPLE_DISPEXT_ADOPT_* */
    uint32_t AdoptReason;        /* APPLE_DISPEXT_ADOPT_R_* of the last refusal */
    uint32_t AdoptDetail;        /* the field, endpoint or index refused */
    uint32_t AdoptLiveEndpoints; /* bit n = AFK endpoint 0x20 + n the boot owner left started */
    uint64_t AdoptNonce;         /* the boot nonce of the descriptor read */
    uint64_t BootSurfaceIova;    /* the surface given back on disable (dispext0 DART) */
    uint32_t BootSurfaceWidth;
    uint32_t BootSurfaceHeight;
} APPLE_DISPEXT_STATUS;

typedef struct _APPLE_DISPEXT_SET_MODE_REQ {
    uint32_t Width;
    uint32_t Height;
    uint32_t RefreshQ16;
    uint32_t Generation;
    uint32_t TimingIndex;
} APPLE_DISPEXT_SET_MODE_REQ;

#define APPLE_DISPEXT_PRESENT_FLAG_BLANK  1u

typedef struct _APPLE_DISPEXT_PRESENT_REQ {
    uint32_t Width;
    uint32_t Height;
    uint32_t Pitch;
    uint32_t Flags;
} APPLE_DISPEXT_PRESENT_REQ;

#define IOCTL_APPLE_DISPEXT_GET_STATUS \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x801, METHOD_BUFFERED, FILE_ANY_ACCESS)
/* Retire 0x802: an integer-Hz client cannot select a v3 timing. */
#define IOCTL_APPLE_DISPEXT_RELEASE_MODE \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x809, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_APPLE_DISPEXT_SET_MODE \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x808, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_APPLE_DISPEXT_PRESENT_FRAME \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x803, METHOD_IN_DIRECT, FILE_ANY_ACCESS)
#define IOCTL_APPLE_DISPEXT_TEST_PATTERN \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x804, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_APPLE_DISPEXT_RECONNECT \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x805, METHOD_BUFFERED, FILE_ANY_ACCESS)

typedef struct _APPLE_DISPEXT_COLOR_MODE {
    uint32_t Valid;
    uint32_t Colorimetry;
    uint32_t Eotf;
    uint32_t Encoding;
    uint32_t Bpp;
    uint32_t Pad;
} APPLE_DISPEXT_COLOR_MODE;

typedef struct _APPLE_DISPEXT_COLOR_INFO {
    uint32_t ActiveColorIdx;
    uint32_t ColorModeCount;
    uint32_t LayerFmt;
    uint32_t LayerColorspace;
    uint32_t LayerEotf;
    uint32_t UseSetSurface;
    APPLE_DISPEXT_COLOR_MODE Modes[APPLE_DISPEXT_MAX_COLORS];
} APPLE_DISPEXT_COLOR_INFO;

typedef struct _APPLE_DISPEXT_COLOR_CFG {
    uint32_t ColorIdx;       /* 0xFFFFFFFF = keep current */
    uint32_t LayerFmt;       /* 0 = keep current */
    uint32_t LayerColorspace;/* 0xFFFFFFFF = keep current */
    uint32_t LayerEotf;      /* 0 = keep current */
    uint32_t UseSetSurface;  /* 0 = SWAP_SET_LAYER, 1 = SET_SURFACE */
} APPLE_DISPEXT_COLOR_CFG;

#define IOCTL_APPLE_DISPEXT_GET_COLOR_INFO \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x806, METHOD_BUFFERED, FILE_ANY_ACCESS)
#define IOCTL_APPLE_DISPEXT_SET_COLOR_CFG \
    CTL_CODE(FILE_DEVICE_UNKNOWN, 0x807, METHOD_BUFFERED, FILE_ANY_ACCESS)
