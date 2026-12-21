// Captura OutputDebugString (protocolo DBWIN) mientras ejecuta un programa hijo.
#include <windows.h>
#include <stdio.h>
int main(int argc, char **argv) {
    if (argc < 2) { puts("uso: dbgcap prog [args]"); return 1; }
    HANDLE ready = CreateEventA(NULL, FALSE, FALSE, "DBWIN_BUFFER_READY");
    HANDLE data = CreateEventA(NULL, FALSE, FALSE, "DBWIN_DATA_READY");
    HANDLE map = CreateFileMappingA(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, 4096, "DBWIN_BUFFER");
    if (!ready || !data || !map) { printf("sin DBWIN (%lu)\n", GetLastError()); return 1; }
    struct { DWORD pid; char s[4096 - sizeof(DWORD)]; } *buf = MapViewOfFile(map, FILE_MAP_READ, 0, 0, 4096);
    char cmd[2048] = ""; for (int i = 1; i < argc; i++) { strcat(cmd, argv[i]); strcat(cmd, " "); }
    STARTUPINFOA si = {sizeof si}; PROCESS_INFORMATION pi;
    SetEvent(ready);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) { printf("CreateProcess %lu\n", GetLastError()); return 1; }
    for (;;) {
        DWORD w = WaitForSingleObject(data, 200);
        if (w == WAIT_OBJECT_0) { if (buf->pid == pi.dwProcessId) printf("DBG: %s", buf->s); SetEvent(ready); }
        else if (WaitForSingleObject(pi.hProcess, 0) == WAIT_OBJECT_0) break;
    }
    DWORD ec = 0; GetExitCodeProcess(pi.hProcess, &ec); printf("\nhijo exit=%lu\n", ec); return 0;
}
