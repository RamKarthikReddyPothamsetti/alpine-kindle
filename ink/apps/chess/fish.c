/* fish.c: see fish.h */
#include "fish.h"
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
static int starts(fish *f, const char *program) {
    int down[2], up[2];
    if (access(program, X_OK) || pipe(down)) return 0;
    if (pipe(up)) return close(down[0]), close(down[1]), 0;
    signal(SIGPIPE, SIG_IGN);
    const int pid = fork();
    if (!pid) {
        dup2(down[0], 0), dup2(up[1], 1);
        for (int i = 3; i < 64; i++) close(i);
        if (nice(10) == -1) errno = 0; /* the page comes first */
        execl(program, program, (char *)0), _exit(127);
    }
    close(down[0]), close(up[1]);
    if (pid < 0) return close(down[1]), close(up[0]), 0;
    fcntl(down[1], F_SETFD, FD_CLOEXEC), fcntl(up[0], F_SETFD, FD_CLOEXEC), fcntl(up[0], F_SETFL, O_NONBLOCK);
    f->pid = pid, f->to = down[1], f->from = up[0], f->n = 0;
    return 1;
}
void fish_ends(fish *f) {
    if (!f->pid) return;
    kill(f->pid, SIGKILL), waitpid(f->pid, 0, 0), close(f->to), close(f->from);
    f->pid = f->n = 0;
}
int fish_ask(fish *f, const char *program, const game *g, int rating, int ms) {
    static char say[CHESS_LONG * 6 + 300];
    const int fresh = !f->pid;
    if (fresh && !starts(f, program)) return 0;
    int n = fresh ? snprintf(say, sizeof say, "setoption name Hash value 16\n") : 0;
    n += snprintf(say + n, sizeof say - (size_t)n, "setoption name UCI_LimitStrength value %s\n", rating ? "true" : "false");
    if (rating) n += snprintf(say + n, sizeof say - (size_t)n, "setoption name UCI_Elo value %d\n", rating);
    n += snprintf(say + n, sizeof say - (size_t)n, "position startpos%s", g->n ? " moves" : "");
    for (int i = 0; i < g->n; i++) { say[n++] = ' ', n += chess_text(g->did[i], say + n); }
    n += snprintf(say + n, sizeof say - (size_t)n, "\ngo movetime %d\n", ms);
    f->n = 0;
    if (write(f->to, say, (size_t)n) == n) return 1; /* at most 6 KB: a pipe takes that at once */
    return fish_ends(f), 0;
}
int fish_hears(fish *f, const board *b, move *m) {
    for (;;) {
        const long n = read(f->from, f->in + f->n, sizeof f->in - 1 - (size_t)f->n);
        if (n < 0 && errno == EINTR) continue;
        if (n < 0) return errno == EAGAIN ? 0 : -1;
        if (!n) return -1;
        f->n += (int)n, f->in[f->n] = 0;
        for (char *end; (end = strchr(f->in, '\n'));) {
            *end = 0;
            if (!strncmp(f->in, "bestmove ", 9)) return f->n = 0, chess_read(b, f->in + 9, m) ? 1 : -1;
            f->n -= (int)(end + 1 - f->in), memmove(f->in, end + 1, (size_t)f->n + 1);
        }
        if (f->n >= (int)sizeof f->in - 1) f->n = 0; /* a line that long is none of ours */
    }
}
