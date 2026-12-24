@echo off
rem SPDX-License-Identifier: MIT
rem J773g unattended Windows installation from WinPE (design: INSTALL.md).
rem
rem   j773g-install.cmd CONFIG TAGGED_ESP_VOLUME OUTDIR
rem
rem Windows owns the WHOLE external disk and carries its own loader there: that
rem disk must hold exactly an ESP (FAT32), a Microsoft reserved partition and
rem the Windows partition, in that order (aura tools/j773g/j773g_disk.py
rem corsair-whole). The project ESP (J773GESP, on the internal SSD on the Mac,
rem a disk image under host QEMU) only supplies this WinPE, its configuration
rem and the evidence; the installer never writes its BCD or its boot files.
rem
rem CONFIG (KEY=VALUE, '#' comments; install.cfg.example has every key):
rem   J773G_INSTALL=1                       arming switch
rem   TARGET_PARTITION_GUID=<GPT unique GUID of the Windows partition>
rem   BOOT_ESP_PARTITION_GUID=<GPT unique GUID of the ESP on the target's disk>
rem   ESP_PARTITION_GUID=<GPT unique GUID of the project ESP>
rem   CONFIRM=INSTALL-<TARGET_PARTITION_GUID>   the same GUID typed twice
rem   TARGET_BUS=usb                         the only bus Windows may go to
rem   WIM_INDEX=3                            install.wim index (3 = Windows 11 Pro)
rem   WIM_EDITION=Professional               optional: that index must be this edition
rem   FORMAT_TARGET=YES|NO                   YES: NTFS quick format of the target
rem   TARGET_LABEL=<label>                   required to format a labelled FAT/exFAT target
rem   MIN_TARGET_GB=64
rem   OOBE=unattended|manual
rem   OOBE_USER=<name>                       unattended: local administrator, empty password
rem   TIME_ZONE=<Windows time zone id>       unattended: e.g. Montevideo Standard Time
rem   COMPUTER_NAME=<name>                   optional, default J773G-WIN
rem   AICHAL=auto|force|skip                 AIC3 HAL extension in the installed image
rem                                          (auto: only if this WinPE boot loaded it)
rem   FIRSTLOGON_END=none|shutdown           shutdown: j773g-firstlogon.cmd and, on the
rem                                          next boot, j773g-boot-evidence.cmd power off
rem                                          after their evidence, under host QEMU only
rem   OPTIONAL_DRIVERS=auto|all|none|<list>  optional packages for the installed image,
rem                                          a comma list of nic gpu audio wifi display;
rem                                          auto (default) = nic,gpu,wifi,display: each
rem                                          binds only an ID Mu publishes on purpose
rem                                          (AURA8132, AURA8182, the PCIe functions) and
rem                                          stays inert until then; audio only when
rem                                          named (profile.json keeps AppleAopAudio out
rem                                          of the default staging). The G16B probe goes
rem                                          in unarmed, AppleAopAudio with policy 3.
rem   MEDIA_PARTITION_GUID=<GUID>            only if the install image is not on
rem                                          the project ESP: a FAT32/exFAT data partition
rem
rem The only partitions it may write are TARGET_PARTITION_GUID (formatted, the
rem image applied) and BOOT_ESP_PARTITION_GUID (bcdboot, the evidence copy), both
rem on the one disk the layout check accepted, plus the renamed config on the
rem project ESP. Every partition is resolved from the drive layouts of every disk
rem by aurora-j773g-disks.exe, never from a disk or volume number. It never
rem cleans, creates, deletes or resizes a partition and never touches a GPT.
rem WinPE keeps every disk offline (SAN policy OfflineAll): the target's disk is
rem brought online, in memory only, after every check that needs no volume has
rem passed.
rem
rem Optional drivers (OPTIONAL_DRIVERS): a package missing from this WinPE, or
rem one Dism refuses, is a warning in result.txt, never a failed install; with
rem the wireless firmware bundle in the image (\NTASI\j773g\wireless) and wifi
rem chosen, the bundle's offline mode stages this Mac's blobs on the target.
rem
rem The installed image: the USB storage stack as boot drivers (USBXHCI,
rem UCX01000, USBHUB3, USBSTOR, UASPStor, usbccgp boot-start and the USB/USB3
rem bits of Control\BootDriverFlags); NO AppleNvme (the internal SSD gets no
rem driver at all) and SAN policy OfflineInternal (4), so the installed Windows
rem never writes the internal SSD; RealTimeIsUniversal=1 (Mu and macOS keep the
rem RTC in UTC); no automatic device encryption and no fast startup (the disk
rem moves between host QEMU and the Mac); testsigning in its own BCD.
rem
rem Ways this could fail, written before the script, and the answer:
rem   - wrong or mistyped GUID, a GUID on two partitions or two disks, a GUID of
rem     an ESP, an APFS container or a Microsoft reserved partition as target:
rem     preflight refusal (NOT_FOUND / AMBIGUOUS / WRONG_TYPE), nothing written;
rem   - CONFIRM does not repeat the target GUID: refusal;
rem   - the project ESP GUID is not the volume that carries the J773g tag:
rem     refusal;
rem   - the target's disk is not on USB (the internal SSD): refusal; TARGET_BUS
rem     other than usb: refusal;
rem   - the boot ESP is missing from the config, is the project ESP, is the
rem     target, is on another disk, or the target's disk is not exactly
rem     ESP + MSR + target (a disk that still holds macOS or data): refusal from
rem     the partition tables, before that disk is brought online;
rem   - the boot ESP is not FAT32, is labelled J773GESP, or holds anything but
rem     file-system metadata (another loader, user files): refusal;
rem   - the target already holds Windows or any user file, or is FAT/exFAT with
rem     another label: refusal (FORMAT_TARGET never overrides this);
rem   - a label carries cmd metacharacters (A&B ran B when it was echoed):
rem     aurora-j773g-disks prints every label with them replaced and says so
rem     (*_LABEL_SAFE=0); a target with such a label is refused (TARGET_LABEL_UNSAFE);
rem   - install media missing, image index absent, not ARM64 or not the edition
rem     asked for, packages missing: refusal;
rem   - an unattend value that would break the answer file or names a reserved
rem     account: refusal (aurora-j773g-disks template), before any write;
rem   - a failure after writing started (format, apply, drivers, registry, BCD):
rem     stop, keep the logs (also on the boot ESP once bcdboot ran) and report a
rem     PARTIAL result; the project ESP's BCD was never touched, so WinPE still
rem     boots from it;
rem   - an armed config re-runs on every boot: it is renamed on its first run,
rem     whatever the outcome (install.cfg.refused-NN, .running, .done, .failed-NN);
rem   - a step hangs: every external step has a deadline.
rem Exit: 0 installed; 10..49 refused before any write; 50..79 failed after.
setlocal EnableExtensions EnableDelayedExpansion

set "CFG=%~1"
set "TAG_VOL=%~2"
set "OUT=%~3"
set "J7=%~dp0"
set "TOOL=%J7%aurora-j773g-disks.exe"
set "PKG=%J7%drivers"
if "%OUT%"=="" set "OUT=X:\NTASI\evidence\install"
if not exist "%OUT%" mkdir "%OUT%"
set "LOG=%OUT%\install.log"
set "RESULT_FILE=%OUT%\result.txt"
type nul >"%RESULT_FILE%"
set "ESP="
set "BESP="
set "TGT="
set "MEDIA="
set "BCDBOOT_RAN=0"
set "WRITES_STARTED=0"
set "CFG_STATE=untouched"
call :emit "AURORA_J773G_INSTALL_BEGIN cfg=%CFG% tagged_esp=%TAG_VOL%"

