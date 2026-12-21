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
#include <conio.h>
#include <cmath>
int main(){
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
 if(!active||matches!=1){puts("HDMI sin flujo activo o adaptador ambiguo. No se cambia la pantalla.");return 1;}
 auto name=chosen.DeviceName;
 DEVMODEW old{},list[256]{};
 old.dmSize=sizeof(old);
 if(!EnumDisplaySettingsW(name,ENUM_CURRENT_SETTINGS,&old))return 2;
 unsigned n=0;
 for(DWORD i=0;n<256;i++){
  DEVMODEW m{};m.dmSize=sizeof(m);
  if(!EnumDisplaySettingsW(name,i,&m))break;
  if(m.dmBitsPerPel!=32||(m.dmDisplayFlags&DM_INTERLACED))continue;
  bool ok=false;
  for(unsigned j=0;j<st.TimingModeCount&&j<APPLE_DISPEXT_MAX_MODES;j++){
   auto t=st.Modes[j];
   if(t.Valid&&t.Width==m.dmPelsWidth&&t.Height==m.dmPelsHeight&&
      fabs(t.FpsInt+t.FpsFrac/65536.-m.dmDisplayFrequency)<1.)ok=true;
  }
  for(unsigned j=0;j<n;j++)if(list[j].dmPelsWidth==m.dmPelsWidth&&list[j].dmPelsHeight==m.dmPelsHeight&&list[j].dmDisplayFrequency==m.dmDisplayFrequency)ok=false;
  if(!ok)continue;
  m.dmFields=DM_PELSWIDTH|DM_PELSHEIGHT|DM_BITSPERPEL|DM_DISPLAYFREQUENCY;
  if(ChangeDisplaySettingsExW(name,&m,nullptr,CDS_TEST,nullptr)!=0)continue;
  list[n++]=m;
  printf("%3u   %4lu x %4lu    %3lu Hz\n",n,m.dmPelsWidth,m.dmPelsHeight,m.dmDisplayFrequency);
 }
 if(!n){puts("Sin modos compatibles.");return 3;}
 printf("Seleccion (0 para salir): ");
 char b[32]; if(!fgets(b,sizeof b,stdin))return 0;
 unsigned k=strtoul(b,nullptr,10);
 if(k<1||k>n)return 0;
 auto m=list[k-1];
 auto change=[&](DEVMODEW& v,DWORD f){return ChangeDisplaySettingsExW(name,&v,nullptr,f,nullptr);};
 auto same=[](const DEVMODEW& v){return st.ActiveWidth==v.dmPelsWidth&&st.ActiveHeight==v.dmPelsHeight&&
    fabs(st.ActiveFps+st.ActiveFpsFrac/65536.-v.dmDisplayFrequency)<1.;};
 if(change(old,CDS_TEST)||!status()||!same(old)){puts("El escritorio y la salida no coinciden.");return 4;}
 if(change(m,0)){puts("Windows rechazo el modo.");return 5;}
 Sleep(1800);
 if(status()&&same(m)){
  puts("Pulsa S en 12 segundos para conservar el modo durante esta sesion. Otra tecla restaura.");
  for(int i=0;i<120;i++){
   if(_kbhit()){int c=_getch();if((c=='s'||c=='S')&&status()&&same(m))return 0;break;}
   Sleep(100);
  }
 }
 if(change(old,0))ChangeDisplaySettingsExW(name,nullptr,nullptr,0,nullptr);
 Sleep(1800);
 if(!status()||!same(old)){puts("No se pudo confirmar la restauracion.");return 6;}
 puts("Modo anterior restaurado.");
 return 0;
}
