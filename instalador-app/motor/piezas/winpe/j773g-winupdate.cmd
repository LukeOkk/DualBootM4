@echo off
rem SPDX-License-Identifier: MIT
rem J773g: Windows Update off, or back on, in the INSTALLED Windows (the one on
rem the external disk), offline from WinPE, before that Windows boots with a
rem network. j773g-winpe.cmd runs it for J773GSTEPS wu:off|wu:on when the
rem project ESP's winpe.cfg names WINDOWS_PARTITION_GUID (INSTALL.md 5.5).
rem
rem   j773g-winupdate.cmd off|on WINDOWS_PARTITION_GUID OUTDIR
rem
rem "off" sets, in that Windows' own registry (its SOFTWARE and SYSTEM hives):
rem   SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate
rem     DoNotConnectToWindowsUpdateInternetLocations=1  no Microsoft Update fallback
rem     DisableWindowsUpdateAccess=1, SetDisableUXWUAccess=1  no "check for updates"
rem     ExcludeWUDriversInQualityUpdate=1               no drivers from Windows Update
rem     WUServer=WUStatusServer=http://127.0.0.1:9      an update server that is not there
rem   ...\WindowsUpdate\AU  NoAutoUpdate=1, UseWUServer=1
rem   SOFTWARE\Microsoft\Windows\CurrentVersion\DriverSearching  SearchOrderConfig=0
rem   SYSTEM\<each control set Select names>\Services\wuauserv, UsoSvc and
rem     WaaSMedicSvc: Start=4 (disabled)
rem Before the first change it records every one of those values as it was (or
rem that it was absent, and whether the two policy keys and SOFTWARE\Aurora
rem existed) in SOFTWARE\Aurora\J773gWindowsUpdate of that same Windows; a
rem second "off" keeps that record. "on" puts every value back from the record,
rem deletes the keys that did not exist, then the record. Nothing else on any
rem disk is written.
rem
rem Ways it could fail, written before the script, and the answer:
rem   - the GUID names the internal SSD, the project ESP, the external ESP or a
rem     partition without Windows: resolved by GPT unique GUID (never a disk
rem     number) as a Basic Data partition on a USB disk, the only bus Windows
rem     goes to on the J773g; then \Windows\System32\config\SOFTWARE and SYSTEM
rem     must exist there. Anything else: REFUSED_*, nothing written;
rem   - a hive does not load (that Windows hibernated, in use, damaged): refused
rem     before any write; a hive this script loaded is unloaded on every path;
rem   - the record is incomplete (an interrupted earlier run): no change is made
rem     before the record holds state=off, and an incomplete one is rebuilt;
rem   - a write fails half way: every value is read back; the record stays, so
rem     "on" can still put back what changed (FAILED_PARTIAL);
rem   - WaaSMedicSvc's key refuses the write (it guards itself; its ACL may
rem     hold offline too): reported as OFF_SOFT, not fatal: the policies alone
rem     stop scans and downloads (the update server points nowhere, no
rem     Microsoft Update fallback, no automatic updates);
rem   - "on" without a record (never turned off here): NO_RECORD, nothing
rem     changed (INSTALL.md 5.5 has the manual way back);
rem   - a value holding "!" or "%" would not survive the record: none of these
rem     values does in a Windows this project installed.
rem Exit: 0 done (OFF, OFF_SOFT, ON), 2 bad arguments, 3 refused (nothing
rem written), 4 failed after writing began (see result.txt and the record).
setlocal EnableExtensions EnableDelayedExpansion
set "MODE=%~1"
set "WGUID=%~2"
set "OUT=%~3"
set "J7=%~dp0"
set "TOOL=%J7%aurora-j773g-disks.exe"
if "%OUT%"=="" exit /b 2
if not exist "%OUT%" mkdir "%OUT%"
set "RES=%OUT%\result.txt"
set "LOG=%OUT%\winupdate.log"
type nul >"%RES%"
type nul >"%LOG%"
set "H_SW=HKLM\J773G_WU_SOFTWARE"
set "H_SYS=HKLM\J773G_WU_SYSTEM"
set "REC=!H_SW!\Aurora\J773gWindowsUpdate"
set "LOADED_SW=0"
set "LOADED_SYS=0"
set "FAILS="
set "SOFT="
set "MISSING="
>>"%RES%" echo mode=!MODE!
if /i not "!MODE!"=="off" if /i not "!MODE!"=="on" (
    call :result REFUSED_BAD_MODE 2
    exit /b 2
)