rem ------------------------------------------------------------- config
if not exist "%CFG%" call :refuse 10 CONFIG_MISSING & goto end
set "KEYS=J773G_INSTALL TARGET_PARTITION_GUID BOOT_ESP_PARTITION_GUID ESP_PARTITION_GUID MEDIA_PARTITION_GUID CONFIRM TARGET_BUS WIM_INDEX WIM_EDITION FORMAT_TARGET TARGET_LABEL MIN_TARGET_GB OOBE OOBE_USER TIME_ZONE COMPUTER_NAME AICHAL FIRSTLOGON_END OPTIONAL_DRIVERS"
for %%K in (%KEYS%) do set "C_%%K="
for /f "usebackq eol=# tokens=1,* delims==" %%A in ("%CFG%") do (
    for %%K in (%KEYS%) do (
        if /i "%%A"=="%%K" set "C_%%K=%%B"
    )
)
copy /y "%CFG%" "%OUT%\install.cfg.seen" >nul 2>&1
if not defined C_MIN_TARGET_GB set "C_MIN_TARGET_GB=64"
if not defined C_OOBE set "C_OOBE=unattended"
if not defined C_AICHAL set "C_AICHAL=auto"
if not defined C_FORMAT_TARGET set "C_FORMAT_TARGET=NO"
if not defined C_TARGET_BUS set "C_TARGET_BUS=usb"
if not defined C_COMPUTER_NAME set "C_COMPUTER_NAME=J773G-WIN"
if not defined C_FIRSTLOGON_END set "C_FIRSTLOGON_END=none"
if not defined C_OPTIONAL_DRIVERS set "C_OPTIONAL_DRIVERS=auto"
if not "!C_J773G_INSTALL!"=="1" call :refuse 11 NOT_ARMED & goto end
if not defined C_TARGET_PARTITION_GUID call :refuse 12 TARGET_GUID_MISSING & goto end
if not defined C_ESP_PARTITION_GUID call :refuse 13 ESP_GUID_MISSING & goto end
if /i not "!C_CONFIRM!"=="INSTALL-!C_TARGET_PARTITION_GUID!" call :refuse 14 CONFIRM_MISMATCH & goto end
if /i "!C_TARGET_PARTITION_GUID!"=="!C_ESP_PARTITION_GUID!" call :refuse 15 TARGET_IS_ESP & goto end
rem The loader goes to the ESP of the target's own disk, never to the project ESP.
if not defined C_BOOT_ESP_PARTITION_GUID call :refuse 25 BOOT_ESP_GUID_MISSING & goto end
if /i "!C_BOOT_ESP_PARTITION_GUID!"=="!C_ESP_PARTITION_GUID!" call :refuse 25 BOOT_ESP_IS_PROJECT_ESP & goto end
if /i "!C_BOOT_ESP_PARTITION_GUID!"=="!C_TARGET_PARTITION_GUID!" call :refuse 25 BOOT_ESP_IS_TARGET & goto end
rem Numbers: set /a reads a non-numeric value as 0, so a round trip that does
rem not give back the same text (3a, 03, " 3", empty) is refused.
set "IDX=0"
set /a "IDX=C_WIM_INDEX" >nul 2>&1
if not "!IDX!"=="!C_WIM_INDEX!" call :refuse 16 BAD_WIM_INDEX & goto end
if !IDX! LSS 1 call :refuse 16 BAD_WIM_INDEX & goto end
set "MINGB=0"
set /a "MINGB=C_MIN_TARGET_GB" >nul 2>&1
if not "!MINGB!"=="!C_MIN_TARGET_GB!" call :refuse 17 BAD_MIN_TARGET_GB & goto end
if !MINGB! LSS 1 call :refuse 17 BAD_MIN_TARGET_GB & goto end
if /i not "!C_FORMAT_TARGET!"=="YES" if /i not "!C_FORMAT_TARGET!"=="NO" call :refuse 18 BAD_FORMAT_TARGET & goto end
if /i not "!C_OOBE!"=="unattended" if /i not "!C_OOBE!"=="manual" call :refuse 19 BAD_OOBE & goto end
if /i not "!C_AICHAL!"=="auto" if /i not "!C_AICHAL!"=="force" if /i not "!C_AICHAL!"=="skip" call :refuse 19 BAD_AICHAL & goto end
if /i not "!C_TARGET_BUS!"=="usb" call :refuse 19 BAD_TARGET_BUS & goto end
if /i not "!C_FIRSTLOGON_END!"=="none" if /i not "!C_FIRSTLOGON_END!"=="shutdown" call :refuse 19 BAD_FIRSTLOGON_END & goto end
rem OPTIONAL_DRIVERS: a closed list, checked as text before it is split.
set "OPT_NAMES=nic gpu audio wifi display"
for %%N in (%OPT_NAMES%) do set "OD_WANT_%%N=0"
>"%OUT%\optional-drivers.txt" echo(!C_OPTIONAL_DRIVERS!
rem Both cases in the class (no /i), as j773g-winpe.cmd's checks. findstr.exe comes from install.wim
rem (build-winpe.sh): the WinPE has none, and without it this check refused every value (rc 19).
findstr.exe /r /x /c:"[ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz,]*" "%OUT%\optional-drivers.txt" >nul 2>&1 || (call :refuse 19 BAD_OPTIONAL_DRIVERS & goto end)
set "OD_BAD="
if /i "!C_OPTIONAL_DRIVERS!"=="none" (
    set "OD_NONE=1"
) else if /i "!C_OPTIONAL_DRIVERS!"=="auto" (
    for %%N in (nic gpu wifi display) do set "OD_WANT_%%N=1"
) else if /i "!C_OPTIONAL_DRIVERS!"=="all" (
    for %%N in (%OPT_NAMES%) do set "OD_WANT_%%N=1"
) else (
    for %%W in (!C_OPTIONAL_DRIVERS!) do (
        set "OD_HIT="
        for %%N in (%OPT_NAMES%) do if /i "%%W"=="%%N" (
            set "OD_WANT_%%N=1"
            set "OD_HIT=1"
        )
        if not defined OD_HIT set "OD_BAD=1"
    )
)
if defined OD_BAD call :refuse 19 BAD_OPTIONAL_DRIVERS & goto end
set "OD_LIST="
for %%N in (%OPT_NAMES%) do if "!OD_WANT_%%N!"=="1" set "OD_LIST=!OD_LIST!,%%N"
if defined OD_LIST (set "OD_LIST=!OD_LIST:~1!") else (set "OD_LIST=none")

rem ------------------------------------------------------------- packages
rem AppleNvme is deliberately absent: the installed Windows gets no driver for
rem the internal SSD.
for %%F in (aic-hal\HalExtAppleInterruptController.inf aic-hal\HalExtAppleInterruptController.dll aic-hal\HalExtAppleInterruptController.cat) do (
    if not exist "%PKG%\%%F" call :refuse 20 PACKAGE_MISSING_%%~nxF & goto end
)
for %%F in (OEM_Root_CA_2017.cer OEM_Intermediate_Cert_2017.cer OEM_HAL_Extension_Test_Cert_2017.cer THUMBPRINTS.txt) do (
    if not exist "%J7%certs\%%F" call :refuse 20 CERT_MISSING_%%F & goto end
)
if not exist "%J7%j773g-firstlogon.cmd" call :refuse 20 FIRSTLOGON_SCRIPT_MISSING & goto end
if not exist "%J7%j773g-boot-evidence.cmd" call :refuse 20 BOOT_EVIDENCE_SCRIPT_MISSING & goto end
if not exist "%J7%unattend\unattend-oobe.xml" call :refuse 20 UNATTEND_TEMPLATE_MISSING & goto end

rem ------------------------------------------------------------- unattend
rem The answer file is generated now, into the evidence directory, so a value
rem that would break it refuses before anything is written.
set "UNATTEND=%OUT%\unattend.xml"
if /i "!C_OOBE!"=="unattended" (
    if not defined C_OOBE_USER call :refuse 19 OOBE_USER_MISSING & goto end
    if not defined C_TIME_ZONE call :refuse 19 TIME_ZONE_MISSING & goto end
    if exist "!UNATTEND!" del /f /q "!UNATTEND!" >nul 2>&1
    "%TOOL%" template "%J7%unattend\unattend-oobe.xml" "!UNATTEND!" "OOBE_USER=!C_OOBE_USER!" "TIME_ZONE=!C_TIME_ZONE!" "COMPUTER_NAME=!C_COMPUTER_NAME!" >"%OUT%\unattend-template.txt" 2>&1
    if errorlevel 1 call :refuse 19 BAD_UNATTEND_VALUE & goto end
    if not exist "!UNATTEND!" call :refuse 19 BAD_UNATTEND_VALUE & goto end
)

rem ------------------------------------------------------------- project ESP
rem The project ESP must be the volume WinPE found the tag on, and Windows names
rem a GPT volume after its partition's unique GUID: compared before resolve,
rem whose file-system probe would mount any other partition named here.
rem (percent expansion: both sides of a pipe run in a child cmd without delayed expansion)
echo %TAG_VOL%| find.exe /i "{%C_ESP_PARTITION_GUID%}" >nul 2>&1 || (call :refuse 21 ESP_NOT_TAGGED_VOLUME & goto end)
"%TOOL%" resolve !C_ESP_PARTITION_GUID! esp >"%OUT%\resolve-esp.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\resolve-esp.txt" ESP_
if not "!RC!"=="0" call :refuse 24 ESP_!ESP_RESOLVE_RESULT! & goto end
if not "!ESP_RESOLVE_VOLUME!"=="!TAG_VOL!" call :refuse 21 ESP_NOT_TAGGED_VOLUME & goto end
if /i not "!ESP_RESOLVE_FS:~0,3!"=="FAT" call :refuse 21 ESP_NOT_FAT & goto end
if /i not "!ESP_RESOLVE_LETTER!"=="NONE" set "ESP=!ESP_RESOLVE_LETTER!"
if not defined ESP call :mount_volume "!ESP_RESOLVE_VOLUME!" ESP "S T U V R Q P O N"
if not defined ESP call :refuse 22 ESP_NO_LETTER & goto end
if not exist "!ESP!\NTASI\J773G-ESP.TAG" call :refuse 21 ESP_TAG_MISSING & goto end
if not exist "!ESP!\EFI\Microsoft\Boot\BCD" call :refuse 23 ESP_HAS_NO_BCD & goto end
call :emit "AURORA_J773G_INSTALL_ESP volume=!ESP_RESOLVE_VOLUME! disk=!ESP_RESOLVE_DISK! bus=!ESP_RESOLVE_BUS_NAME! letter=!ESP!"

rem ------------------------------------------------------------- target
rem Identity first, from the partition tables alone: the target's disk is
rem still offline (SAN policy), so it has no volume yet and nothing on it has
rem been mounted.
"%TOOL%" resolve !C_TARGET_PARTITION_GUID! basic !MINGB!G >"%OUT%\resolve-target.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\resolve-target.txt" TGT_
if "!RC!"=="10" call :refuse 30 TARGET_NOT_FOUND & goto end
if "!RC!"=="11" call :refuse 31 TARGET_AMBIGUOUS & goto end
if "!RC!"=="12" call :refuse 32 TARGET_WRONG_TYPE & goto end
if "!RC!"=="13" call :refuse 33 TARGET_TOO_SMALL & goto end
if not "!RC!"=="0" if not "!RC!"=="14" call :refuse 34 TARGET_!TGT_RESOLVE_RESULT! & goto end
if not defined TGT_RESOLVE_BUS_NAME call :refuse 34 TARGET_BUS_UNKNOWN & goto end
if /i not "!TGT_RESOLVE_BUS_NAME!"=="!C_TARGET_BUS!" call :refuse 35 TARGET_WRONG_BUS & goto end
set "USB_BOOT=1"
call :emit "AURORA_J773G_INSTALL_TARGET_ID disk=!TGT_RESOLVE_DISK! partition=!TGT_RESOLVE_PARTITION! bus=!TGT_RESOLVE_BUS_NAME! offline=!TGT_RESOLVE_DISK_OFFLINE! length=!TGT_RESOLVE_LENGTH!"

rem ------------------------------------------------------------- whole-disk layout
rem The target's disk must be exactly [boot ESP][MSR][target], the boot ESP
rem FAT32 by its raw boot sector and not labelled J773GESP, the project ESP on
rem another disk. Partition tables and one boot sector: still nothing mounted.
"%TOOL%" layout !C_TARGET_PARTITION_GUID! !C_BOOT_ESP_PARTITION_GUID! !C_ESP_PARTITION_GUID! >"%OUT%\layout.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\layout.txt" LAY_
if not defined LAY_LAYOUT_RESULT set "LAY_LAYOUT_RESULT=UNKNOWN"
if not "!RC!"=="0" call :refuse 26 LAYOUT_!LAY_LAYOUT_RESULT! & goto end
if not "!LAY_LAYOUT_DISK!"=="!TGT_RESOLVE_DISK!" call :refuse 26 LAYOUT_DISK_CHANGED & goto end
call :emit "AURORA_J773G_INSTALL_LAYOUT disk=!LAY_LAYOUT_DISK! disk_id=!LAY_LAYOUT_DISK_ID! boot_esp_length=!LAY_LAYOUT_BOOT_ESP_LENGTH! boot_esp_label=!LAY_LAYOUT_BOOT_ESP_LABEL! msr_length=!LAY_LAYOUT_MSR_LENGTH! target_length=!LAY_LAYOUT_TARGET_LENGTH!"

rem ------------------------------------------------------------- media
rem The image is read from the project ESP (\NTASI\media) or from the
rem partition named by MEDIA_PARTITION_GUID; no other volume is opened to look
rem for it.
if exist "!ESP!\NTASI\J773G-MEDIA.TAG" (
    set "MEDIA=!ESP!"
    set "MEDIA_VOL=!ESP_RESOLVE_VOLUME!"
) else (
    if not defined C_MEDIA_PARTITION_GUID call :refuse 43 MEDIA_NOT_ON_ESP_AND_NO_MEDIA_PARTITION_GUID & goto end
    if /i "!C_MEDIA_PARTITION_GUID!"=="!C_TARGET_PARTITION_GUID!" call :refuse 44 MEDIA_IS_TARGET & goto end
    if /i "!C_MEDIA_PARTITION_GUID!"=="!C_BOOT_ESP_PARTITION_GUID!" call :refuse 44 MEDIA_IS_BOOT_ESP & goto end
    "%TOOL%" online !C_MEDIA_PARTITION_GUID! basic >"%OUT%\resolve-media.txt" 2>&1
    set "RC=!ERRORLEVEL!"
    call :readkv "%OUT%\resolve-media.txt" MED_
    if not "!RC!"=="0" call :refuse 44 MEDIA_!MED_RESOLVE_RESULT! & goto end
    if "!MED_RESOLVE_DISK!"=="!TGT_RESOLVE_DISK!" call :refuse 44 MEDIA_ON_TARGET_DISK & goto end
    set "MEDIA_VOL=!MED_RESOLVE_VOLUME!"
    if /i not "!MED_RESOLVE_LETTER!"=="NONE" set "MEDIA=!MED_RESOLVE_LETTER!"
    if not defined MEDIA call :mount_volume "!MED_RESOLVE_VOLUME!" MEDIA "M N O P Q R K L"
    if not defined MEDIA call :refuse 45 MEDIA_NO_LETTER & goto end
    if not exist "!MEDIA!\NTASI\J773G-MEDIA.TAG" call :refuse 43 MEDIA_TAG_MISSING & goto end
)
set "IMG="
set "SWM="
if exist "!MEDIA!\NTASI\media\install.swm" (
    set "IMG=!MEDIA!\NTASI\media\install.swm"
    set "SWM=/SWMFile:!MEDIA!\NTASI\media\install*.swm"
) else if exist "!MEDIA!\NTASI\media\install.wim" (
    set "IMG=!MEDIA!\NTASI\media\install.wim"
) else if exist "!MEDIA!\NTASI\media\install.esd" (
    set "IMG=!MEDIA!\NTASI\media\install.esd"
)
if not defined IMG call :refuse 46 MEDIA_IMAGE_MISSING & goto end
set "RUN_CMD=Dism.exe /English /Get-WimInfo /WimFile:!IMG! /Index:!IDX!"
call :run 600 media-wiminfo
if not "!RUN_RC!"=="0" call :refuse 47 MEDIA_INDEX_ABSENT & goto end
find.exe /i "arm64" "%OUT%\media-wiminfo.txt" >nul 2>&1 || (call :refuse 47 MEDIA_NOT_ARM64 & goto end)
set "EDITION="
for /f "usebackq tokens=1,* delims=:" %%A in ("%OUT%\media-wiminfo.txt") do (
    if /i "%%A"=="Edition " set "EDITION=%%B"
)
if defined EDITION set "EDITION=!EDITION:~1!"
if defined C_WIM_EDITION if /i not "!EDITION!"=="!C_WIM_EDITION!" call :refuse 47 MEDIA_EDITION_MISMATCH & goto end
call :emit "AURORA_J773G_INSTALL_MEDIA image=!IMG! index=!IDX! edition=!EDITION!"

rem ------------------------------------------------------------- target volume
rem Now, and only now, the target's disk comes online (in memory: no sector is
rem written by that) so its file system can be checked. Its other partitions
rem (the boot ESP, the MSR) get no mount point from that.
"%TOOL%" online !C_TARGET_PARTITION_GUID! basic >"%OUT%\online-target.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\online-target.txt" TGO_
if not "!RC!"=="0" call :refuse 34 TARGET_ONLINE_!TGO_RESOLVE_RESULT! & goto end
if not "!TGO_RESOLVE_DISK!"=="!TGT_RESOLVE_DISK!" call :refuse 34 TARGET_CHANGED_DISK & goto end
if "!TGO_RESOLVE_VOLUME!"=="!ESP_RESOLVE_VOLUME!" call :refuse 35 TARGET_IS_ESP & goto end
set "TGT_RESOLVE_VOLUME=!TGO_RESOLVE_VOLUME!"
set "TGT_RESOLVE_LETTER=!TGO_RESOLVE_LETTER!"
set "TFS=!TGO_RESOLVE_FS!"
set "TLABEL=!TGO_RESOLVE_LABEL!"
rem aurora-j773g-disks printed the label with its cmd metacharacters replaced:
rem neither the TARGET_LABEL comparison nor the format's label prompt could use it.
if "!TGO_RESOLVE_LABEL_SAFE!"=="0" call :refuse 41 TARGET_LABEL_UNSAFE & goto end
if /i "!TFS!"=="RAW" (
    if /i not "!C_FORMAT_TARGET!"=="YES" call :refuse 36 TARGET_RAW_NEEDS_FORMAT_TARGET_YES & goto end
) else (
    if /i not "!TGT_RESOLVE_LETTER!"=="NONE" set "TGT=!TGT_RESOLVE_LETTER!"
    if not defined TGT call :mount_volume "!TGT_RESOLVE_VOLUME!" TGT "W V U T R Q P O N"
    if not defined TGT call :refuse 37 TARGET_NO_LETTER & goto end
    if exist "!TGT!\Windows\System32\config\SYSTEM" call :refuse 38 TARGET_HAS_WINDOWS & goto end
    if exist "!TGT!\Windows\" call :refuse 38 TARGET_HAS_WINDOWS & goto end
    set "ENTRIES=0"
    for /f "delims=" %%E in ('dir /a /b "!TGT!\" 2^>nul') do (
        if /i not "%%E"=="System Volume Information" if /i not "%%E"=="$RECYCLE.BIN" set /a ENTRIES+=1
    )
    if not "!ENTRIES!"=="0" call :refuse 39 TARGET_NOT_EMPTY & goto end
    if /i "!TFS:~0,3!"=="FAT" (
        if /i not "!C_FORMAT_TARGET!"=="YES" call :refuse 40 TARGET_FAT_NEEDS_FORMAT_TARGET_YES & goto end
        if not "!TLABEL!"=="" if /i not "!TLABEL!"=="!C_TARGET_LABEL!" call :refuse 41 TARGET_LABEL_MISMATCH & goto end
    ) else if /i "!TFS!"=="exFAT" (
        if /i not "!C_FORMAT_TARGET!"=="YES" call :refuse 40 TARGET_EXFAT_NEEDS_FORMAT_TARGET_YES & goto end
        if not "!TLABEL!"=="" if /i not "!TLABEL!"=="!C_TARGET_LABEL!" call :refuse 41 TARGET_LABEL_MISMATCH & goto end
    ) else if /i not "!TFS!"=="NTFS" (
        call :refuse 42 TARGET_FS_!TFS! & goto end
    )
)
call :emit "AURORA_J773G_INSTALL_TARGET volume=!TGT_RESOLVE_VOLUME! disk=!TGT_RESOLVE_DISK! partition=!TGT_RESOLVE_PARTITION! bus=!TGT_RESOLVE_BUS_NAME! fs=!TFS! length=!TGT_RESOLVE_LENGTH!"

