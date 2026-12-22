/* engine.c: see engine.h */
#define _DARWIN_C_SOURCE
#include "engine.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <termios.h>
#include <unistd.h>

static void closed(int *fd) { if (*fd >= 0) close(*fd); *fd = -1; }

/* Its answers come through a terminal, not a pipe: into a pipe the C library writes only when 4 KB are full, or at the end. Its questions go through a pipe that
 * no other program holds, so it ends by itself when this app has gone, however that happened. */
int engine_start(engine *e) {
    int ask[2];
    struct termios t;
    if (e->child) return 1;
    int here = posix_openpt(O_RDWR | O_NOCTTY), there = -1;
    if (here < 0) return 0;
    fcntl(here, F_SETFD, FD_CLOEXEC);
    if (grantpt(here) || unlockpt(here) || (there = open(ptsname(here), O_RDWR | O_NOCTTY | O_CLOEXEC)) < 0 || tcgetattr(there, &t) || pipe(ask)) { close(here), closed(&there); return 0; }
    cfmakeraw(&t), tcsetattr(there, TCSANOW, &t);
    fcntl(ask[0], F_SETFD, FD_CLOEXEC), fcntl(ask[1], F_SETFD, FD_CLOEXEC);
    pid_t child = fork();
    if (!child) {
        int none = open("/dev/null", O_WRONLY);
        if (!chdir(e->dir) && dup2(ask[0], 0) == 0 && dup2(there, 1) == 1 && dup2(none, 2) == 2) execlp(e->program, e->program, "run", e->script, (char *)0);
        _exit(127);
    }
    close(ask[0]), close(there);
    if (child < 0) { close(ask[1]), close(here); return 0; }
    e->to = ask[1], e->from = here, e->child = child, e->n = e->asked = 0;
    return 1;
}
void engine_stop(engine *e) {
    if (!e->child) return;
    kill(e->child, SIGKILL), waitpid(e->child, 0, 0);
    closed(&e->to), closed(&e->from), e->child = e->asked = e->n = 0;
}
int engine_ask(engine *e, double now, const char *question) {
    char line[260];
    int n = snprintf(line, sizeof line, "%s\n", question);
    if (n >= 255 || !e->child || write(e->to, line, (size_t)n) != n) return 0;
    return e->asked = 1, e->since = now, 1;
}
int engine_answer(engine *e, char *out, int room) {
    for (;;) {
        char *end = memchr(e->line, '\n', (size_t)e->n);
        if (end) {
            int n = (int)(end - e->line);
            snprintf(out, (size_t)room, "%.*s", n, e->line);
            memmove(e->line, end + 1, (size_t)(e->n -= n + 1)), e->asked = 0;
            return 1;
        }
        struct pollfd p = {e->from, POLLIN, 0};
        if (!e->child) return -1;
        if (poll(&p, 1, 0) <= 0) return 0;
        ssize_t got = e->n < (int)sizeof e->line ? read(e->from, e->line + e->n, sizeof e->line - (size_t)e->n) : 0; /* a line that never ends is no answer */
        if (got <= 0 && errno != EINTR) { engine_stop(e); return -1; }
        if (got > 0) e->n += (int)got;
    }
}
