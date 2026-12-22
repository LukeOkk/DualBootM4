// acaparar: reserva y toca N MiB durante S segundos, para simular presión de memoria. Uso: acaparar MiB segundos
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    size_t mb = argc > 1 ? (size_t)atoi(argv[1]) : 1024; int s = argc > 2 ? atoi(argv[2]) : 60; size_t ok = 0;
    for (size_t i = 0; i < mb / 64; i++) { unsigned char *p = VirtualAlloc(NULL, 64u << 20, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE); if (!p) break;
        for (size_t o = 0; o < (64u << 20); o += 4096) p[o] = (unsigned char)(o >> 12 | 1); ok += 64; }
    printf("acaparados %zu MiB\n", ok); fflush(stdout);
    for (int t = 0; t < s; t++) Sleep(1000);
    return 0;
}