rem ------------------------------------------------------------- boot ESP volume
rem Same disk as the target, online now: give it a letter and look inside. It
rem must be FAT32, not the tagged project ESP, and hold nothing but file-system
rem metadata (Windows' or macOS', from a mount after it was formatted).
"%TOOL%" online !C_BOOT_ESP_PARTITION_GUID! esp >"%OUT%\online-boot-esp.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\online-boot-esp.txt" BEO_
if not "!RC!"=="0" call :refuse 28 BOOT_ESP_ONLINE_!BEO_RESOLVE_RESULT! & goto end
if not "!BEO_RESOLVE_DISK!"=="!TGT_RESOLVE_DISK!" call :refuse 26 LAYOUT_NOT_SAME_DISK & goto end
if "!BEO_RESOLVE_VOLUME!"=="!ESP_RESOLVE_VOLUME!" call :refuse 25 BOOT_ESP_IS_PROJECT_ESP & goto end
if "!BEO_RESOLVE_VOLUME!"=="!TGT_RESOLVE_VOLUME!" call :refuse 25 BOOT_ESP_IS_TARGET & goto end
if /i not "!BEO_RESOLVE_FS!"=="FAT32" call :refuse 27 BOOT_ESP_NOT_FAT32 & goto end
if /i "!BEO_RESOLVE_LABEL!"=="J773GESP" call :refuse 27 BOOT_ESP_LABEL_RESERVED & goto end
if /i not "!BEO_RESOLVE_LETTER!"=="NONE" set "BESP=!BEO_RESOLVE_LETTER!"
if not defined BESP call :refuse 29 BOOT_ESP_NO_LETTER & goto end
if exist "!BESP!\NTASI\J773G-ESP.TAG" call :refuse 25 BOOT_ESP_IS_PROJECT_ESP & goto end
set "BENTRIES=0"
for /f "delims=" %%E in ('dir /a /b "!BESP!\" 2^>nul') do (
    set "ENTRY=%%E"
    set "META=0"
    for %%I in ("System Volume Information" "$RECYCLE.BIN" ".fseventsd" ".Spotlight-V100" ".Trashes" ".TemporaryItems") do if /i "%%E"==%%I set "META=1"
    if "!ENTRY:~0,2!"=="._" set "META=1"
    if "!META!"=="0" set /a BENTRIES+=1
    >>"%OUT%\boot-esp-entries.txt" echo %%E meta=!META!
)
if not "!BENTRIES!"=="0" call :refuse 28 BOOT_ESP_NOT_EMPTY & goto end
call :emit "AURORA_J773G_INSTALL_BOOT_ESP volume=!BEO_RESOLVE_VOLUME! disk=!BEO_RESOLVE_DISK! fs=!BEO_RESOLVE_FS! label=!BEO_RESOLVE_LABEL! letter=!BESP!"

