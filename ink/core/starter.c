/* starter.c: starts Ink, and starts it again when it crashed. The apps live on and join the new one.
 *   starter PROGRAM [ARGUMENT ...]     (FOLDER of sim.c, in the tests)
 * It ends with what Ink meant to say to own-init: 0 stopped, 10 stock Kindle, 11 restart, 12 off, 14 Inkwell's Home. Everything else is a crash:
 * five of them in a row, each less than 30 s after its start, and it gives up with 13, "hand back to the Kindle's own system".
 * If a program `begin` lies beside PROGRAM, it runs once, beside Ink: it starts what is not an app (the login of a Wi-Fi).
 * The steady clock, because the wall clock is set anew soon after a start. */
#include <dirent.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { CRASHES = 5, QUICK = 30 };
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
/* An app gives its memory a name only for a moment. If it was killed just then, the name is still there. */
static void clean(void) {
    DIR *d = opendir("/dev/shm");
    for (struct dirent *e; d && (e = readdir(d));) if (!strncmp(e->d_name, "ink-", 4) && kill(atoi(e->d_name + 4), 0)) {
        char path[300];
        snprintf(path, sizeof path, "/dev/shm/%s", e->d_name), unlink(path);
    }
    if (d) closedir(d);
}
static void begin(const char *program, const sigset_t *mask) {
    char path[300];
    const char *slash = strrchr(program, '/');
    if (!slash || snprintf(path, sizeof path, "%.*s/begin", (int)(slash - program), program) >= (int)sizeof path || access(path, X_OK) || fork()) return;
    setsid(), sigprocmask(SIG_SETMASK, mask, 0), execl(path, path, (char *)0), _exit(127);
}
static void nothing(int sig) { (void)sig; } /* without a handler the Mac throws SIGCHLD away */
int main(int argc, char **argv) {
    char *with[16] = {0};
    sigset_t mine, before;
    if (argc < 2 || argc > 14) { fprintf(stderr, "usage: starter PROGRAM [ARGUMENT ...]\n"); return 2; }
    for (int i = 1; i < argc; i++) with[i - 1] = argv[i];
    sigemptyset(&mine), sigaddset(&mine, SIGCHLD), sigaddset(&mine, SIGTERM), sigaddset(&mine, SIGINT), sigaddset(&mine, SIGHUP);
    sigprocmask(SIG_BLOCK, &mine, &before);
    signal(SIGCHLD, nothing);
    begin(with[0], &before);
    for (int crashes = 0;;) {
        double t0 = now();
        int status = 0, sig = 0, stop = 0;
        clean();
        pid_t p = fork(), got = 0;
        if (!p) { sigprocmask(SIG_SETMASK, &before, 0), execv(with[0], with), _exit(127); }
        while (p > 0 && got != p) {
            sigwait(&mine, &sig);
            if (sig != SIGCHLD) stop = 1, kill(p, SIGTERM); /* somebody ends the system: Ink goes, too */
            while ((got = waitpid(-1, &status, WNOHANG)) > 0 && got != p) {}
        }
        int code = p > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
        if (stop) return 0;
        if (code == 0 || (code >= 10 && code <= 12) || code == 14) return code;
        crashes = now() - t0 < QUICK ? crashes + 1 : 1;
        fprintf(stderr, "starter: Ink ended with %d (signal %d) after %.0f s, the %d. time\n", code, p > 0 && WIFSIGNALED(status) ? WTERMSIG(status) : 0, now() - t0, crashes);
        if (crashes >= CRASHES) return 13;
        with[argc - 1] = "again";
        nanosleep(&(struct timespec){0, 200000000}, 0);
    }
}
