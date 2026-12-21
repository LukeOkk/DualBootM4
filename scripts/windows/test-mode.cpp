#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>
static void status(){
 STARTUPINFOW si{};si.cb=sizeof(si);
 PROCESS_INFORMATION pi{};
 wchar_t cmd[]=L".\\dispext_ctl.exe status";
 if(CreateProcessW(nullptr,cmd,nullptr,nullptr,TRUE,0,nullptr,nullptr,&si,&pi)){
  WaitForSingleObject(pi.hProcess,2000);
  CloseHandle(pi.hThread);CloseHandle(pi.hProcess);
 }
}
int main(){
 setvbuf(stdout,nullptr,_IONBF,0);
 DISPLAY_DEVICEW d{}, chosen{};
 unsigned matches=0;
 for(DWORD i=0;;i++){
  d={}; d.cb=sizeof(d);
  if(!EnumDisplayDevicesW(nullptr,i,&d,0))break;
  printf("%ls %ls %ls flags=%lx\n",d.DeviceName,d.DeviceString,d.DeviceID,d.StateFlags);
  if((d.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP) &&
      (!_wcsicmp(d.DeviceID,L"ROOT\\AppleDisplayExtIdd") ||
       !_wcsicmp(d.DeviceID,L"ROOT\\DISPLAY\\0000"))){
   chosen=d;matches++;
  }
 }
 if(matches!=1){puts("No se identifica una unica salida IDD activa.");return 2;}
 auto name=chosen.DeviceName;
 DEVMODEW old{},test{};
 old.dmSize=sizeof(old);
 if(!EnumDisplaySettingsW(name,ENUM_CURRENT_SETTINGS,&old))return 3;
 printf("Original %ls %lux%lu %lu Hz\n",name,old.dmPelsWidth,old.dmPelsHeight,old.dmDisplayFrequency);
 if(old.dmPelsWidth==1920 && old.dmPelsHeight==1080)return 4;
 test.dmSize=sizeof(test);
 for(DWORD i=0;;i++){
  if(!EnumDisplaySettingsW(name,i,&test))return 5;
  if(test.dmBitsPerPel==32 && test.dmPelsWidth==1920 && test.dmPelsHeight==1080 &&
     test.dmDisplayFrequency==60)break;
 }
 test.dmFields=DM_PELSWIDTH|DM_PELSHEIGHT|DM_DISPLAYFREQUENCY|DM_BITSPERPEL;
 auto change=[&](DEVMODEW& m,DWORD f){return ChangeDisplaySettingsExW(name,&m,nullptr,f,nullptr);};
 if(change(test,CDS_TEST)!=0||change(old,CDS_TEST)!=0)return 6;
 status();
 LONG r=change(test,0);printf("Prueba 1920x1080 60 Hz rc=%ld\n",r);
 if(r!=0)return 7;
 Sleep(3000);status();Sleep(5000);
 r=change(old,0);printf("Restauracion rc=%ld\n",r);
 if(r!=0)ChangeDisplaySettingsExW(name,nullptr,nullptr,0,nullptr);
 Sleep(2000);status();return r?8:0;
}