rem ------------------------------------------------------------- HAL decision
set "WITH_HAL=0"
if /i "!C_AICHAL!"=="force" set "WITH_HAL=1"
if /i "!C_AICHAL!"=="auto" "%TOOL%" module-loaded HalExtAppleInterruptController.dll >nul 2>&1 && set "WITH_HAL=1"
call :emit "AURORA_J773G_INSTALL_PREFLIGHT_OK image=!IMG! index=!IDX! edition=!EDITION! format=!C_FORMAT_TARGET! hal=!WITH_HAL! optional=!OD_LIST! oobe=!C_OOBE! bus=!TGT_RESOLVE_BUS_NAME! usb_boot=!USB_BOOT! boot_esp=!BESP!"

rem ================================================== writes start here
set "WRITES_STARTED=1"
call :disarm running
set "SCRATCH="
rem 1. format (only the resolved target volume, by the letter just mapped to it)
if not defined TGT if /i not "!TGT_RESOLVE_LETTER!"=="NONE" set "TGT=!TGT_RESOLVE_LETTER!"
if /i "!C_FORMAT_TARGET!"=="YES" (
    if not defined TGT call :mount_volume "!TGT_RESOLVE_VOLUME!" TGT "W V U T R Q P O N"
    if not defined TGT call :fail 50 TARGET_NO_LETTER_FOR_FORMAT & goto end
    if "!TLABEL!"=="" (
        set "RUN_CMD=format.com !TGT! /FS:NTFS /Q /V:Windows /Y"
    ) else (
        set "RUN_CMD=cmd.exe /c echo !TLABEL!| format.com !TGT! /FS:NTFS /Q /V:Windows /Y"
    )
    call :run 900 format-target
    if not "!RUN_RC!"=="0" call :fail 51 FORMAT_FAILED & goto end
)
"%TOOL%" resolve !C_TARGET_PARTITION_GUID! basic !MINGB!G >"%OUT%\resolve-target-after-format.txt" 2>&1
call :readkv "%OUT%\resolve-target-after-format.txt" TG2_
if not "!TG2_RESOLVE_VOLUME!"=="!TGT_RESOLVE_VOLUME!" call :fail 52 TARGET_CHANGED_IDENTITY & goto end
if /i not "!TG2_RESOLVE_FS!"=="NTFS" call :fail 52 TARGET_NOT_NTFS & goto end
if not defined TGT call :mount_volume "!TGT_RESOLVE_VOLUME!" TGT "W V U T R Q P O N"
if not defined TGT call :fail 52 TARGET_NO_LETTER & goto end
set "SCRATCH=!TGT!\$J773G-scratch"
mkdir "!SCRATCH!" >nul 2>&1

