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
int main(){
 freopen("ensayo.txt","w",stdout);setvbuf(stdout,nullptr,_IONBF,0);
 if(status())return 0;
 if(st.State!=3)return 1;
 LONG rc=SetDisplayConfig(0,nullptr,0,nullptr,SDC_TOPOLOGY_EXTEND|SDC_APPLY);
 printf("Extend %ld\n",rc);
 Sleep(3000);status();
 DISPLAY_DEVICEW x{};x.cb=sizeof(x);
 for(int i=0;EnumDisplayDevicesW(nullptr,i,&x,0);i++)printf("%ls %ls %lx\n",x.DeviceName,x.DeviceID,x.StateFlags);
 return 0;
}
