#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <cstdio>
#include <cwchar>
#include <cstdlib>
#include "AppleDisplayExtIoctl.h"
static APPLE_DISPEXT_STATUS st;
static DWORD WINAPI readStatus(void*){
 HANDLE h=CreateFileA(APPLE_DISPEXT_WIN32_DEVICE_NAME,GENERIC_READ|GENERIC_WRITE,
 FILE_SHARE_READ|FILE_SHARE_WRITE,nullptr,OPEN_EXISTING,0,nullptr);
 if(h==INVALID_HANDLE_VALUE)return GetLastError();
 DWORD n=0;
 BOOL ok=DeviceIoControl(h,IOCTL_APPLE_DISPEXT_GET_STATUS,nullptr,0,&st,sizeof(st),&n,nullptr);
 DWORD err=ok?0:GetLastError();
 CloseHandle(h);
 if(err)return err;
 return n==sizeof(st)&&st.Version==APPLE_DISPEXT_STATUS_VERSION?0:ERROR_INVALID_DATA;
}
static bool status(){
 static bool timeout=false;
 if(timeout)return false;
 HANDLE t=CreateThread(nullptr,0,readStatus,nullptr,0,nullptr);
 if(!t)return false;
 DWORD rc=1;
 if(WaitForSingleObject(t,2000)==WAIT_OBJECT_0)GetExitCodeThread(t,&rc);
 else timeout=true;
 CloseHandle(t);
 if(rc){printf("Error de lectura %lu espera=%d\n",rc,timeout);return false;}
 printf("HDMI estado=%u %ux%u %.3f Hz cambios=%u etapa=%u error=0x%08x\n",st.State,
 st.ActiveWidth,st.ActiveHeight,st.ActiveFps+st.ActiveFpsFrac/65536.,st.SwapCount,st.LastStep,(unsigned)st.LastError);
 return st.Board==1 && st.State==APPLE_DISPEXT_STATE_STREAMING && st.Hpd && !st.LastError;
}
int main(int argc,char** argv){
 setvbuf(stdout,nullptr,_IONBF,0);
 bool active=status();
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
 if(argc!=2||strcmp(argv[1],"--1080p")!=0)return active?0:10;
 if(!active){puts("Sin flujo HDMI. No se cambia el modo.");return 10;}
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
 if(!status()||old.dmPelsWidth!=st.ActiveWidth||old.dmPelsHeight!=st.ActiveHeight)return 11;
 const auto before=st;
 LONG r=change(test,0);printf("Prueba 1920x1080 60 Hz rc=%ld\n",r);
 if(r!=0)return 7;
 Sleep(3000);
 bool changed=status()&&st.ActiveWidth==1920&&st.ActiveHeight==1080&&st.ActiveFps>=59&&st.ActiveFps<=60;
 unsigned swaps=changed?st.SwapCount:0;
 Sleep(3000);
 bool frames=changed&&status()&&st.ActiveWidth==1920&&st.ActiveHeight==1080&&st.SwapCount!=swaps;
 r=change(old,0);printf("Restauracion rc=%ld\n",r);
 if(r!=0)ChangeDisplaySettingsExW(name,nullptr,nullptr,0,nullptr);
 Sleep(2000);
 bool restored=status()&&st.ActiveWidth==before.ActiveWidth&&st.ActiveHeight==before.ActiveHeight&&st.ActiveFps==before.ActiveFps&&st.ActiveFpsFrac==before.ActiveFpsFrac;
 printf("1080p=%d fotogramas=%d restaurado=%d\n",changed,frames,restored);
 return !restored||r?8:!changed?9:!frames?12:0;
}