rem 2. apply the image
set "RUN_CMD=Dism.exe /English /Apply-Image /ImageFile:!IMG! !SWM! /Index:!IDX! /ApplyDir:!TGT!\ /CheckIntegrity /Verify /ScratchDir:!SCRATCH!"
call :run 14400 apply-image
if not "!RUN_RC!"=="0" call :fail 53 APPLY_FAILED & goto end
if not exist "!TGT!\Windows\System32\config\SYSTEM" call :fail 53 APPLY_INCOMPLETE & goto end

rem 3. trust the test signers in the installed image (Root/CA/TrustedPublisher)
rem    and check the time zone the answer file names exists in this image
call :offline_software
if errorlevel 1 call :fail 54 OFFLINE_SOFTWARE_FAILED & goto end

rem 4. drivers: when decided above, the AIC3 HAL extension (public build: no AppleSerial).
rem    Never AppleNvme: the internal SSD stays without a driver.
if "!WITH_HAL!"=="1" (
    set "RUN_CMD=Dism.exe /English /Image:!TGT!\ /Add-Driver /Driver:%PKG%\aic-hal\HalExtAppleInterruptController.inf /ForceUnsigned /ScratchDir:!SCRATCH!"
    call :run 1800 add-driver-aichal
    if not "!RUN_RC!"=="0" call :fail 57 ADD_DRIVER_AICHAL_FAILED & goto end
    copy /b /y "%PKG%\aic-hal\HalExtAppleInterruptController.dll" "!TGT!\Windows\System32\HalExtAppleInterruptController.dll" >"%OUT%\hal-copy.txt" 2>&1
    if errorlevel 1 call :fail 57 HAL_COPY_FAILED & goto end
)
rem 4b. optional drivers (OPTIONAL_DRIVERS): each one absent or refused is a
rem     warning, never a failure; nothing here can stop the install.
set "OD_ADDED=0"
set "OD_WARN=0"
if "!OD_WANT_nic!"=="1" call :optional_driver nic aurora-bcm5776x-net AuroraBcm5776xNet
if "!OD_WANT_gpu!"=="1" call :optional_driver gpu agx-wddm-j773g-probe AppleAgxWddm
if "!OD_WANT_audio!"=="1" call :optional_driver audio apple-aop-audio AppleAopAudio
if "!OD_WANT_wifi!"=="1" call :optional_driver dart apple-dart AppleDart
if "!OD_WANT_wifi!"=="1" call :optional_driver wifi apple-bcm-wifi AppleBcmWifi
if "!OD_WANT_wifi!"=="1" call :optional_driver bt apple-bcm-bluetooth AppleBcmBluetooth
if "!OD_WANT_display!"=="1" call :optional_driver display apple-display-ext AppleDisplayExt
set "RUN_CMD=Dism.exe /English /Image:!TGT!\ /Get-Drivers /Format:Table"
call :run 600 offline-drivers

rem 5. offline SYSTEM: USB boot stack, SAN policy, UTC clock, no device
rem    encryption, no fast startup, no AppleNvme service, OSEDB binding
call :offline_system
if errorlevel 1 call :fail 58 OFFLINE_SYSTEM_CHECK_FAILED & goto end

rem 5b. this Mac's wireless firmware bundle (offline mode: blobs to the target,
rem     the addresses into its SYSTEM hive, which the bundle loads and unloads
rem     itself), only with wifi chosen and the bundle in this WinPE; after step
rem     5, so a bundle that leaves its hive loaded cannot fail the install.
set "WIRELESS_FW=absent"
if "!OD_WANT_wifi!"=="1" if exist "%J7%wireless\ntasi-wireless-firmware-install.cmd" (
    set "RUN_CMD=cmd.exe /d /c %J7%wireless\ntasi-wireless-firmware-install.cmd !TGT!"
    call :run 600 wireless-firmware
    if "!RUN_RC!"=="0" (set "WIRELESS_FW=staged") else (
        set "WIRELESS_FW=failed-rc!RUN_RC!"
        set /a OD_WARN+=1
        call :emit "AURORA_J773G_INSTALL_WARNING wireless firmware bundle rc=!RUN_RC!"
    )
)

