/* shells.c: the keeper (see shells.h). The app starts it when nobody answers at the socket; it goes into the background as soon as it listens, and ends with its last shell.
 *   shells SOCKET */
#include "vt.h"
#include "wire.h"
#include "world.h"
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#ifdef __APPLE__
#include <util.h>
#define SHM "/tmp"
#else
#include <pty.h>
#define SHM "/dev/shm"
#endif

enum { QUEUE = (1 << 20) + (64 << 10),  /* what waits to be written to a program: a whole clipboard and more. Memory is used only for what is really there */
       TURN_MS = 30,                    /* so long it listens to one shell before the others and the app have their turn. Short lines are the slowest: the Kindle understands 5,000 a second */
       KILL_MS = 2000,                  /* so long a closed shell may take to end by itself */
       NAME_MS = 400,                   /* so long after a key it is looked again what runs: a program may start without a word */
       GONE = 8 * SHELLS,
       ALONE_MS = 10000 };              /* without a shell and without an app it ends */
typedef struct {
    pid_t pid; int master;
    vt_shell vt; shell_view *v;
    char own[SHELL_NAME];               /* the name he gave it */
    char out[QUEUE]; int from, to;      /* waits to be written */
} shell;
typedef struct {
    shell s[SHELLS];
    struct { pid_t group; double at; } gone[GONE]; /* closed, but perhaps not ended yet */
    shell_share *share; int memory;
    int door, app; wire_in in;
    int looked, news, ids, rows, cols;  /* looked: the app has read everything; news: there is something new for it */
    double names_at, alone_at;
    char bytes[1024], home[PATH_MAX], program[256];
    sigset_t before;                    /* the signals as they were: for the shells, and while it waits */
} keeper;

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void nothing(int sig) { (void)sig; } /* an ended child only has to interrupt pselect() */

/* ---- one shell ---- */

static void put(const char *b, size_t n, void *me) { /* whole or not at all: half a code could mean something else */
    shell *s = me;
    if (s->to + (long)n > QUEUE) memmove(s->out, s->out + s->from, (size_t)(s->to - s->from)), s->to -= s->from, s->from = 0;
    if (s->to + (long)n <= QUEUE) memcpy(s->out + s->to, b, n), s->to += (int)n;
}
static void write_on(shell *s) {
    ssize_t n;
    while (s->from < s->to && (n = write(s->master, s->out + s->from, (size_t)(s->to - s->from))) > 0) s->from += (int)n;
    if (s->from == s->to) s->from = s->to = 0;
}
static void size_tell(const keeper *k, const shell *s) { struct winsize w = {.ws_row = (unsigned short)k->rows, .ws_col = (unsigned short)k->cols}; ioctl(s->master, TIOCSWINSZ, &w); }