rem ------------------------------------------------------------- target
"%TOOL%" resolve !WGUID! basic >"%OUT%\resolve.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\resolve.txt" R_
if "!RC!"=="2" (
    call :result REFUSED_BAD_GUID 2
    exit /b 2
)
if not "!RC!"=="0" if not "!RC!"=="14" (
    call :result REFUSED_TARGET_!R_RESOLVE_RESULT! 3
    exit /b 3
)
>>"%RES%" echo partition=!R_RESOLVE_GUID!
>>"%RES%" echo disk=!R_RESOLVE_DISK! bus=!R_RESOLVE_BUS_NAME!
if /i not "!R_RESOLVE_BUS_NAME!"=="usb" (
    call :result REFUSED_TARGET_NOT_USB 3
    exit /b 3
)
"%TOOL%" online !R_RESOLVE_GUID! basic >"%OUT%\online.txt" 2>&1
set "RC=!ERRORLEVEL!"
call :readkv "%OUT%\online.txt" O_
if not "!RC!"=="0" (
    call :result REFUSED_ONLINE_!O_RESOLVE_RESULT! 3
    exit /b 3
)
if not "!O_RESOLVE_DISK!"=="!R_RESOLVE_DISK!" (
    call :result REFUSED_TARGET_CHANGED_DISK 3
    exit /b 3
)
set "WIN=!O_RESOLVE_LETTER!"
if /i "!WIN!"=="NONE" set "WIN="
if not defined WIN (
    call :result REFUSED_NO_LETTER 3
    exit /b 3
)
>>"%RES%" echo letter=!WIN! fs=!O_RESOLVE_FS!
if not exist "!WIN!\Windows\System32\config\SOFTWARE" (
    call :result REFUSED_NOT_WINDOWS 3
    exit /b 3
)
if not exist "!WIN!\Windows\System32\config\SYSTEM" (
    call :result REFUSED_NOT_WINDOWS 3
    exit /b 3
)
reg.exe load !H_SW! "!WIN!\Windows\System32\config\SOFTWARE" >>"%LOG%" 2>&1
if errorlevel 1 (
    call :result REFUSED_SOFTWARE_HIVE 3
    exit /b 3
)
set "LOADED_SW=1"
reg.exe load !H_SYS! "!WIN!\Windows\System32\config\SYSTEM" >>"%LOG%" 2>&1
if errorlevel 1 (
    call :unload
    call :result REFUSED_SYSTEM_HIVE 3
    exit /b 3
)
set "LOADED_SYS=1"
set "CSLIST="
for %%S in (Current Default LastKnownGood) do (
    set "SEL="
    for /f "tokens=3" %%V in ('reg.exe query !H_SYS!\Select /v %%S 2^>nul ^| find.exe /i "%%S"') do set /a SEL=%%V
    if defined SEL (
        set "SPAD=00!SEL!"
        set "CS=ControlSet!SPAD:~-3!"
        if not defined SEEN_!CS! (
            set "SEEN_!CS!=1"
            set "CSLIST=!CSLIST! !CS!"
        )
    )
)
if not defined CSLIST (
    call :unload
    call :result REFUSED_NO_CONTROL_SET 3
    exit /b 3
)
>>"%RES%" echo control_sets=!CSLIST:~1!
type nul >"%OUT%\before.txt"
type nul >"%OUT%\after.txt"
set "ACTION=show"
set "SHOW=%OUT%\before.txt"
call :items
if /i "!MODE!"=="on" goto mode_on

rem ------------------------------------------------------------- off
call :reg_get "!REC!" state
if /i "!RG_DATA!"=="off" (
    >>"%RES%" echo record=kept
) else (
    reg.exe delete "!REC!" /f >>"%LOG%" 2>&1
    call :key_record "SW\Aurora" "!H_SW!\Aurora"
    call :key_record "SW\Policies\Microsoft\Windows\WindowsUpdate" "!H_SW!\Policies\Microsoft\Windows\WindowsUpdate"
    call :key_record "SW\Policies\Microsoft\Windows\WindowsUpdate\AU" "!H_SW!\Policies\Microsoft\Windows\WindowsUpdate\AU"
    set "ACTION=record"
    call :items
    if defined FAILS (
        call :unload
        call :result FAILED_RECORD 4
        exit /b 4
    )
    reg.exe add "!REC!" /v state /t REG_SZ /d off /f >>"%LOG%" 2>&1
    call :reg_get "!REC!" state
    if /i not "!RG_DATA!"=="off" (
        call :unload
        call :result FAILED_RECORD 4
        exit /b 4
    )
    >>"%RES%" echo record=new
)
set "ACTION=apply"
call :items
set "ACTION=show"
set "SHOW=%OUT%\after.txt"
call :items
call :unload
if defined FAILS (
    call :result FAILED_PARTIAL 4
    exit /b 4
)
if defined SOFT (
    call :result OFF_SOFT 0
    exit /b 0
)
call :result OFF 0
exit /b 0