rem 6. unattended OOBE (no keyboard on a Mac mini before USB works)
if /i "!C_OOBE!"=="unattended" (
    if not exist "!TGT!\Windows\Panther" mkdir "!TGT!\Windows\Panther"
    copy /y "!UNATTEND!" "!TGT!\Windows\Panther\unattend.xml" >nul 2>&1
    if errorlevel 1 call :fail 59 UNATTEND_COPY_FAILED & goto end
    if not exist "!TGT!\Windows\Setup\Scripts" mkdir "!TGT!\Windows\Setup\Scripts"
    copy /y "%J7%j773g-firstlogon.cmd" "!TGT!\Windows\Setup\Scripts\j773g-firstlogon.cmd" >nul 2>&1
    if errorlevel 1 call :fail 59 FIRSTLOGON_COPY_FAILED & goto end
    copy /y "%TOOL%" "!TGT!\Windows\Setup\Scripts\aurora-j773g-disks.exe" >nul 2>&1
    if errorlevel 1 call :fail 59 TOOL_COPY_FAILED & goto end
    copy /y "%J7%j773g-boot-evidence.cmd" "!TGT!\Windows\Setup\Scripts\j773g-boot-evidence.cmd" >nul 2>&1
    if errorlevel 1 call :fail 59 BOOT_EVIDENCE_COPY_FAILED & goto end
    rem Host QEMU runs only: power off after the first logon and after the next
    rem boot's evidence (each script deletes its file and needs QEMU's SMBIOS).
    if /i "!C_FIRSTLOGON_END!"=="shutdown" >"!TGT!\Windows\Setup\Scripts\j773g-firstlogon.end" echo shutdown
    if /i "!C_FIRSTLOGON_END!"=="shutdown" >"!TGT!\Windows\Setup\Scripts\j773g-boot-evidence.end" echo shutdown
)

rem 7. boot files and BCD on the target disk's own ESP (resolved by GUID,
rem    checked FAT32 and empty above). The project ESP is never written here.
set "BCDBOOT_RAN=1"
set "RUN_CMD=bcdboot.exe !TGT!\Windows /s !BESP! /f UEFI /l @IDIOMA@ /v"
call :run 600 bcdboot
set "BCDBOOT_RC=!RUN_RC!"
set "STORE=!BESP!\EFI\Microsoft\Boot\BCD"
if not exist "!STORE!" call :fail 61 BOOT_ESP_HAS_NO_BCD & goto end
set "RUN_CMD=bcdedit.exe /store !STORE! /enum {default} /v"
call :run 120 bcd-default
find.exe /i "winload.efi" "%OUT%\bcd-default.txt" >nul 2>&1 || (call :fail 61 BCD_HAS_NO_WINDOWS_LOADER & goto end)
rem The WinPE entry boots a RAM disk ({7619dcc9-...}, device ramdisk=...); the
rem new default must boot the target partition.
find.exe /i "7619dcc9-fafe-11d9-b411-000476eba25f" "%OUT%\bcd-default.txt" >nul 2>&1 && (call :fail 61 BCD_DEFAULT_IS_WINPE & goto end)
find.exe /i "ramdisk=" "%OUT%\bcd-default.txt" >nul 2>&1 && (call :fail 61 BCD_DEFAULT_IS_WINPE & goto end)
find.exe /i "partition=!TGT!" "%OUT%\bcd-default.txt" >nul 2>&1 || (call :fail 61 BCD_DEFAULT_NOT_ON_TARGET & goto end)
set "RUN_CMD=bcdedit.exe /store !STORE! /enum {bootmgr} /v"
call :run 120 bcd-bootmgr
find.exe /i "partition=!BESP!" "%OUT%\bcd-bootmgr.txt" >nul 2>&1 || (call :fail 61 BOOTMGR_NOT_ON_BOOT_ESP & goto end)
if not "!BCDBOOT_RC!"=="0" call :emit "AURORA_J773G_INSTALL_WARNING bcdboot rc=!BCDBOOT_RC! but the boot ESP holds the new store (firmware variables are optional here)"
for %%S in ("/set {default} testsigning on" "/set {default} recoveryenabled No" "/set {default} bootstatuspolicy IgnoreAllFailures" "/timeout 3") do (
    set "RUN_CMD=bcdedit.exe /store !STORE! %%~S"
    call :run 60 bcdedit-set
    if not "!RUN_RC!"=="0" call :fail 62 BCDEDIT_FAILED & goto end
)
set "RUN_CMD=bcdedit.exe /store !STORE! /enum all /v"
call :run 120 bcd-after
find.exe /i "testsigning" "%OUT%\bcd-after.txt" >nul 2>&1 || (call :fail 62 TESTSIGNING_NOT_SET & goto end)
rem The removable-media path, Mu's and QEMU edk2's default when no boot entry
rem names the disk.
set "FALLBACK_LOADER=bcdboot"
if not exist "!BESP!\EFI\BOOT\BOOTAA64.EFI" (
    set "FALLBACK_LOADER=copied"
    if not exist "!BESP!\EFI\BOOT" mkdir "!BESP!\EFI\BOOT"
    copy /b /y "!BESP!\EFI\Microsoft\Boot\bootmgfw.efi" "!BESP!\EFI\BOOT\BOOTAA64.EFI" >nul 2>&1
    if errorlevel 1 call :fail 64 FALLBACK_LOADER_COPY_FAILED & goto end
)
if not exist "!BESP!\NTASI" mkdir "!BESP!\NTASI"
(
    echo Aurora J773g Windows system ESP v1
    echo The installed Windows writes its first-logon evidence only to the ESP carrying this file.
    echo target=!C_TARGET_PARTITION_GUID!
    echo boot_esp=!C_BOOT_ESP_PARTITION_GUID!
    echo disk_id=!LAY_LAYOUT_DISK_ID!
) >"!BESP!\NTASI\J773G-WINDOWS-ESP.TAG"
if not exist "!BESP!\NTASI\J773G-WINDOWS-ESP.TAG" call :fail 64 BOOT_ESP_TAG_FAILED & goto end
dir /s /b "!BESP!\EFI" >"%OUT%\boot-esp-files.txt" 2>&1

rem 8. final checks. The INF installs with DIRID 13 (run from the DriverStore),
rem so the binaries live under DriverStore\FileRepository, not System32\drivers.
for %%F in (Windows\System32\winload.efi Windows\System32\config\SYSTEM) do (
    if not exist "!TGT!\%%F" call :fail 63 MISSING_%%~nxF & goto end
)
set "FOUND_FILE="
for /f "delims=" %%P in ('dir /s /b "!TGT!\Windows\System32\DriverStore\FileRepository\AppleNvme.sys" 2^>nul') do set "FOUND_FILE=%%P"
if defined FOUND_FILE call :fail 63 APPLENVME_IN_IMAGE & goto end
if exist "!SCRATCH!" rmdir /s /q "!SCRATCH!" >nul 2>&1
>>"%RESULT_FILE%" echo INSTALL_RESULT=INSTALLED
>>"%RESULT_FILE%" echo target_volume=!TGT_RESOLVE_VOLUME!
>>"%RESULT_FILE%" echo target_partition_guid=!C_TARGET_PARTITION_GUID!
>>"%RESULT_FILE%" echo boot_esp_partition_guid=!C_BOOT_ESP_PARTITION_GUID!
>>"%RESULT_FILE%" echo disk_id=!LAY_LAYOUT_DISK_ID!
>>"%RESULT_FILE%" echo wim_index=!IDX!
>>"%RESULT_FILE%" echo wim_edition=!EDITION!
>>"%RESULT_FILE%" echo aichal=!WITH_HAL!
>>"%RESULT_FILE%" echo target_bus=!TGT_RESOLVE_BUS_NAME!
>>"%RESULT_FILE%" echo usb_boot=!USB_BOOT!
>>"%RESULT_FILE%" echo nvme_package=none
>>"%RESULT_FILE%" echo san_policy=4
>>"%RESULT_FILE%" echo rtc_utc=1
>>"%RESULT_FILE%" echo oobe=!C_OOBE!
>>"%RESULT_FILE%" echo oobe_user=!C_OOBE_USER!
>>"%RESULT_FILE%" echo time_zone=!C_TIME_ZONE!
>>"%RESULT_FILE%" echo time_zone_known=!TZ_KNOWN!
>>"%RESULT_FILE%" echo firstlogon_end=!C_FIRSTLOGON_END!
>>"%RESULT_FILE%" echo fallback_loader=!FALLBACK_LOADER!
>>"%RESULT_FILE%" echo optional_drivers=!OD_LIST!
>>"%RESULT_FILE%" echo optional_added=!OD_ADDED!
>>"%RESULT_FILE%" echo optional_warnings=!OD_WARN!
>>"%RESULT_FILE%" echo wireless_firmware=!WIRELESS_FW!
if exist "%OUT%\optional-result.txt" type "%OUT%\optional-result.txt" >>"%RESULT_FILE%"
call :disarm done
call :emit "AURORA_J773G_INSTALL_DONE target=!TGT! boot_esp=!BESP!"
set "FINAL=0"
goto end_rc