/* The shell of today's Terminal, with its surroundings; a clean start, so nothing of ours is handed down. */
static void become_shell(keeper *k) {
    char home[PATH_MAX + 8], shell[300], zone[100];
    snprintf(home, sizeof home, "HOME=%s", k->home), snprintf(shell, sizeof shell, "SHELL=%s", k->program), snprintf(zone, sizeof zone, "TZ=%s", getenv("TZ") ? getenv("TZ") : "");
    char *with[] = {home, shell, "TERM=xterm-256color", "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "PS1=\\w # ", "LANG=C.UTF-8", "USER=root", "LOGNAME=root", zone[3] ? zone : 0, 0};
    for (int i = 1; i < 32; i++) signal(i, SIG_DFL); /* also what somebody before us ignored: else Ctrl+C might mean nothing */
    sigprocmask(SIG_SETMASK, &k->before, 0);
    if (chdir(k->home) && chdir("/")) _exit(127);
    execle(k->program, "-sh", (char *)0, with);
    _exit(127);
}
static void shell_new(keeper *k) {
    int i = 0;
    while (i < SHELLS && k->s[i].pid) i++;
    if (i == SHELLS) return;
    shell *s = &k->s[i];
    struct winsize w = {.ws_row = (unsigned short)k->rows, .ws_col = (unsigned short)k->cols};
    s->v = &k->share->s[i];
    memset(s->v, 0, offsetof(shell_view, line)), s->from = s->to = 0, s->own[0] = 0;
    if (!vt_open(&s->vt, s->v, k->rows, k->cols, put, s)) return;
    if ((s->pid = forkpty(&s->master, 0, 0, &w)) == 0) become_shell(k);
    if (s->pid < 0) { s->pid = 0, vt_close(&s->vt); return; }
    fcntl(s->master, F_SETFD, FD_CLOEXEC), fcntl(s->master, F_SETFL, O_NONBLOCK);
    s->v->id = ++k->ids, s->vt.news = 1, k->share->order[k->share->many++] = i;
}
static void end_later(keeper *k, pid_t group) { for (int j = 0; j < GONE; j++) if (!k->gone[j].group) { k->gone[j].group = group, k->gone[j].at = now() + KILL_MS; return; } }
/* Its line closes, so everything that runs in it hears that it is over; what does not listen is ended later (reap). */
static void shell_gone(keeper *k, shell *s, int ended) {
    shell_share *all = k->share;
    int at = 0, i = (int)(s - k->s);
    if (!ended) {
        pid_t runs = tcgetpgrp(s->master);
        if (runs > 1 && runs != s->pid) kill(-runs, SIGHUP), end_later(k, runs);
        kill(-s->pid, SIGHUP), end_later(k, s->pid);
    }
    close(s->master), vt_close(&s->vt), s->pid = 0, s->v->id = 0;
    while (at < all->many && all->order[at] != i) at++;
    for (all->many--; at < all->many; at++) all->order[at] = all->order[at + 1];
    k->news = 1;
}
static void reads(keeper *k, shell *s) {
    ssize_t n;
    for (double end = now() + TURN_MS; now() < end && (n = read(s->master, k->bytes, sizeof k->bytes)) > 0;) vt_feed(&s->vt, k->bytes, (size_t)n);
}
static void names(keeper *k, shell *s) { /* what stands above it, and whether closing it would end something */
    char name[SHELL_NAME] = "", path[PATH_MAX];
    pid_t runs = tcgetpgrp(s->master);
    int other = runs > 0 && runs != s->pid && world_program(runs, name, sizeof name);
    if (!other) {
        world_folder(s->pid, path, sizeof path);
        const char *last = strrchr(path, '/');
        if (last && strcmp(path, k->home)) snprintf(name, sizeof name, "%.*s", SHELL_NAME - 1, last[1] ? last + 1 : last);
    }
    if (s->own[0]) memcpy(name, s->own, sizeof name);
    if (other == s->v->runs && !strcmp(name, s->v->name)) return;
    s->v->runs = other, memcpy(s->v->name, name, sizeof name), k->news = 1;
}
static void paste(shell *s, int fd) { /* line ends as the enter key sends them, and nothing that a program could take for a command to the terminal */
    char b[4096];
    ssize_t n;
    if (fd < 0) return;
    vt_paste(&s->vt, 1);
    lseek(fd, 0, SEEK_SET);
    while ((n = read(fd, b, sizeof b)) > 0) {
        int k = 0;
        for (int i = 0; i < n; i++) if ((unsigned char)b[i] >= 32 ? b[i] != 127 : b[i] == '\n' || b[i] == '\t') b[k++] = b[i] == '\n' ? '\r' : b[i];
        put(b, (size_t)k, s);
    }
    vt_paste(&s->vt, 0);
}

/* ---- the app ---- */

static void app_gone(keeper *k) { if (k->app >= 0) close(k->app); k->app = -1, k->looked = 0, k->in.n = 0, k->alone_at = now() + ALONE_MS; }
static void size_new(keeper *k, const wire *m) {
    int rows = m->value, cols = m->more, col = 0;
    long long line = -1;
    if (rows < 2 || rows > ROWS_MOST || cols < 2 || cols > COLS || (rows == k->rows && cols == k->cols)) return;
    if (sscanf(m->text, "%lld %d", &line, &col) != 2 || line < 0 || col < 0 || col >= COLS) line = -1, col = 0;
    k->rows = rows, k->cols = cols;
    for (int i = 0; i < SHELLS; i++) if (k->s[i].pid) vt_size(&k->s[i].vt, rows, cols, k->s[i].v->id == m->id ? line : -1, col), size_tell(k, &k->s[i]);
}
static void hear(keeper *k, const wire *m, int fd) {
    shell *s = 0;
    for (int i = 0; i < SHELLS; i++) if (k->s[i].pid && k->s[i].v->id == m->id) s = &k->s[i];
    switch (m->what) {
    case SAY_HELLO: size_new(k, m), wire_send(k->app, &(wire){.what = SAY_HERE}, k->memory), k->news = k->looked = 1; return;
    case SAY_NEW: shell_new(k), k->news = 1; return;
    case SAY_ROWS: size_new(k, m), k->news = 1; return;
    case SAY_LOOKED: k->looked = 1; return;
    default: break;
    }
    if (!s) return;
    switch (m->what) {
    case SAY_CLOSE: shell_gone(k, s, 0); return;
    case SAY_NAME: snprintf(s->own, sizeof s->own, "%.*s", SHELL_NAME - 1, m->text), k->names_at = now(); return;
    case SAY_TEXT: vt_text(&s->vt, m->text); break;
    case SAY_KEY: vt_key(&s->vt, m->text, m->value < 1 ? 1 : m->value > 200 ? 200 : m->value); break;
    case SAY_WHEEL: if (abs(m->value) <= 200) vt_wheel(&s->vt, m->value, m->at.x, m->at.y); break;
    case SAY_PASTE: paste(s, fd); break;
    default: return;
    }
    write_on(s);
    if (!k->names_at) k->names_at = now() + NAME_MS;
}
static void publish(keeper *k) {
    int news = k->news;
    for (int i = 0; i < SHELLS; i++) if (k->s[i].pid) news |= k->s[i].vt.news;
    if (!news || !k->looked || k->app < 0) return;
    for (int i = 0; i < SHELLS; i++) if (k->s[i].pid) { names(k, &k->s[i]); if (k->s[i].vt.news) vt_publish(&k->s[i].vt); }
    k->news = k->looked = 0;
    if (wire_send(k->app, &(wire){.what = SAY_CHANGED}, -1)) app_gone(k);
}

/* ---- the loop ---- */

static void reap(keeper *k) {
    for (pid_t p; (p = waitpid(-1, 0, WNOHANG)) > 0;) {
        for (int j = 0; j < GONE; j++) if (k->gone[j].group == p) k->gone[j].group = 0;
        for (int i = 0; i < SHELLS; i++) if (k->s[i].pid == p) reads(k, &k->s[i]), shell_gone(k, &k->s[i], 1);
    }
    for (int j = 0; j < GONE; j++) if (k->gone[j].group && now() >= k->gone[j].at && (k->gone[j].at += KILL_MS, kill(-k->gone[j].group, SIGKILL))) k->gone[j].group = 0; /* nobody of it is left */
}
static int over(const keeper *k) {
    for (int j = 0; j < GONE; j++) if (k->gone[j].group) return 0;
    return !k->share->many && (k->ids || (k->app < 0 && now() >= k->alone_at));
}
static void add(int fd, fd_set *set, int *most) { if (fd >= 0 && fd < (int)FD_SETSIZE) { FD_SET(fd, set); if (fd > *most) *most = fd; } }
static void turn(keeper *k) {
    fd_set in, out;
    int most = 0;
    double t = k->names_at ? k->names_at : 1e18;
    FD_ZERO(&in);
    FD_ZERO(&out);
    add(k->door, &in, &most), add(k->app, &in, &most);
    for (int i = 0; i < SHELLS; i++) if (k->s[i].pid) { add(k->s[i].master, &in, &most); if (k->s[i].from < k->s[i].to) add(k->s[i].master, &out, &most); }
    for (int j = 0; j < GONE; j++) if (k->gone[j].group && k->gone[j].at < t) t = k->gone[j].at;
    if (!k->share->many && k->app < 0 && k->alone_at < t) t = k->alone_at;
    double left = t < now() ? 0 : t - now();
    struct timespec wait = {(time_t)(left / 1e3), (long)((left - (double)(long)(left / 1e3) * 1e3) * 1e6)};
    if (pselect(most + 1, &in, &out, 0, t < 1e17 ? &wait : 0, &k->before) < 0) {
        FD_ZERO(&in);
        FD_ZERO(&out);
    }
    int fd, got = 1;
    wire m;
    if (FD_ISSET(k->door, &in) && (fd = accept(k->door, 0, 0)) >= 0) app_gone(k), fcntl(fd, F_SETFD, FD_CLOEXEC), k->app = fd; /* what the old one still said is void */
    else if (k->app >= 0 && FD_ISSET(k->app, &in)) {
        for (int fd2; k->app >= 0 && (got = wire_take(k->app, &k->in, &m, &fd2, 0)) > 0;) { hear(k, &m, fd2); if (fd2 >= 0) close(fd2); }
        if (got < 0) app_gone(k);
    }
    for (int i = 0; i < SHELLS; i++) {
        shell *s = &k->s[i];
        if (s->pid && s->master < (int)FD_SETSIZE && FD_ISSET(s->master, &in)) reads(k, s);
        if (s->pid) write_on(s); /* also what libvterm answered */
    }
    reap(k);
    if (k->names_at && now() >= k->names_at) { k->names_at = 0; for (int i = 0; i < SHELLS; i++) if (k->s[i].pid) names(k, &k->s[i]); }
    publish(k);
}

static int memory_new(keeper *k) { /* no name for longer than this function: whoever dies, nothing stays behind */
    char name[64];
    snprintf(name, sizeof name, SHM "/shells-%d", (int)getpid()), unlink(name);
    if ((k->memory = open(name, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC, 0600)) < 0) return 0;
    unlink(name);
    if (ftruncate(k->memory, sizeof *k->share)) return 0;
    k->share = mmap(0, sizeof *k->share, PROT_READ | PROT_WRITE, MAP_SHARED, k->memory, 0);
    return k->share != MAP_FAILED;
}
int main(int argc, char **argv) {
    static keeper k;
    sigset_t child;
    struct sigaction a = {.sa_handler = nothing};
    if (argc != 2) { fprintf(stderr, "usage: shells SOCKET\n"); return 2; }
    for (int i = 3; i < 256; i++) close(i); /* nothing of the app: it would never seem to have gone */
    umask(0077); /* only root may speak to it. The shells get the usual one (022) from their own start */
    if ((k.door = wire_socket(argv[1], 1)) < 0) { fprintf(stderr, "shells: no socket %s: %s\n", argv[1], strerror(errno)); return 1; }
    pid_t p = fork();
    if (p) return p < 0; /* whoever started it sees it end, and knows that it listens now */
    setsid(); /* Ink ends an app with everything that belongs to it; this does not */
    int none = open("/dev/null", O_RDWR);
    for (int i = 0; none >= 0 && i < 3; i++) dup2(none, i);
    if (none > 2) close(none);
    umask(0022), setpriority(PRIO_PROCESS, 0, 5); /* his finger comes first, also when something here works hard */
    char whole[PATH_MAX]; /* as the system will name it, to know when a shell is at home */
    snprintf(k.home, sizeof k.home, "%s", realpath(getenv("INK_SHELL_HOME") ? getenv("INK_SHELL_HOME") : "/root", whole) ? whole : "/");
    snprintf(k.program, sizeof k.program, "%s", getenv("INK_SHELL") ? getenv("INK_SHELL") : "/bin/sh");
    sigaction(SIGCHLD, &a, 0), signal(SIGPIPE, SIG_IGN);
    sigemptyset(&child), sigaddset(&child, SIGCHLD), sigprocmask(SIG_BLOCK, &child, &k.before), sigdelset(&k.before, SIGCHLD);
    k.app = -1, k.rows = 24, k.cols = 80, k.alone_at = now() + ALONE_MS;
    if (memory_new(&k)) while (!over(&k)) turn(&k);
    unlink(argv[1]);
    return 0;
}