rem ------------------------------------------------------------- on
:mode_on
call :reg_get "!REC!" state
if /i not "!RG_DATA!"=="off" (
    call :unload
    call :result NO_RECORD 3
    exit /b 3
)
set "ACTION=restore"
call :items
call :key_restore "SW\Policies\Microsoft\Windows\WindowsUpdate\AU" "!H_SW!\Policies\Microsoft\Windows\WindowsUpdate\AU"
call :key_restore "SW\Policies\Microsoft\Windows\WindowsUpdate" "!H_SW!\Policies\Microsoft\Windows\WindowsUpdate"
if defined FAILS goto on_done
if defined MISSING goto on_done
call :reg_get "!REC!" "KEY/SW/Aurora"
set "AURORA_WAS=!RG_DATA!"
reg.exe delete "!REC!" /f >>"%LOG%" 2>&1
if /i "!AURORA_WAS!"=="absent" reg.exe delete "!H_SW!\Aurora" /f >>"%LOG%" 2>&1
reg.exe query "!REC!" >nul 2>&1 && set "FAILS=!FAILS! record"
:on_done
set "ACTION=show"
set "SHOW=%OUT%\after.txt"
call :items
call :unload
if defined MISSING >>"%RES%" echo missing=!MISSING:~1!
if defined FAILS (
    call :result FAILED_PARTIAL 4
    exit /b 4
)
if defined MISSING (
    call :result FAILED_PARTIAL 4
    exit /b 4
)
call :result ON 0
exit /b 0

rem ================================================================ helpers

:items
rem The managed values, in the order they are recorded, written and restored.
set "W=Policies\Microsoft\Windows\WindowsUpdate"
call :item SW "!W!" DoNotConnectToWindowsUpdateInternetLocations REG_DWORD 1 0
call :item SW "!W!" DisableWindowsUpdateAccess REG_DWORD 1 0
call :item SW "!W!" SetDisableUXWUAccess REG_DWORD 1 0
call :item SW "!W!" ExcludeWUDriversInQualityUpdate REG_DWORD 1 0
call :item SW "!W!" WUServer REG_SZ http://127.0.0.1:9 0
call :item SW "!W!" WUStatusServer REG_SZ http://127.0.0.1:9 0
call :item SW "!W!\AU" NoAutoUpdate REG_DWORD 1 0
call :item SW "!W!\AU" UseWUServer REG_DWORD 1 0
call :item SW "Microsoft\Windows\CurrentVersion\DriverSearching" SearchOrderConfig REG_DWORD 0 0
for %%C in (!CSLIST!) do (
    call :item SYS "%%C\Services\wuauserv" Start REG_DWORD 4 0
    call :item SYS "%%C\Services\UsoSvc" Start REG_DWORD 4 0
    call :item SYS "%%C\Services\WaaSMedicSvc" Start REG_DWORD 4 1
)
exit /b 0