rem ================================================================ helpers

:refuse
rem %1 code, %2 reason. Nothing has been written to any disk at this point
rem except the renamed config on the project ESP.
>>"%RESULT_FILE%" echo INSTALL_RESULT=REFUSED_%~2
call :emit "AURORA_J773G_INSTALL_REFUSED code=%~1 reason=%~2 -- NOTHING WRITTEN"
set "FINAL=%~1"
call :disarm refused-%~1
exit /b 0

:fail
rem The project ESP's BCD and boot files were never touched: WinPE still boots.
>>"%RESULT_FILE%" echo INSTALL_RESULT=FAILED_%~2
call :emit "AURORA_J773G_INSTALL_FAILED code=%~1 reason=%~2 -- PARTIAL, see %OUT%"
set "FINAL=%~1"
call :disarm failed-%~1
exit /b 0

:disarm
rem Rename the config so it never runs twice. Only the file this run read.
if "!CFG_STATE!"=="untouched" (
    if exist "%CFG%" (
        set "DISARMED=%CFG%.%~1"
        if exist "!DISARMED!" del /f /q "!DISARMED!" >nul 2>&1
        move /y "%CFG%" "!DISARMED!" >nul 2>&1
        set "CFG_STATE=!DISARMED!"
    )
) else (
    if exist "!CFG_STATE!" (
        set "DISARMED=%CFG%.%~1"
        if exist "!DISARMED!" del /f /q "!DISARMED!" >nul 2>&1
        move /y "!CFG_STATE!" "!DISARMED!" >nul 2>&1
        set "CFG_STATE=!DISARMED!"
    )
)
call :emit "AURORA_J773G_INSTALL_CONFIG now=!CFG_STATE!"
exit /b 0

:readkv
rem %1 file, %2 prefix: every KEY=VALUE line becomes <prefix>KEY
for /f "usebackq tokens=1,* delims==" %%A in ("%~1") do (
    set "K=%%A"
    if "!K: =!"=="!K!" set "%~2%%A=%%B"
)
exit /b 0

:mount_volume
rem %1 volume GUID path, %2 variable that receives "X:", %3 letters to try
for %%L in (%~3) do (
    if not defined %~2 (
        vol %%L: >nul 2>&1
        if errorlevel 1 (
            mountvol.exe %%L:\ %~1 >>"%LOG%" 2>&1
            if not errorlevel 1 set "%~2=%%L:"
        )
    )
)
exit /b 0

:run
"%TOOL%" run %~1 "%OUT%\%~2.txt" !RUN_CMD! >"%OUT%\%~2.run" 2>&1
set "RUN_RC=!ERRORLEVEL!"
set "RUN_LINE="
for /f "usebackq delims=" %%L in ("%OUT%\%~2.run") do set "RUN_LINE=%%L"
>>"%OUT%\steps.txt" echo %~2: !RUN_CMD! -^> !RUN_LINE!
call :emit "INSTALL_STEP %~2 rc=!RUN_RC! !RUN_LINE!"
exit /b !RUN_RC!

:emit
echo %~1
>>"%LOG%" echo %~1
exit /b 0

:optional_driver
rem %1 result name, %2 package directory, %3 INF base name. An optional package
rem the WinPE does not carry, or one Dism refuses, is a warning: the install
rem goes on (the device it binds stays without a driver).
set "OD_INF=%PKG%\%~2\%~3.inf"
set "OD_STATE=absent"
if exist "!OD_INF!" (
    set "RUN_CMD=Dism.exe /English /Image:!TGT!\ /Add-Driver /Driver:!OD_INF! /ForceUnsigned /ScratchDir:!SCRATCH!"
    call :run 1800 add-driver-%~1
    if "!RUN_RC!"=="0" (
        set "OD_STATE=added"
        set /a OD_ADDED+=1
    ) else (
        set "OD_STATE=failed-rc!RUN_RC!"
    )
)
if not "!OD_STATE!"=="added" (
    set /a OD_WARN+=1
    call :emit "AURORA_J773G_INSTALL_WARNING optional driver %~1 (%~2): !OD_STATE!"
)
>>"%OUT%\optional-result.txt" echo optional_%~1=!OD_STATE!
exit /b 0

:reg_dword
rem %1 key, %2 value name, %3 variable that receives the value (decimal, empty if absent)
set "%~3="
for /f "tokens=3" %%V in ('reg.exe query "%~1" /v %~2 2^>nul ^| find.exe /i "%~2"') do set /a %~3=%%V
exit /b 0

:set_dword
rem %1 key, %2 value name, %3 data (decimal), %4 evidence name; read back
reg.exe add "%~1" /v %~2 /t REG_DWORD /d %~3 /f >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
call :reg_dword "%~1" %~2 BACK
if not "!BACK!"=="%~3" set "SYS_FAIL=1"
>>"%OUT%\offline-system.txt" echo %~4=!BACK!
exit /b 0

:offline_software
rem certutil writes the WinPE (RAM) store; reg copy moves each certificate's
rem registry blob into the offline SOFTWARE hive. The time zone of the answer
rem file is looked up there too (TZ_KNOWN, reported; Windows falls back to its
rem default when it is unknown).
set "HIVE=HKLM\J773G_SOFTWARE"
reg.exe load !HIVE! "!TGT!\Windows\System32\config\SOFTWARE" >"%OUT%\reg-load-software.txt" 2>&1
if errorlevel 1 exit /b 1
set "CERT_FAIL=0"
for /f "usebackq tokens=1,2,3" %%A in ("%J7%certs\THUMBPRINTS.txt") do (
    certutil.exe -addstore -f %%A "%J7%certs\%%C" >>"%OUT%\offline-certs.txt" 2>&1
    reg.exe copy "HKLM\SOFTWARE\Microsoft\SystemCertificates\%%A\Certificates\%%B" "!HIVE!\Microsoft\SystemCertificates\%%A\Certificates\%%B" /s /f >>"%OUT%\offline-certs.txt" 2>&1
    if errorlevel 1 set "CERT_FAIL=1"
    reg.exe query "!HIVE!\Microsoft\SystemCertificates\%%A\Certificates\%%B" >>"%OUT%\offline-certs.txt" 2>&1
    if errorlevel 1 set "CERT_FAIL=1"
)
set "TZ_KNOWN=n/a"
if defined C_TIME_ZONE (
    set "TZ_KNOWN=0"
    reg.exe query "!HIVE!\Microsoft\Windows NT\CurrentVersion\Time Zones\!C_TIME_ZONE!" /v Std >"%OUT%\time-zone.txt" 2>&1 && set "TZ_KNOWN=1"
)
reg.exe query "!HIVE!\Microsoft\Windows NT\CurrentVersion" /v EditionID >"%OUT%\image-edition.txt" 2>&1
reg.exe unload !HIVE! >>"%OUT%\offline-certs.txt" 2>&1
if errorlevel 1 exit /b 1
exit /b !CERT_FAIL!

