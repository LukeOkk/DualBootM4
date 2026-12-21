#define _WIN32_WINNT 0x0A00
#include <windows.h>
#include <cstdio>
#include <set>
#include <tuple>
int main(){
 auto out=fopen("hdmi.txt","w"); if(!out)return 1;
 DISPLAY_DEVICEW d={};d.cb=sizeof(d);
 for(DWORD j=0;EnumDisplayDevicesW(nullptr,j,&d,0);++j){
 fprintf(out,"%ls %ls flags=%lx\n",d.DeviceName,d.DeviceString,d.StateFlags);
 DEVMODEW dm={};dm.dmSize=sizeof(dm);
 std::set<std::tuple<DWORD,DWORD,DWORD>> modes;
 for(DWORD i=0; EnumDisplaySettingsW(d.DeviceName,i,&dm);i++)
  if(dm.dmBitsPerPel==32)modes.emplace(dm.dmPelsWidth,dm.dmPelsHeight,dm.dmDisplayFrequency);
 for(auto [w,h,hz]:modes)fprintf(out,"Windows %lux%lu %lu Hz\n",w,h,hz);
 if(EnumDisplaySettingsW(d.DeviceName,ENUM_CURRENT_SETTINGS,&dm))
 fprintf(out,"current %lux%lu %lu Hz\n",dm.dmPelsWidth,dm.dmPelsHeight,dm.dmDisplayFrequency);
 }
 UINT32 n=32,m=96; DISPLAYCONFIG_PATH_INFO paths[32];DISPLAYCONFIG_MODE_INFO modeset[96];
 LONG err=QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS,&n,paths,&m,modeset,nullptr);
 fprintf(out,"QueryDisplayConfig=%ld\n",err);
 if(!err)for(UINT32 i=0;i<n;i++){
 auto t=paths[i].targetInfo;
 fprintf(out,"target=%u output=%d refresh=%u/%u\n",t.id,t.outputTechnology,t.refreshRate.Numerator,t.refreshRate.Denominator);
 struct {DISPLAYCONFIG_DEVICE_INFO_HEADER header;UINT32 flags,encoding,bpc;} c={};
 c.header={(DISPLAYCONFIG_DEVICE_INFO_TYPE)9,sizeof(c),t.adapterId,t.id};
 err=DisplayConfigGetDeviceInfo(&c.header);
 fprintf(out,"AdvancedColor error=%ld flags=0x%x encoding=%u bits=%u\n",err,c.flags,c.encoding,c.bpc);
 }
 return fclose(out);
}
