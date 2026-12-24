@echo off
rem SPDX-License-Identifier: MIT
rem J773g (Mac16,10) WinPE, unattended: no keyboard, no prompt, every step
rem bounded in time. It records what this boot saw and writes it to the
rem project ESP (the FAT volume carrying \NTASI\J773G-ESP.TAG) and to COM1 when
rem AppleSerial is up. It writes NOTHING else on any disk, unless the ESP holds
rem an armed \NTASI\j773g\install.cfg (then j773g-install.cmd decides), or the
rem steps key asks for wu:off|wu:on and that ESP's winpe.cfg names
rem WINDOWS_PARTITION_GUID (then j773g-winupdate.cmd edits that installed
rem Windows' SOFTWARE and SYSTEM hives, and nothing else).
rem
rem Ways this could fail, written before the script, and what it does:
rem   - a driver load or PnP query hangs: every external step runs under
rem     aurora-j773g-disks.exe run with a deadline and is logged as TIMEOUT;
rem   - AppleNvme never shows the internal SSD: no ESP, so the evidence stays in
rem     X:\NTASI\evidence, is printed on the console and the machine holds
rem     (no shutdown) for a photograph; COM1 still gets it if AppleSerial is up;
rem   - a second ESP-type volume also carries the tag, or the ESP does not match
rem     winpe.cfg's ESP_PARTITION_GUID: nothing is written to either;
rem   - Windows updates FAT metadata on volumes it mounts, and at boot WinPE
rem     mounts EFI partitions on its own (measured in QEMU): this image sets SAN
rem     policy OfflineAll, so every disk stays offline and read-only; the only
rem     disk this script brings online (in memory, no sector written) is the one
rem     holding an EFI partition whose raw FAT label is J773GESP. mountvol /N
rem     also runs before any storage driver loads (no automatic letters). The
rem     external disk (the user's macOS, and Windows later) stays offline here;
rem   - a wrong RTC makes WinVerifyTrust reject the catalogs: the clock is moved
rem     to the build date only when it reads before 2000-01-02 or after 2098;
rem   - the script ends and winpeshl reboots into a loop: it never returns; it
rem     shuts down (evidence persisted) or holds (evidence only on screen);
rem   - an optional driver step (steps\*.cmd: audio, nic, wifi, display, gpu)
rem     hangs, has a syntax error or crashes its cmd.exe: each one runs in a
rem     cmd.exe of its own under a deadline (aurora-j773g-disks.exe run stops its
rem     whole process tree), only after the evidence reached the ESP, and the ESP
rem     copy is refreshed before and after each step; its absence (no package,
rem     no device) is a verdict, never an error. A kernel crash inside a driver
rem     cannot be contained: the steps run last, the riskiest (gpu) at the end,
rem     and each step asks PnP whether its device exists before loading anything;
rem   - nobody reads the ESP during a proxy session: every STEP/SUM line, each
rem     step's result lines and the final summary also go to COM1 when
rem     AppleSerial is up (aura forwards it to the host's second CDC port);
rem   - a label, a tool line, a step result or the J773GSTEPS value carries cmd
rem     metacharacters: aurora-j773g-disks.exe replaces them in its output, a
rem     steps value outside [A-Za-z0-9:,] is refused before it is parsed, and
rem     results reach echo only through delayed expansion (:emit_var);
rem   - "mode COM1" refuses the port (r2: 70 of 70) although SERIALCOMM lists
rem     it: one mode query only, then aurora-j773g-disks com-probe records the
rem     open's and GetCommState's Win32 errors, and "echo > COM1" is tried
rem     anyway; COM1 carries the evidence (SERIAL=1) only if that echo, the
rem     same redirection every later line uses, went through;
rem   - fixed waits (r2: 45 of the 70 s of WinPE): the 15 s after AppleNvme is a
rem     poll (module loaded and an NVMe disk listed, at most 15 polls 1 s
rem     apart) and the 20 s before wpeutil only repeats a FAILED ESP dismount
rem     (at most 20 s): AppleNvme flushes on the dismount and on shutdown
rem     (SYNCHRONIZE_CACHE, SRB_FUNCTION_SHUTDOWN), so nothing else needs time;
rem   - what a step did is invisible in the samples taken before it (r2 h2: the
rem     0xC0000018 was only in setupapi): after the steps, a third device
rem     sample (pnp-2), the problem devices with their status (pnp-problem-2),
rem     the loaded modules (modules-2) and the USB topology (usb-tree-2).
rem
rem Steps and switches without rebuilding (J773GSTEPS): the kernel start options
rem (SystemStartOptions, from the BCD loadoptions element build-winpe.sh writes
rem as J773GSTEPS=AUTO padded with spaces to 128 characters) carry
rem J773GSTEPS=<word>[,<word>...]; a host rewrites it in place, in the RAM-disk
rem image the proxy appends or in a copy of the ESP's BCD, with
rem tools/j773g_winpe_steps.py. Words: auto (no override), default (every step,
rem all unarmed), none, audio[:2|3] (T8132BootPolicy; 3 = probe only),
rem nic, wifi, display, gpu[:0|3|4|6][p] (gpu:N arms the G16B probe with
rem AgxwG16StopAfter=N; gpu:Np also writes AgxwG16Flags=1, the probe's
rem ALLOW_POWER_WRITES; plain gpu loads it unarmed), nonvme (no AppleNvme, hence
rem no ESP), noesp (evidence on COM1 and screen only), end:shutdown|hold|reboot,
rem wu:off|wu:on (Windows Update off / back on in the installed Windows named by
rem winpe.cfg's WINDOWS_PARTITION_GUID; never with an armed install.cfg).
rem A key that names no step leaves the step set to winpe.cfg's WINPE_STEPS
rem (same words) or to the default: every step, unless the ESP holds an armed
rem install.cfg (then none).
setlocal EnableExtensions EnableDelayedExpansion

set "J7=%~dp0"
set "TOOL=%J7%aurora-j773g-disks.exe"
set "PKG=%J7%drivers"
set "RAM=X:\NTASI\evidence"
set "ESP_TAG=NTASI\J773G-ESP.TAG"
set "BUILD=unknown"
set "BUILD_DATE=20261210"
if exist "%J7%BUILD.txt" for /f "usebackq tokens=1,* delims==" %%A in ("%J7%BUILD.txt") do (
    if /i "%%A"=="build" set "BUILD=%%B"
    if /i "%%A"=="build_date" set "BUILD_DATE=%%B"
)
if not exist "%RAM%" mkdir "%RAM%"
set "LOG=%RAM%\winpe.log"
set "SUM=%RAM%\summary.txt"
type nul >"%SUM%"
set "SERIAL=0"
set "PERSISTED=0"
set "ESP="
set "ESP_VOL="
set "RUN="
set "END_ACTION="
set "INSTALL_RESULT=not-armed"
title AURORA_J773G_WINPE

call :emit "AURORA_J773G_WINPE_BEGIN build=!BUILD!"
call :sum build "!BUILD!"

rem ---------------------------------------------------------------- stage 0
rem No automatic drive letters for volumes that appear from now on (the
rem internal SSD appears only after AppleNvme loads).
set "RUN_CMD=mountvol.exe /N"
call :run 30 mountvol-noautomount
set "RUN_CMD=wpeinit.exe"
call :run 300 wpeinit
rem No "wpeutil UpdateBootInfo": looking for the RAM disk source it opens other
rem volumes (in the E2E run a second EFI partition's FSInfo sector changed).
"%TOOL%" clock >"%RAM%\clock.txt" 2>&1
"%TOOL%" clock-floor %BUILD_DATE% >>"%RAM%\clock.txt" 2>&1
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\clock.txt") do (
    if "%%A"=="CLOCK_UTC" call :sum clock_utc "%%B"
    if "%%A"=="CLOCK_RESULT" call :sum clock_result "%%B"
)
(
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v PEBootType
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v PEBootRamdiskSourceDrive
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v PEFirmwareType
    reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions
    reg.exe query HKLM\HARDWARE\DESCRIPTION\System\BIOS
    set
) >"%RAM%\boot.txt" 2>&1

rem ---------------------------------------------------------------- knobs
rem J773GSTEPS from the kernel start options (see the header). Only known words
rem do anything; every other word is reported and ignored.
set "STEP_NAMES=audio nic wifi display gpu"
set "STEP_DEADLINE_audio=300"
set "STEP_DEADLINE_nic=600"
set "STEP_DEADLINE_wifi=600"
set "STEP_DEADLINE_display=300"
set "STEP_DEADLINE_gpu=900"
for %%N in (%STEP_NAMES%) do (
    set "RUN_%%N=1"
    set "ARG_%%N="
)
set "STEPS_EXPLICIT=0"
set "STEPS_SOURCE=default"
set "STEPS_UNKNOWN="
set "SW_NONVME=0"
set "SW_NOESP=0"
set "SW_END="
set "SW_WU="
set "WU_DONE="
set "START_OPTIONS="
for /f "tokens=2,*" %%A in ('reg.exe query HKLM\SYSTEM\CurrentControlSet\Control /v SystemStartOptions 2^>nul ^| find.exe /i "SystemStartOptions"') do set "START_OPTIONS=%%B"
set "STEPS_KEY="
if defined START_OPTIONS (
    set "KEY_REST=!START_OPTIONS:*J773GSTEPS=!"
    if not "!KEY_REST!"=="!START_OPTIONS!" for /f "tokens=1 delims= " %%V in ("!KEY_REST:~1!") do set "STEPS_KEY=%%V"
)
rem Only [A-Za-z0-9:,] gets past here (the raw value stays in steps-key.txt).
if defined STEPS_KEY (
    >"%RAM%\steps-key.txt" echo(!STEPS_KEY!
    findstr.exe /r /x /c:"[0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz:,]*" "%RAM%\steps-key.txt" >nul 2>&1 || set "STEPS_KEY=REFUSED"
)
if "!STEPS_KEY!"=="REFUSED" (
    call :sum winpe_steps_key "refused"
) else if defined STEPS_KEY (
    call :sum winpe_steps_key "!STEPS_KEY!"
    call :steps_parse "!STEPS_KEY!" bcd
) else (
    call :sum winpe_steps_key "absent"
)

rem ---------------------------------------------------------------- stage 1
rem CPUs, HAL extension, ACPI devices, disks: before any Glass driver loads.
set "CPUS_REG=0"
for /f "usebackq delims=" %%K in (`reg.exe query HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor 2^>nul`) do set /a CPUS_REG+=1
call :sum cpus_env "%NUMBER_OF_PROCESSORS%"
call :sum cpus_registry "!CPUS_REG!"
reg.exe query HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor /s >"%RAM%\cpus.txt" 2>&1
reg.exe query HKLM\SYSTEM\CurrentControlSet\Control\OSExtensionDatabase /s >"%RAM%\osedb.txt" 2>&1
set "HALEXT_BOUND=0"
find.exe /i "HalExtAppleInterruptController.dll" "%RAM%\osedb.txt" >nul 2>&1 && set "HALEXT_BOUND=1"
call :sum halext_osedb_bound "!HALEXT_BOUND!"
"%TOOL%" modules >"%RAM%\modules-0.txt" 2>&1
set "HALEXT_LOADED=0"
"%TOOL%" module-loaded HalExtAppleInterruptController.dll >nul 2>&1 && set "HALEXT_LOADED=1"
call :sum halext_loaded "!HALEXT_LOADED!"
reg.exe query HKLM\HARDWARE\ACPI >"%RAM%\acpi-keys.txt" 2>&1
set "RUN_CMD=pnputil.exe /enum-devices /connected /drivers /services"
call :run 180 pnp-0
set "RUN_CMD=pnputil.exe /enum-devices /problem"
call :run 120 pnp-problem-0
set "DEV_NTAS8132=0"
set "DEV_APPL8900=0"
set "DEV_PNP0D10=0"
set "DEV_APPL0008=0"
find.exe /i "NTAS8132" "%RAM%\pnp-0.txt" >nul 2>&1 && set "DEV_NTAS8132=1"
find.exe /i "APPL8900" "%RAM%\pnp-0.txt" >nul 2>&1 && set "DEV_APPL8900=1"
find.exe /i "PNP0D10" "%RAM%\pnp-0.txt" >nul 2>&1 && set "DEV_PNP0D10=1"
find.exe /i "APPL0008" "%RAM%\pnp-0.txt" >nul 2>&1 && set "DEV_APPL0008=1"
call :sum dev_ntas8132 "!DEV_NTAS8132!"
call :sum dev_appl8900 "!DEV_APPL8900!"
call :sum dev_pnp0d10 "!DEV_PNP0D10!"
call :sum dev_appl0008 "!DEV_APPL0008!"
"%TOOL%" list none >"%RAM%\disks-0.txt" 2>&1

rem ---------------------------------------------------------------- stage 2
rem Trust the J773g test CA in this RAM WinPE only, so drvload accepts the
rem catalogs (testsigning lets the kernel load them; PnP wants the publisher).
set "CERTS_OK=1"
rem (public build: no AppleSerial, no AppleNvme and none of their test certificates)
call :sum certs_ok "!CERTS_OK!"

rem ---------------------------------------------------------------- stage 3
rem AppleSerial first: once COM1 exists every later line also goes out there.
set "SERIAL_RC=skipped"
set "COM1_MODE_RC=skipped"
set "COM1_OPEN_WIN32=skipped"
set "COM1_STATE_WIN32=skipped"
set "COM1_PROBE_RC=skipped"
set "COM1_WRITE_WIN32=skipped"
if "!DEV_APPL8900!"=="1" if exist "%PKG%\apple-serial\AppleSerial.inf" (
    set "RUN_CMD=drvload.exe %PKG%\apple-serial\AppleSerial.inf"
    call :run 180 drvload-serial
    set "SERIAL_RC=!RUN_RC!"
    call :com1_probe
    reg.exe query HKLM\HARDWARE\DEVICEMAP\SERIALCOMM >"%RAM%\serialcomm.txt" 2>&1
    if "!SERIAL!"=="1" (
        set "RUN_CMD=cmd.exe /c type %LOG% > COM1"
        call :run 30 com1-replay
    )
)
call :sum serial_drvload "!SERIAL_RC!"
call :sum com1_mode_rc "!COM1_MODE_RC!"
call :sum com1_open_win32 "!COM1_OPEN_WIN32!"
call :sum com1_state_win32 "!COM1_STATE_WIN32!"
call :sum com1_probe_rc "!COM1_PROBE_RC!"
call :sum com1_write_win32 "!COM1_WRITE_WIN32!"
call :sum com1 "!SERIAL!"

rem AppleNvme (standard package, AppleNvmeJ773g DEMAND) for ACPI\NTAS8132.
set "NVME_RC=skipped"
set "NVME_LOADED=0"
set "NVME_DISKS=0"
set "NVME_POLLS=0"
if "!SW_NONVME!"=="1" set "NVME_RC=skipped-nonvme"
if "!DEV_NTAS8132!"=="1" if not "!SW_NONVME!"=="1" if exist "%PKG%\apple-nvme\AppleNvme.inf" (
    set "RUN_CMD=drvload.exe %PKG%\apple-nvme\AppleNvme.inf"
    call :run 300 drvload-nvme
    set "NVME_RC=!RUN_RC!"
    set "RUN_CMD=pnputil.exe /scan-devices"
    call :run 120 scan-devices
    call :nvme_wait
)
call :sum nvme_drvload "!NVME_RC!"
call :sum nvme_loaded "!NVME_LOADED!"
call :sum nvme_wait_polls "!NVME_POLLS!"
"%TOOL%" modules >"%RAM%\modules-1.txt" 2>&1
reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleNvmeJ773g /s >"%RAM%\nvme-service.txt" 2>&1
reg.exe query HKLM\SYSTEM\CurrentControlSet\Services\AppleSerial /s >"%RAM%\serial-service.txt" 2>&1
"%TOOL%" list none >"%RAM%\disks-1.txt" 2>&1
for /f %%C in ('find.exe /c " bus=17 " ^< "%RAM%\disks-1.txt"') do set "NVME_DISKS=%%C"
call :sum nvme_disks "!NVME_DISKS!"
rem USB (the install phase needs the external disk on a front port): xHCI
rem driver, USB disks seen, and how many disks the SAN policy keeps offline.
set "USB_XHCI=0"
"%TOOL%" module-loaded USBXHCI.SYS >nul 2>&1 && set "USB_XHCI=1"
call :sum usb_xhci_loaded "!USB_XHCI!"
set "USB_DISKS=0"
for /f %%C in ('find.exe /c " bus=7 " ^< "%RAM%\disks-1.txt"') do set "USB_DISKS=%%C"
call :sum usb_disks "!USB_DISKS!"
set "OFFLINE_DISKS=0"
for /f %%C in ('find.exe /c " offline=1 " ^< "%RAM%\disks-1.txt"') do set "OFFLINE_DISKS=%%C"
call :sum disks_offline "!OFFLINE_DISKS!"
set "RUN_CMD=pnputil.exe /enum-devices /connected /drivers /services"
call :run 180 pnp-1
rem Who hangs below whom, from the PnP manager (no deduction from the IDs).
set "RUN_CMD=pnputil.exe /enum-devices /connected /ids /relations"
call :run 180 pnp-relations-1
call :usb_tree usb-tree ""
rem Keyboard and USB device classes in pnp-1 (class GUIDs: the same in every
rem locale; each device counts twice, its line and its matching driver's).
set "KBD_LINES=0"
for /f %%C in ('find.exe /c /i "{4d36e96b-e325-11ce-bfc1-08002be10318}" ^< "%RAM%\pnp-1.txt"') do set "KBD_LINES=%%C"
call :sum keyboard_class_lines "!KBD_LINES!"
set "USB_LINES=0"
for /f %%C in ('find.exe /c /i "{36fc9e60-c465-11cf-8056-444553540000}" ^< "%RAM%\pnp-1.txt"') do set "USB_LINES=%%C"
call :sum usb_class_lines "!USB_LINES!"
rem The same USB question from the PnP manager itself (no translated text): the
rem xHCI controllers Mu published, their root hubs, the devices behind them.
call :devices_sum xhci ACPI\PNP0D10
call :devices_sum usb_root_hub USB\ROOT_HUB
call :devices_sum usb_device USB\VID_
set "RUN_CMD=pnputil.exe /enum-devices /problem"
call :run 120 pnp-problem-1
set "RUN_CMD=driverquery.exe /v /fo list"
call :run 120 driverquery

rem ---------------------------------------------------------------- stage 4
rem The evidence target: exactly one ESP-type volume carrying the tag. Only EFI
rem partitions whose FAT label (read from the raw disk, without mounting) is
rem J773GESP are brought online and opened at all.
if "!SW_NOESP!"=="1" (
    call :sum esp_find "skipped-noesp"
    goto finish
)
"%TOOL%" find-file %ESP_TAG% esp J773GESP >"%RAM%\esp-find.txt" 2>&1
set "FIND_RC=!ERRORLEVEL!"
set "ESP_ID="
set "ESP_FS="
set "ESP_LETTER="
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\esp-find.txt") do (
    if "%%A"=="FOUND_VOLUME" set "ESP_VOL=%%B"
    if "%%A"=="FOUND_ID" set "ESP_ID=%%B"
    if "%%A"=="FOUND_FS" set "ESP_FS=%%B"
    if "%%A"=="FOUND_LETTER" set "ESP_LETTER=%%B"
)
call :sum esp_find "!FIND_RC!"
if not "!FIND_RC!"=="0" goto finish
call :sum esp_id "!ESP_ID!"
call :sum esp_fs "!ESP_FS!"
if /i not "!ESP_FS:~0,3!"=="FAT" (
    call :emit "AURORA_J773G_ESP_REFUSED file system !ESP_FS! is not FAT"
    goto finish
)
if /i not "!ESP_LETTER!"=="NONE" if not "!ESP_LETTER!"=="" set "ESP=!ESP_LETTER!\"
if "!ESP!"=="" call :mount_volume "!ESP_VOL!" ESP
if "!ESP!"=="" (
    call :emit "AURORA_J773G_ESP_REFUSED no drive letter could be assigned"
    goto finish
)
call :sum esp_root "!ESP!"
rem The disks again, now that the ESP's disk is online (and a few seconds later:
rem a USB disk that enumerated late shows here).
"%TOOL%" list none >"%RAM%\disks-2.txt" 2>&1
set "USB_DISKS_2=0"
for /f %%C in ('find.exe /c " bus=7 " ^< "%RAM%\disks-2.txt"') do set "USB_DISKS_2=%%C"
call :sum usb_disks_2 "!USB_DISKS_2!"
set "CFG_ESP_GUID="
set "CFG_STEPS="
set "CFG_WIN_GUID="
if exist "!ESP!NTASI\j773g\winpe.cfg" for /f "usebackq eol=# tokens=1,* delims==" %%A in ("!ESP!NTASI\j773g\winpe.cfg") do (
    if /i "%%A"=="END_ACTION" set "END_ACTION=%%B"
    if /i "%%A"=="ESP_PARTITION_GUID" set "CFG_ESP_GUID=%%B"
    if /i "%%A"=="WINPE_STEPS" set "CFG_STEPS=%%B"
    if /i "%%A"=="WINDOWS_PARTITION_GUID" set "CFG_WIN_GUID=%%B"
)
if defined CFG_ESP_GUID if /i not "!CFG_ESP_GUID!"=="!ESP_ID!" (
    call :emit "AURORA_J773G_ESP_REFUSED tagged ESP !ESP_ID! is not winpe.cfg ESP_PARTITION_GUID !CFG_ESP_GUID!"
    set "ESP="
    goto finish
)
rem WINPE_STEPS only from the ESP this run accepted.
if defined CFG_STEPS (
    >"%RAM%\steps-cfg.txt" echo(!CFG_STEPS!
    findstr.exe /r /x /c:"[0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz:,]*" "%RAM%\steps-cfg.txt" >nul 2>&1 || set "CFG_STEPS=REFUSED"
)
if "!CFG_STEPS!"=="REFUSED" (
    call :sum winpe_cfg_steps "refused"
) else if defined CFG_STEPS (
    call :sum winpe_cfg_steps "!CFG_STEPS!"
    if not "!STEPS_EXPLICIT!"=="1" call :steps_parse "!CFG_STEPS!" winpe.cfg
)
set "EVROOT=!ESP!NTASI\j773g\evidence"
if not exist "!EVROOT!" mkdir "!EVROOT!"
for /L %%N in (1,1,999) do (
    if not defined RUN (
        set "NUM=00%%N"
        set "NUM=!NUM:~-3!"
        if not exist "!EVROOT!\run-!NUM!\" set "RUN=run-!NUM!"
    )
)
if not defined RUN (
    call :emit "AURORA_J773G_ESP_REFUSED no free run directory"
    set "ESP="
    goto finish
)
call :sum run "!RUN!"
call :persist

rem ---------------------------------------------------------------- stage 5
rem Installer: only when the ESP holds an armed install.cfg (see INSTALL.md).
if exist "!ESP!NTASI\j773g\install.cfg" (
    call :emit "AURORA_J773G_INSTALL_ARMED cfg=!ESP!NTASI\j773g\install.cfg"
    call "%J7%j773g-install.cmd" "!ESP!NTASI\j773g\install.cfg" "!ESP_VOL!" "%RAM%\install"
    set "INSTALL_RC=!ERRORLEVEL!"
    set "INSTALL_RESULT=rc-!INSTALL_RC!"
    if exist "%RAM%\install\result.txt" for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\install\result.txt") do (
        if "%%A"=="INSTALL_RESULT" set "INSTALL_RESULT=%%B rc-!INSTALL_RC!"
    )
)

rem ---------------------------------------------------------------- stage 6
rem Windows Update in the installed Windows (wu:off|wu:on): after the evidence
rem reached the ESP, before the driver steps (a crash there must not leave it
rem half done), never with an armed installer (INSTALL.md 5.5).
if defined SW_WU call :winupdate

:finish
if defined SW_WU if not defined WU_DONE call :sum winupdate "skipped-no-esp"
call :steps_run
rem After the steps: what they left (the r2 samples were all taken before).
set "RUN_CMD=pnputil.exe /enum-devices /connected /drivers /services"
call :run 180 pnp-2
set "RUN_CMD=pnputil.exe /enum-devices /problem"
call :run 120 pnp-problem-2
"%TOOL%" modules >"%RAM%\modules-2.txt" 2>&1
call :usb_tree usb-tree-2 "_2"
call :sum install "!INSTALL_RESULT!"
call :copy_logs
if defined ESP if defined RUN call :persist
call :sum persisted "!PERSISTED!"
if defined ESP if defined RUN (
    (
        echo AURORA_J773G_WINPE_VERDICT=1
        echo evidence=\NTASI\j773g\evidence\!RUN!
        type "%SUM%"
    ) >"!ESP!NTASI\last-deploy.txt" 2>nul
    if exist "!ESP!NTASI\last-deploy.txt" (set "PERSISTED=1") else (set "PERSISTED=0")
)
if "!SERIAL!"=="1" (
    set "RUN_CMD=cmd.exe /c type %SUM% > COM1"
    call :run 30 com1-summary
)
call :emit "AURORA_J773G_WINPE_END persisted=!PERSISTED! install=!INSTALL_RESULT!"
echo.
type "%SUM%"
echo.
if defined SW_END set "END_ACTION=!SW_END!"
if "!END_ACTION!"=="" (
    if "!PERSISTED!"=="1" (set "END_ACTION=shutdown") else (set "END_ACTION=hold")
)
set "ESP_DISMOUNT_RC=none"
if defined ESP (
    set "RUN_CMD=fsutil.exe volume dismount !ESP:~0,2!"
    call :run 30 esp-dismount
    set "ESP_DISMOUNT_RC=!RUN_RC!"
)
if /i "!END_ACTION!"=="shutdown" (
    call :end_wait
    wpeutil.exe shutdown
)
if /i "!END_ACTION!"=="reboot" (
    call :end_wait
    wpeutil.exe reboot
)
title AURORA_J773G_HOLD
:hold
"%TOOL%" sleep 600000
goto hold

rem ================================================================ helpers

:run
rem %1 seconds, %2 step name, command line in RUN_CMD. Sets RUN_RC.
"%TOOL%" run %~1 "%RAM%\%~2.txt" !RUN_CMD! >"%RAM%\%~2.run" 2>&1
set "RUN_RC=!ERRORLEVEL!"
set "RUN_LINE="
for /f "usebackq delims=" %%L in ("%RAM%\%~2.run") do set "RUN_LINE=%%L"
call :emit "STEP %~2 rc=!RUN_RC! !RUN_LINE!"
exit /b !RUN_RC!

:emit
rem %1 a line this script wrote (quoted). Only delayed expansion reaches echo:
rem a & | < > in the text stays text.
set "EMIT_LINE=%~1"
goto emit_out
:emit_var
rem %1 the NAME of a variable holding a line from a file (a step's result):
rem never passed through CALL's second parse.
set "EMIT_LINE=!%~1!"
:emit_out
echo(!EMIT_LINE!
>>"%LOG%" echo(!EMIT_LINE!
if "!SERIAL!"=="1" >COM1 echo(!EMIT_LINE!
exit /b 0

:sum
set "SUM_LINE=%~1=%~2"
>>"%SUM%" echo(!SUM_LINE!
set "SUM_EMIT=SUM !SUM_LINE!"
call :emit_var SUM_EMIT
exit /b 0

:sum_var
rem %1 summary name, %2 the NAME of the variable holding its value: a value
rem read from a file never passes through CALL's second parse.
set "SUM_LINE=%~1=!%~2!"
>>"%SUM%" echo(!SUM_LINE!
set "SUM_EMIT=SUM !SUM_LINE!"
call :emit_var SUM_EMIT
exit /b 0

:devices_sum
rem %1 summary name, %2 PnP instance-ID prefix: present, started and problem
rem counts from aurora-j773g-disks.exe devices, kept in %RAM%\devices-%1.txt.
rem Under a deadline like every external step: the PnP manager it asks can be
rem held by a driver start hung in the kernel (a timed-out drvload-nvme).
"%TOOL%" run 60 "%RAM%\devices-%~1.txt" "%TOOL%" devices "%~2" >"%RAM%\devices-%~1.run" 2>&1
set "DS_FOUND=?"
set "DS_STARTED=?"
set "DS_PROBLEM=?"
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\devices-%~1.txt") do (
    if "%%A"=="DEVICES_FOUND" set "DS_FOUND=%%B"
    if "%%A"=="DEVICES_STARTED" set "DS_STARTED=%%B"
    if "%%A"=="DEVICES_PROBLEM" set "DS_PROBLEM=%%B"
)
call :sum %~1_devnodes "!DS_FOUND!"
call :sum %~1_started "!DS_STARTED!"
call :sum %~1_problem "!DS_PROBLEM!"
exit /b 0

:steps_parse
rem %1 a J773GSTEPS value, %2 where it came from. Switch words take effect at
rem once; when the value names steps (a step, default or none) they replace
rem the step set and STEPS_EXPLICIT becomes 1.
set "SP_KEY=%~1"
set "SP_NAMED=0"
for %%N in (%STEP_NAMES%) do (
    set "SP_RUN_%%N=0"
    set "SP_ARG_%%N="
)
for %%W in (!SP_KEY!) do call :steps_word "%%~W"
if "!SP_NAMED!"=="1" (
    set "STEPS_EXPLICIT=1"
    set "STEPS_SOURCE=%~2"
    for %%N in (%STEP_NAMES%) do (
        set "RUN_%%N=!SP_RUN_%%N!"
        set "ARG_%%N=!SP_ARG_%%N!"
    )
)
exit /b 0

:steps_word
set "WD_WORD=%~1"
set "WD_NAME=!WD_WORD!"
set "WD_ARG="
for /f "tokens=1,* delims=:" %%P in ("!WD_WORD!") do (
    set "WD_NAME=%%P"
    set "WD_ARG=%%Q"
)
if /i "!WD_NAME!"=="auto" exit /b 0
if /i "!WD_NAME!"=="none" (
    set "SP_NAMED=1"
    for %%N in (%STEP_NAMES%) do set "SP_RUN_%%N=0"
    exit /b 0
)
if /i "!WD_NAME!"=="default" (
    set "SP_NAMED=1"
    for %%N in (%STEP_NAMES%) do set "SP_RUN_%%N=1"
    exit /b 0
)
if /i "!WD_NAME!"=="nonvme" (
    set "SW_NONVME=1"
    exit /b 0
)
if /i "!WD_NAME!"=="noesp" (
    set "SW_NOESP=1"
    exit /b 0
)
set "WD_HIT="
if /i "!WD_NAME!"=="end" for %%E in (shutdown hold reboot) do if /i "!WD_ARG!"=="%%E" (
    set "SW_END=%%E"
    set "WD_HIT=1"
)
if /i "!WD_NAME!"=="wu" for %%E in (off on) do if /i "!WD_ARG!"=="%%E" (
    set "SW_WU=%%E"
    set "WD_HIT=1"
)
for %%N in (%STEP_NAMES%) do if /i "!WD_NAME!"=="%%N" (
    set "SP_NAMED=1"
    set "SP_RUN_%%N=1"
    set "SP_ARG_%%N=!WD_ARG!"
    set "WD_HIT=1"
)
if not defined WD_HIT set "STEPS_UNKNOWN=!STEPS_UNKNOWN! !WD_WORD!"
exit /b 0

:steps_run
rem Once, at the end: after the evidence reached the ESP (persisted again after
rem each step) and after an armed installer, which goes alone unless the key
rem named steps.
if defined STEPS_DONE exit /b 0
set "STEPS_DONE=1"
if not "!INSTALL_RESULT!"=="not-armed" if not "!STEPS_EXPLICIT!"=="1" (
    for %%N in (%STEP_NAMES%) do set "RUN_%%N=0"
    set "STEPS_SOURCE=installer-armed"
)
set "STEPS_LIST="
for %%N in (%STEP_NAMES%) do if "!RUN_%%N!"=="1" (
    if defined ARG_%%N (set "STEPS_LIST=!STEPS_LIST!,%%N:!ARG_%%N!") else (set "STEPS_LIST=!STEPS_LIST!,%%N")
)
if defined STEPS_LIST (set "STEPS_LIST=!STEPS_LIST:~1!") else (set "STEPS_LIST=none")
call :sum winpe_steps "!STEPS_LIST!"
call :sum winpe_steps_source "!STEPS_SOURCE!"
if defined STEPS_UNKNOWN call :sum winpe_steps_unknown "!STEPS_UNKNOWN:~1!"
for %%N in (%STEP_NAMES%) do if "!RUN_%%N!"=="1" call :step %%N
exit /b 0

:step
rem %1 step name: steps\%1.cmd in a cmd.exe of its own, under its deadline,
rem with PKG, RAM, TOOL, ESP and STEP_ARG in its environment; it writes only
rem %RAM%\%1. The ESP copy is refreshed once the BEGIN line is out (a kernel
rem crash inside the driver still leaves which step it was) and again after.
rem Its result.txt lines go to the log and COM1, its verdict to the summary.
set "STEP_ARG=!ARG_%~1!"
set "STEP_VERDICT=no_script"
if not exist "%J7%steps\%~1.cmd" goto step_done
if not exist "%RAM%\%~1" mkdir "%RAM%\%~1"
call :emit "AURORA_J773G_STEP_BEGIN %~1 arg=!STEP_ARG!"
if defined ESP if defined RUN call :persist
set "RUN_CMD=cmd.exe /d /c %J7%steps\%~1.cmd"
call :run !STEP_DEADLINE_%~1! step-%~1
set "STEP_RC=!RUN_RC!"
set "STEP_VERDICT=no_result"
if exist "%RAM%\%~1\result.txt" for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\%~1\result.txt") do (
    set "STEP_LINE=STEP_RESULT %~1 %%A=%%B"
    call :emit_var STEP_LINE
    if /i "%%A"=="verdict" set "STEP_VERDICT=%%B"
)
if "!STEP_RC!"=="124" set "STEP_VERDICT=timeout"
if defined ESP if defined RUN call :persist
:step_done
rem The verdict is a step's own word (absent, started, problem_N ...); any other
rem text is recorded as unreadable instead of being echoed through CALL.
>"%RAM%\%~1-verdict.txt" echo(!STEP_VERDICT!
findstr.exe /r /x /c:"[0123456789abcdefghijklmnopqrstuvwxyz_]*" "%RAM%\%~1-verdict.txt" >nul 2>&1 || set "STEP_VERDICT=unreadable"
call :sum step_%~1 "!STEP_VERDICT!"
set "STEP_ARG="
exit /b 0

:mount_volume
rem %1 volume GUID path, %2 variable that receives "X:\"
for %%L in (S T U V R Q P O N M L K J I H G) do (
    if not defined %~2 (
        vol %%L: >nul 2>&1
        if errorlevel 1 (
            mountvol.exe %%L:\ %~1 >>"%LOG%" 2>&1
            if not errorlevel 1 set "%~2=%%L:\"
        )
    )
)
exit /b 0

:copy_logs
for %%F in (setupapi.dev.log setupapi.app.log setupapi.offline.log) do (
    if exist "X:\Windows\INF\%%F" copy /y "X:\Windows\INF\%%F" "%RAM%\%%F" >nul 2>&1
)
if exist "X:\Windows\system32\wpeinit.log" copy /y "X:\Windows\system32\wpeinit.log" "%RAM%\wpeinit.log" >nul 2>&1
exit /b 0

:end_wait
rem Before wpeutil shutdown/reboot (r2 slept 20 s here). The evidence is safe
rem once the ESP dismount succeeded: the dismount flushes the volume
rem (AppleNvme turns SYNCHRONIZE_CACHE into an NVMe FLUSH) and the shutdown
rem flushes again (SRB_FUNCTION_SHUTDOWN). So only a FAILED dismount is
rem retried, 1 s apart, for at most 20 s; one that succeeded is never repeated
rem (opening the volume again would mount it again). Without an ESP and with
rem the evidence only on screen, 5 s for the screen.
if not defined ESP (
    if not "!PERSISTED!"=="1" "%TOOL%" sleep 5000
    exit /b 0
)
set "END_TRIES=1"
:end_wait_retry
if "!ESP_DISMOUNT_RC!"=="0" exit /b 0
if !END_TRIES! geq 20 exit /b 0
"%TOOL%" sleep 1000
set /a END_TRIES+=1
set "RUN_CMD=fsutil.exe volume dismount !ESP:~0,2!"
call :run 30 esp-dismount-!END_TRIES!
set "ESP_DISMOUNT_RC=!RUN_RC!"
goto end_wait_retry

:com1_probe
rem One mode query (what r2 asked five times); then aurora-j773g-disks com-probe
rem opens COM1 as cmd's redirection does and records the Win32 errors of the
rem open and of GetCommState, retried (3 times, 1 s apart) only while the port
rem does not exist yet (2, ERROR_FILE_NOT_FOUND); then "echo > COM1" is tried
rem whatever mode said. SERIAL=1 only if that echo went through: every later
rem line takes the same path. If it did not and the port opened, one write
rem through com-probe (cancelled after 2 s) says why (COM1_WRITE_WIN32).
set "RUN_CMD=cmd.exe /c mode COM1"
call :run 20 com1-mode
set "COM1_MODE_RC=!RUN_RC!"
set "COM1_TRIES=0"
:com1_probe_open
set /a COM1_TRIES+=1
set "RUN_CMD="%TOOL%" com-probe COM1"
call :run 15 com1-open
set "COM1_OPEN_WIN32=unknown"
set "COM1_STATE_WIN32=unknown"
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\com1-open.txt") do (
    if "%%A"=="COM_OPEN_WIN32" set "COM1_OPEN_WIN32=%%B"
    if "%%A"=="COM_STATE_WIN32" set "COM1_STATE_WIN32=%%B"
)
if "!COM1_OPEN_WIN32!"=="2" if !COM1_TRIES! lss 3 (
    "%TOOL%" sleep 1000
    goto com1_probe_open
)
set "RUN_CMD=cmd.exe /d /c echo AURORA_J773G_COM1_PROBE> COM1"
call :run 15 com1-probe
set "COM1_PROBE_RC=!RUN_RC!"
if "!COM1_PROBE_RC!"=="0" (
    set "SERIAL=1"
    set "COM1_WRITE_WIN32=not-needed"
    exit /b 0
)
set "COM1_WRITE_WIN32=no-open"
if not "!COM1_OPEN_WIN32!"=="0" exit /b 0
set "RUN_CMD="%TOOL%" com-probe COM1 write"
call :run 15 com1-write
set "COM1_WRITE_WIN32=unknown"
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\com1-write.txt") do (
    if "%%A"=="COM_WRITE_WIN32" set "COM1_WRITE_WIN32=%%B"
)
exit /b 0

:nvme_wait
rem After drvload AppleNvme and pnputil /scan-devices (r2 slept 15 s): poll,
rem 1 s apart, at most 15 times, until AppleNvme.sys is loaded and the disk
rem census lists an NVMe disk (bus 17). NVME_POLLS says how many it took.
set "NVME_POLLS=0"
:nvme_wait_next
set /a NVME_POLLS+=1
"%TOOL%" module-loaded AppleNvme.sys >nul 2>&1 && set "NVME_LOADED=1"
if not "!NVME_LOADED!"=="1" goto nvme_wait_sleep
"%TOOL%" list none >"%RAM%\disks-nvme-poll.txt" 2>&1
set "NVME_POLL_CNT=0"
for /f %%C in ('find.exe /c " bus=17 " ^< "%RAM%\disks-nvme-poll.txt"') do set "NVME_POLL_CNT=%%C"
if not "!NVME_POLL_CNT!"=="0" exit /b 0
:nvme_wait_sleep
if !NVME_POLLS! geq 15 exit /b 0
"%TOOL%" sleep 1000
goto nvme_wait_next

:usb_tree
rem %1 evidence name, %2 summary suffix: aurora-j773g-disks usb-tree under a
rem deadline (it asks every hub driver), its exit code and, from its closing
rem "J773G_USB end" line, the front hub (XHC2 GL3590, USB 2 part) count and
rem how many devices hang below the front hub.
set "RUN_CMD="%TOOL%" usb-tree"
call :run 60 %~1
set "UT_HUBS=?"
set "UT_CHILDREN=?"
if exist "%RAM%\%~1.txt" for /f "usebackq tokens=1,2,8,10 delims== " %%a in ("%RAM%\%~1.txt") do (
    if "%%a %%b"=="J773G_USB end" (
        set "UT_HUBS=%%c"
        set "UT_CHILDREN=%%d"
    )
)
call :sum usb_tree_rc%~2 "!RUN_RC!"
call :sum_var usb_front_hubs%~2 UT_HUBS
call :sum_var usb_front_children%~2 UT_CHILDREN
exit /b 0

:winupdate
rem wu:off|wu:on: j773g-winupdate.cmd on the installed Windows that winpe.cfg's
rem WINDOWS_PARTITION_GUID names (USB, Basic Data, with a Windows directory:
rem the script refuses anything else). The GUID first passes
rem aurora-j773g-disks (delayed expansion: cmd never parses it); only the
rem tool's own spelling of it (hex digits and dashes) reaches the child cmd.
set "WU_DONE=1"
if not "!INSTALL_RESULT!"=="not-armed" (
    call :sum winupdate "skipped-installer"
    exit /b 0
)
if not defined CFG_WIN_GUID (
    call :sum winupdate "refused-no-windows-partition-guid"
    exit /b 0
)
"%TOOL%" resolve !CFG_WIN_GUID! basic >"%RAM%\winupdate-guid.txt" 2>&1
set "WU_RC=!ERRORLEVEL!"
set "WU_GUID="
for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\winupdate-guid.txt") do if "%%A"=="RESOLVE_GUID" set "WU_GUID=%%B"
if "!WU_RC!"=="2" set "WU_GUID="
if not defined WU_GUID (
    call :sum winupdate "refused-bad-guid"
    exit /b 0
)
call :emit "AURORA_J773G_WINUPDATE_BEGIN mode=!SW_WU! partition=!WU_GUID!"
if defined ESP if defined RUN call :persist
set "RUN_CMD=cmd.exe /d /c %J7%j773g-winupdate.cmd !SW_WU! !WU_GUID! %RAM%\winupdate"
call :run 600 winupdate
set "WU_RESULT=no_result"
if exist "%RAM%\winupdate\result.txt" for /f "usebackq tokens=1,* delims==" %%A in ("%RAM%\winupdate\result.txt") do (
    if "%%A"=="WINUPDATE_RESULT" set "WU_RESULT=%%B"
)
if "!RUN_RC!"=="124" set "WU_RESULT=timeout"
rem A line read from a file reaches the summary and the log by variable name
rem only (never through CALL's second parse).
call :sum_var winupdate WU_RESULT
set "WU_LINE=AURORA_J773G_WINUPDATE_END mode=!SW_WU! result=!WU_RESULT! rc=!RUN_RC!"
call :emit_var WU_LINE
if defined ESP if defined RUN call :persist
exit /b 0

:persist
if not defined ESP exit /b 1
if not defined RUN exit /b 1
rem setupapi.dev.log says what drvload did: copied before every refresh.
call :copy_logs
set "RUN_CMD=xcopy.exe %RAM% !EVROOT!\!RUN!\ /E /I /Y /Q"
call :run 300 persist
if exist "!EVROOT!\!RUN!\summary.txt" (set "PERSISTED=1") else (set "PERSISTED=0")
exit /b 0