:offline_system
set "HIVE=HKLM\J773G_SYSTEM"
reg.exe load !HIVE! "!TGT!\Windows\System32\config\SYSTEM" >"%OUT%\reg-load-system.txt" 2>&1
if errorlevel 1 exit /b 1
set "SYS_FAIL=0"
set "SELECT_DEFAULT="
for /f "tokens=3" %%V in ('reg.exe query !HIVE!\Select /v Default 2^>nul ^| find.exe /i "Default"') do set /a SELECT_DEFAULT=%%V
if not defined SELECT_DEFAULT set "SYS_FAIL=1"
if defined SELECT_DEFAULT (
    set "CSPAD=00!SELECT_DEFAULT!"
    set "CS=ControlSet!CSPAD:~-3!"
    >"%OUT%\offline-system.txt" echo default_control_set=!CS!
    rem No AppleNvme anywhere in the installed image: no service, no binding.
    reg.exe query !HIVE!\!CS!\Services\AppleNvmeJ773g >nul 2>&1 && set "SYS_FAIL=1"
    reg.exe query !HIVE!\!CS!\Services\AppleNvmeJ773g >nul 2>&1 && >>"%OUT%\offline-system.txt" echo applenvme_service=present
    reg.exe query !HIVE!\!CS!\Services\AppleNvmeJ773g >nul 2>&1 || >>"%OUT%\offline-system.txt" echo applenvme_service=absent
    reg.exe query !HIVE!\DriverDatabase\DeviceIds\ACPI\NTAS8132 >nul 2>&1 && set "SYS_FAIL=1"
    reg.exe query !HIVE!\DriverDatabase\DeviceIds\ACPI\NTAS8132 >nul 2>&1 || >>"%OUT%\offline-system.txt" echo ntas8132_binding=absent
    reg.exe query !HIVE!\!CS!\Services\AppleSerial /v Start >>"%OUT%\offline-system.txt" 2>&1
    if "!USB_BOOT!"=="1" call :usb_boot_stack
    call :offline_policies
    if "!WITH_HAL!"=="1" (
        for %%S in (Current Default LastKnownGood) do (
            set "SEL="
            for /f "tokens=3" %%V in ('reg.exe query !HIVE!\Select /v %%S 2^>nul ^| find.exe /i "%%S"') do set /a SEL=%%V
            if defined SEL (
                set "SPAD=00!SEL!"
                set "OSEDB=!HIVE!\ControlSet!SPAD:~-3!\Control\OSExtensionDatabase\VEN_APPL&DEV_0008"
                reg.exe add "!OSEDB!" /v HALExtension /t REG_SZ /d HalExtAppleInterruptController.dll /f >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
                reg.exe query "!OSEDB!" /v HALExtension >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
            )
        )
    )
)
reg.exe unload !HIVE! >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
exit /b !SYS_FAIL!

:offline_policies
rem In every control set Select names, each read back:
rem   SAN policy OfflineInternal (4): any internal disk stays offline and
rem     read-only in the installed Windows (and it has no AppleNvme anyway);
rem   RealTimeIsUniversal=1: Mu, macOS and QEMU keep the RTC in UTC;
rem   PreventDeviceEncryption=1: no automatic BitLocker of the external disk;
rem   HiberbootEnabled=0: no fast startup, so a shutdown under host QEMU is
rem     never resumed on the Mac.
for %%S in (Current Default LastKnownGood) do (
    set "SEL="
    for /f "tokens=3" %%V in ('reg.exe query !HIVE!\Select /v %%S 2^>nul ^| find.exe /i "%%S"') do set /a SEL=%%V
    if defined SEL (
        set "SPAD=00!SEL!"
        set "PCS=!HIVE!\ControlSet!SPAD:~-3!"
        >>"%OUT%\offline-system.txt" echo policies ControlSet!SPAD:~-3! [%%S]
        call :set_dword "!PCS!\Services\partmgr\Parameters" SanPolicy 4 san_policy
        call :set_dword "!PCS!\Control\TimeZoneInformation" RealTimeIsUniversal 1 rtc_utc
        call :set_dword "!PCS!\Control\BitLocker" PreventDeviceEncryption 1 prevent_device_encryption
        call :set_dword "!PCS!\Control\Session Manager\Power" HiberbootEnabled 0 hiberboot
    )
)
exit /b 0

:usb_boot_stack
rem The Windows disk is on USB: winload must load the USB storage stack as boot
rem drivers. Both ways Windows has: Start=0 on each service and the USB (0x4)
rem and USB3 (0x10) bits of Control\BootDriverFlags, which load the services
rem whose BootFlags carry them (the image ships 0x1C; kept, bits only added).
rem Every control set Select names, then read back.
>>"%OUT%\offline-system.txt" echo usb_boot_stack=1
for %%S in (Current Default LastKnownGood) do (
    set "SEL="
    for /f "tokens=3" %%V in ('reg.exe query !HIVE!\Select /v %%S 2^>nul ^| find.exe /i "%%S"') do set /a SEL=%%V
    if defined SEL (
        set "SPAD=00!SEL!"
        set "UCS=!HIVE!\ControlSet!SPAD:~-3!"
        set "BDF=0"
        for /f "tokens=3" %%V in ('reg.exe query "!UCS!\Control" /v BootDriverFlags 2^>nul ^| find.exe /i "BootDriverFlags"') do set /a BDF=%%V
        set /a "BDF_NEW=BDF | 0x14"
        reg.exe add "!UCS!\Control" /v BootDriverFlags /t REG_DWORD /d !BDF_NEW! /f >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
        set "BDF_BACK=0"
        for /f "tokens=3" %%V in ('reg.exe query "!UCS!\Control" /v BootDriverFlags 2^>nul ^| find.exe /i "BootDriverFlags"') do set /a BDF_BACK=%%V
        set /a "BDF_BITS=BDF_BACK & 0x14"
        if not "!BDF_BITS!"=="20" set "SYS_FAIL=1"
        >>"%OUT%\offline-system.txt" echo ControlSet!SPAD:~-3! BootDriverFlags !BDF! -^> !BDF_BACK!
        for %%D in (USBXHCI UCX01000 USBHUB3 USBSTOR UASPStor usbccgp) do (
            reg.exe query "!UCS!\Services\%%D" /v Start >nul 2>&1 || set "SYS_FAIL=1"
            reg.exe add "!UCS!\Services\%%D" /v Start /t REG_DWORD /d 0 /f >>"%OUT%\offline-system.txt" 2>&1 || set "SYS_FAIL=1"
            reg.exe query "!UCS!\Services\%%D" /v Start >>"%OUT%\offline-system.txt" 2>&1
            reg.exe query "!UCS!\Services\%%D" /v Start 2>nul | find.exe /i "REG_DWORD    0x0" >nul || set "SYS_FAIL=1"
        )
    )
)
exit /b 0

:end
if not defined FINAL set "FINAL=99"
:end_rc
call :emit "AURORA_J773G_INSTALL_END rc=!FINAL!"
rem Once the boot ESP was written, the install evidence also goes there (the
rem disk that leaves this machine carries its own record).
if "!WRITES_STARTED!"=="1" if defined BESP if "!BCDBOOT_RAN!"=="1" (
    xcopy.exe "%OUT%" "!BESP!\NTASI\j773g\evidence\install\" /E /I /Y /Q >nul 2>&1
)
exit /b !FINAL!
