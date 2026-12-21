// pfgrow: amplía C:\pagefile.sys en caliente (NtCreatePagingFile), sin reinicio.
#include <windows.h>
#include <winternl.h>
#include <stdio.h>
#include <stdlib.h>
typedef NTSTATUS (NTAPI *PFN_NtCreatePagingFile)(PUNICODE_STRING, PLARGE_INTEGER, PLARGE_INTEGER, ULONG);
int main(int argc, char **argv) {
    long long mn = argc > 1 ? atoll(argv[1]) : 8192, mx = argc > 2 ? atoll(argv[2]) : 24576;
    HANDLE tok;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &tok)) { printf("OpenProcessToken err=%lu\n", GetLastError()); return 1; }
    TOKEN_PRIVILEGES tp = {1};
    LookupPrivilegeValueW(NULL, L"SeCreatePagefilePrivilege", &tp.Privileges[0].Luid);
    tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;
    AdjustTokenPrivileges(tok, FALSE, &tp, 0, NULL, NULL);
    printf("privilegio: err=%lu (0 = concedido)\n", GetLastError());
    PFN_NtCreatePagingFile f = (PFN_NtCreatePagingFile)GetProcAddress(GetModuleHandleW(L"ntdll.dll"), "NtCreatePagingFile");
    UNICODE_STRING name; RtlInitUnicodeString(&name, L"\\??\\C:\\pagefile.sys");
    LARGE_INTEGER a, b; a.QuadPart = mn << 20; b.QuadPart = mx << 20;
    NTSTATUS st = f(&name, &a, &b, 0);
    printf("NtCreatePagingFile(C:\\pagefile.sys, %lld MB, %lld MB) = 0x%08lx\n", mn, mx, (unsigned long)st);
    return st != 0;
}
