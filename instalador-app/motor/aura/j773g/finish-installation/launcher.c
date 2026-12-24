// Finish Installation launcher for the J773g stub's paired recoveryOS (1TR).
// recoveryOS has no /usr/bin/open; start Terminal with the kit's .command file
// and stay alive while it runs, so Recovery sees a normal app session.
#include <libgen.h>
#include <limits.h>
#include <mach-o/dyld.h>
#include <spawn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;

int main(void) {
    char exe[PATH_MAX];
    uint32_t size = sizeof(exe);
    if (_NSGetExecutablePath(exe, &size) != 0) return 1;
    char real[PATH_MAX];
    if (!realpath(exe, real)) return 1;
    char script[PATH_MAX];
    snprintf(script, sizeof(script), "%s/../Resources/step2.command", dirname(real));
    const char *terminals[] = {
        "/System/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal",
        "/Applications/Utilities/Terminal.app/Contents/MacOS/Terminal",
        NULL,
    };
    for (int i = 0; terminals[i]; i++) {
        if (access(terminals[i], X_OK) != 0) continue;
        char *args[] = {(char *)terminals[i], script, NULL};
        pid_t pid;
        if (posix_spawn(&pid, terminals[i], NULL, NULL, args, environ) == 0) {
            int status;
            waitpid(pid, &status, 0);
            return 0;
        }
    }
    char *args[] = {"/bin/bash", script, NULL};
    execv("/bin/bash", args);
    return 1;
}