:item
rem %1 SW|SYS, %2 key in that hive, %3 value, %4 type, %5 data when off,
rem %6 1 = a refused write is reported (SOFT), not a failure.
set "IK=!H_%~1!\%~2"
set "IN=%~1\%~2\%~3"
set "IN=!IN:\=/!"
rem A service that does not exist in a control set is left alone (reg add would
rem create a key Windows never had).
if "%~1"=="SYS" reg.exe query "!IK!" >nul 2>&1 || (
    if "!ACTION!"=="show" >>"!SHOW!" echo !IN!=nokey
    exit /b 0
)
if "!ACTION!"=="show" goto item_show
if "!ACTION!"=="record" goto item_record
if "!ACTION!"=="apply" goto item_apply
if "!ACTION!"=="restore" goto item_restore
exit /b 0
:item_show
call :reg_get "!IK!" %~3
>>"!SHOW!" echo !IN!=!RG_TYPE! !RG_DATA!
exit /b 0
:item_record
call :reg_get "!IK!" %~3
if "!RG_TYPE!"=="absent" (set "RV=absent") else (set "RV=!RG_TYPE! !RG_DATA!")
reg.exe add "!REC!" /v "!IN!" /t REG_SZ /d "!RV!" /f >>"%LOG%" 2>&1 || set "FAILS=!FAILS! record:!IN!"
exit /b 0
:item_apply
reg.exe add "!IK!" /v %~3 /t %~4 /d "%~5" /f >>"%LOG%" 2>&1
call :reg_get "!IK!" %~3
call :same %~4 "%~5"
if "!OK!"=="1" exit /b 0
if "%~6"=="1" (set "SOFT=!SOFT! !IN!") else (set "FAILS=!FAILS! !IN!")
exit /b 0
:item_restore
call :reg_get "!REC!" "!IN!"
if "!RG_TYPE!"=="absent" (
    set "MISSING=!MISSING! !IN!"
    exit /b 0
)
set "OT="
set "OD="
for /f "tokens=1,*" %%T in ("!RG_DATA!") do (
    set "OT=%%T"
    set "OD=%%U"
)
if "!OT!"=="absent" (
    reg.exe delete "!IK!" /v %~3 /f >>"%LOG%" 2>&1
    reg.exe query "!IK!" /v %~3 >nul 2>&1 && set "FAILS=!FAILS! !IN!"
    exit /b 0
)
reg.exe add "!IK!" /v %~3 /t !OT! /d "!OD!" /f >>"%LOG%" 2>&1
call :reg_get "!IK!" %~3
call :same !OT! "!OD!"
if "!OK!"=="1" exit /b 0
if "%~6"=="1" (set "SOFT=!SOFT! !IN!") else (set "FAILS=!FAILS! !IN!")
exit /b 0

:key_record
rem %1 record name of a key, %2 the key: present or absent before the change.
set "KN=KEY/%~1"
set "KN=!KN:\=/!"
set "KV=absent"
reg.exe query "%~2" >nul 2>&1 && set "KV=present"
reg.exe add "!REC!" /v "!KN!" /t REG_SZ /d !KV! /f >>"%LOG%" 2>&1 || set "FAILS=!FAILS! record:!KN!"
exit /b 0

:key_restore
rem A policy key that did not exist before "off" is deleted again.
set "KN=KEY/%~1"
set "KN=!KN:\=/!"
call :reg_get "!REC!" "!KN!"
if /i not "!RG_DATA!"=="absent" exit /b 0
reg.exe delete "%~2" /f >>"%LOG%" 2>&1
reg.exe query "%~2" >nul 2>&1 && set "FAILS=!FAILS! !KN!"
exit /b 0

:reg_get
rem %1 key, %2 value: RG_TYPE (absent when there is none) and RG_DATA.
set "RG_TYPE=absent"
set "RG_DATA="
for /f "tokens=1,2,*" %%A in ('reg.exe query "%~1" /v "%~2" 2^>nul') do (
    if /i "%%A"=="%~2" (
        set "RG_TYPE=%%B"
        set "RG_DATA=%%C"
    )
)
exit /b 0

:same
rem %1 type, %2 data: OK=1 when RG_TYPE/RG_DATA hold exactly that.
set "OK=0"
set "SA=a"
set "SB=b"
if /i not "!RG_TYPE!"=="%~1" exit /b 0
if /i "%~1"=="REG_DWORD" (
    set /a "SA=!RG_DATA!" >nul 2>&1
    set /a "SB=%~2" >nul 2>&1
    if "!SA!"=="!SB!" set "OK=1"
    exit /b 0
)
if "!RG_DATA!"=="%~2" set "OK=1"
exit /b 0

:unload
rem Both hives, on every path; then the volume is dismounted (flushed).
if "!LOADED_SYS!"=="1" (
    reg.exe unload !H_SYS! >>"%LOG%" 2>&1 || set "FAILS=!FAILS! unload:SYSTEM"
    set "LOADED_SYS=0"
)
if "!LOADED_SW!"=="1" (
    reg.exe unload !H_SW! >>"%LOG%" 2>&1 || set "FAILS=!FAILS! unload:SOFTWARE"
    set "LOADED_SW=0"
)
if defined WIN fsutil.exe volume dismount !WIN! >>"%LOG%" 2>&1
exit /b 0

:readkv
rem %1 file, %2 prefix: every KEY=VALUE line becomes <prefix>KEY
for /f "usebackq tokens=1,* delims==" %%A in ("%~1") do (
    set "K=%%A"
    if "!K: =!"=="!K!" set "%~2%%A=%%B"
)
exit /b 0

:result
rem %1 result word, %2 exit code.
if defined FAILS >>"%RES%" echo failed=!FAILS:~1!
if defined SOFT >>"%RES%" echo soft=!SOFT:~1!
>>"%RES%" echo rc=%~2
>>"%RES%" echo WINUPDATE_RESULT=%~1
exit /b 0
