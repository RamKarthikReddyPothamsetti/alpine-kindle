/* front.c: the small program that Ink asks when no computer is there: the same words as to Web's half on the computer (host/web/PROTOCOL.md), as records on its input: length (4 bytes),
 * channel (1), type (1), message.
 *   front IMAGE FOLDER     IMAGE: the file that image.py made. FOLDER: here the browser keeps its cookies; it belongs to it alone. Beside front lie engine, near.js and chrome.js (build.sh)
 * Soon after he has opened Web it opens the image and starts the browser in it, so that it is there when he has typed an address: as a user of its own who may touch nothing else, after everybody else (nice), and first
 * to go when memory is short. It ends the browser 5 minutes after he left Web, and at once when less than ROOM would be free,
 * also while somebody does not listen to us. All of it goes with the last program: nothing stays mounted.
 * Everything the browser says goes on to Ink as it is. On channel 0 Ink says whether a computer is there (1, 0). */
#include <errno.h>
#include <fcntl.h>
#include <linux/loop.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/sysmacros.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

enum { CHANNEL = 5, HEAD = 6, MOST = 1 << 17, OURS = 4711, /* the user that the browser runs as */
       ROOM = 96 << 10, START_ROOM = 170 << 10,            /* KB that stay free, counted as Ink counts them (it ends apps below 60 MB); so much must be free before it starts */
       IDLE = 300000, WAIT = 3000, LOOK = 100, SLOW = 60000, HEAVY = 16 };   /* ms: after he left; so long the computer may come back before we start; between two looks at the memory; so long the start may take */
enum { PLAIN = 15, HERE = 16, AWAY, AT, WANT, TOUCH, GO = 26, DO, GOT = 34, PAGE = 16, FIELD = 21, SAY, WHO = 27, LEAVE = 29, LOADING, ALONE = 36 };
#define MOUNT "/run/near"

typedef struct { uint8_t b[MOST]; int n; } pipe_in;
typedef struct {
    const char *image, *folder; char own[512];             /* own: where front itself lies */
    int computer, engine; pid_t pid; int up, keeps;        /* a computer is there, too; the connection to the browser, -1: it does not run; up: it has said its first word; keeps: he still sees a page that the browser does not have, from the computer or from before it ended */
    int stands;                                            /* he sees a page, or the favourites, and no sentence in their place */
    double alone;                                          /* since then no computer is there */
    char asks[2048]; uint32_t shown;                       /* the address he waits for, empty: none; the edition of the page that he sees */
    double begun, left, starts_at, looked;                 /* left: when he left Web, 0: he is there; starts_at: 0: not */
    long free, low; int warned;                            /* KB: at the last look; so much was left when we had to end it, 0: we had not; he has heard that this browser can do less */
    char here[256], go[2048], url[4096];                   /* what the app said of itself; where he wants to go; where he was */
    uint32_t edition;                                      /* of our start page */
    char heavy[HEAVY][256]; int heavies;                   /* pages for which there was not enough memory: their websites come without their programs from then on (engine.c) */
    pipe_in ink, web;
} front;

static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static long room(void) {                                   /* KB, as core/kindle.c counts them */
    FILE *f = fopen("/proc/vmstat", "re");
    char line[128];
    long v, all = 0;
    while (f && fgets(line, sizeof line, f)) if (sscanf(line, "nr_free_pages %ld", &v) == 1 || sscanf(line, "nr_file_pages %ld", &v) == 1) all += v; else if (sscanf(line, "nr_shmem %ld", &v) == 1) all -= v;
    if (f) fclose(f);
    return f ? all * (sysconf(_SC_PAGESIZE) / 1024) : 1L << 30;
}

/* ---- records ---- */

static front F;
static void guards(front *f);
/* The browser must take it at once: its connection holds hundreds of messages. Ink is waited for, but the memory is looked at meanwhile. */
static int all_of(int fd, const void *d, int n) {
    for (const uint8_t *p = d; n > 0;) {
        ssize_t k = send(fd, p, (size_t)n, MSG_DONTWAIT | MSG_NOSIGNAL);
        if (k < 0 && errno == EAGAIN && !fd) { struct pollfd w = {0, POLLOUT, 0}; poll(&w, 1, LOOK), guards(&F); continue; }
        if (k < 0 && errno == EINTR) continue;
        if (k <= 0) return 0;
        p += k, n -= (int)k;
    }
    return 1;
}
static int give(int fd, int type, const void *d, int n) {
    uint8_t h[HEAD + 512] = {(uint8_t)n, (uint8_t)(n >> 8), (uint8_t)(n >> 16), 0, CHANNEL, (uint8_t)type};
    if (n > 512) return all_of(fd, h, HEAD) && all_of(fd, d, n);
    if (n) memcpy(h + HEAD, d, (size_t)n);
    return all_of(fd, h, HEAD + n);                       /* a small one in one piece: each piece takes a place in the connection */
}
static void tell(int type, const void *d, int n) { if (type == PAGE) F.stands = 1; if (!give(0, type, d, n)) exit(0); }
static void say(const char *s, int stays) { char m[400]; if (stays) F.stands = 0; int n = snprintf(m + 1, sizeof m - 1, "%s", s); m[0] = (char)stays, tell(SAY, m, n + 2); }
static void start_page(front *f) {                         /* the app draws it itself */
    uint8_t m[22] = {0};
    f->keeps = 0, f->url[0] = 0, f->edition++, memcpy(m, &f->edition, 4), m[4] = 1, m[12] = 1072 & 255, m[13] = 1072 >> 8, m[16] = 200, tell(PAGE, m, sizeof m);
}

/* A page is on its way: the app shows that beside what he reads (LOADING). A sentence takes the place of a page only when none stands there. */
static void share(int percent) {
    const uint8_t b = (uint8_t)percent;
    if (F.engine < 0) tell(FIELD, "\0\0\0\0\0", 6);         /* the field in which he may have typed has gone with the browser: the keyboard, too */
    tell(LOADING, &b, 1);
}
static void comes_not(front *f, const char *why) { f->asks[0] = f->go[0] = 0, share(100); if (why) say(why, !f->stands); }

/* ---- the browser starts and ends ---- */
static const char NO_ROOM[] = "There isn't enough free memory for the browser on this Kindle. Close other apps and try again.", NO_START[] = "The browser on this Kindle could not start.", ENDED[] = "The browser on this Kindle has ended. Open the page again to go on.";

static void sweeps(void) {                                 /* whoever runs as that user */
    pid_t p = fork();
    if (!p) { if (!setgid(OURS) && !setuid(OURS)) kill(-1, SIGKILL); _exit(0); }
    if (p > 0) waitpid(p, 0, 0);
}
static void ends(front *f, const char *why) {
    if (f->engine < 0) return;
    fprintf(stderr, "front: ended after %.0f ms: %s, %ld KB free\n", now() - f->begun, why, room());
    close(f->engine), f->engine = -1, f->up = 0, f->web.n = 0, sweeps();
    if (f->pid > 0) kill(f->pid, SIGKILL), waitpid(f->pid, 0, 0);
    f->pid = 0;
}
static void deaf(front *f) { fprintf(stderr, "front: %s\n", strerror(errno)); ends(f, "it takes nothing any more"), comes_not(f, ENDED); }
/* At the pace at which it has gone since the last look, is there enough at the next one? */
static void guards(front *f) {
    const double t = now();
    if (f->engine < 0 || t < f->looked + LOOK) return;
    const long was = f->free;
    f->looked = t, f->free = room();
    if (f->free - (was > f->free ? was - f->free : 0) < ROOM) f->low = f->free, ends(f, "memory gets short");
}
static void put_file(const char *path, const char *s) { int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC, 0644); if (fd >= 0) { if (write(fd, s, strlen(s)) < 0) {} close(fd); } }
static void copy(const char *from, const char *to) { char b[4096]; int fd = open(from, O_RDONLY); ssize_t n = fd < 0 ? 0 : read(fd, b, sizeof b - 1); b[n > 0 ? n : 0] = 0, put_file(to, b); if (fd >= 0) close(fd); }
static int loop_of(const char *image, char *name, size_t most) { /* the image as a disk; it goes by itself with the last one who uses it */
    int file = open(image, O_RDONLY | O_CLOEXEC);
    for (int i = 0; file >= 0 && i < 64; i++) {
        struct loop_info64 s;
        snprintf(name, most, "/dev/loop/%d", i);
        int fd = open(name, O_RDONLY | O_CLOEXEC);
        if (fd < 0) snprintf(name, most, "/dev/loop%d", i), fd = open(name, O_RDONLY | O_CLOEXEC);
        if (fd < 0) continue;
        if (ioctl(fd, LOOP_GET_STATUS64, &s) && errno == ENXIO && !ioctl(fd, LOOP_SET_FD, file)) {
            memset(&s, 0, sizeof s), s.lo_flags = LO_FLAGS_AUTOCLEAR | LO_FLAGS_READ_ONLY;
            if (ioctl(fd, LOOP_SET_STATUS64, &s)) { ioctl(fd, LOOP_CLR_FD, 0); return -1; }
            return fd;                                     /* stays open until it is mounted */
        }
        close(fd);
    }
    return -1;
}
static void fails(const char *what) { fprintf(stderr, "front: %s: %s\n", what, strerror(errno)); _exit(1); }
static void becomes_browser(const front *f, int sock) {
    char disk[64];
    setsid(), setpriority(PRIO_PROCESS, 0, 10), signal(SIGPIPE, SIG_DFL), signal(SIGTERM, SIG_DFL), signal(SIGINT, SIG_DFL);
    put_file("/proc/self/oom_score_adj", "1000");
    if (unshare(CLONE_NEWNS)) fails("a view of its own");  /* what is mounted from here on is seen by nobody else, and goes with us */
    mount("none", "/", 0, MS_REC | MS_PRIVATE, 0);
    mkdir(MOUNT, 0755);
    const int loop = loop_of(f->image, disk, sizeof disk);
    if (loop < 0) fails("the image");
    if (mount(disk, MOUNT, "squashfs", MS_RDONLY | MS_NOSUID, 0)) fails("mount");
    close(loop);
    if (mount("tmpfs", MOUNT "/dev", "tmpfs", MS_NOSUID | MS_NOEXEC, "size=64m,mode=755") || mount("proc", MOUNT "/proc", "proc", MS_NOSUID | MS_NODEV | MS_NOEXEC, 0) || mount("tmpfs", MOUNT "/tmp", "tmpfs", MS_NOSUID | MS_NODEV, "size=48m,mode=1777")) fails("its folders");
    umask(0), mkdir(MOUNT "/dev/shm", 01777);              /* a /dev of its own: what runs in a page never sees the glass, the panel or the memory */
    static const struct { const char *name; int major, minor; } dev[] = {{"null", 1, 3}, {"zero", 1, 5}, {"full", 1, 7}, {"random", 1, 8}, {"urandom", 1, 9}};
    for (int i = 0; i < 5; i++) { char p[80]; snprintf(p, sizeof p, MOUNT "/dev/%s", dev[i].name); if (mknod(p, S_IFCHR | 0666, makedev(dev[i].major, dev[i].minor))) fails("its devices"); }
    umask(022), mkdir(f->folder, 0700);
    if (chown(f->folder, OURS, OURS) || mount(f->folder, MOUNT "/home", 0, MS_BIND, 0)) fails("its own folder");
    if (mount(f->own, MOUNT "/usr/share/near", 0, MS_BIND, 0)) fails("our own files");
    copy("/etc/resolv.conf", MOUNT "/tmp/resolv.conf");
    if (chroot(MOUNT) || chdir("/")) fails("chroot");
    mkdir("/tmp/run", 0700), umask(0), mkdir("/tmp/.X11-unix", 01777), umask(022), chown("/tmp/run", OURS, OURS);
    if (setgid(OURS) || setuid(OURS)) fails("its own user");
    char *const env[] = {"PATH=/usr/bin:/bin", "HOME=/home", "DISPLAY=:9", "XDG_RUNTIME_DIR=/tmp/run", "LANG=C.UTF-8", "FONTCONFIG_FILE=/usr/share/near/fonts.conf", "TZ=IST-5:30", "GDK_BACKEND=x11", "NO_AT_BRIDGE=1", "GSETTINGS_BACKEND=memory", "GIO_USE_VFS=local",
        "WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1", "WEBKIT_DISABLE_COMPOSITING_MODE=1", "WEBKIT_DISABLE_DMABUF_RENDERER=1", getenv("NEAR_LOG") ? "NEAR_LOG=1" : 0 /* what it does, for tests: addresses of pages are in it */, 0};
    int ready[2];
    if (pipe(ready)) fails("pipe");
    if (!fork()) {
        char n[12];
        close(sock), close(ready[0]);
        const int no = getenv("NEAR_LOG") ? -1 : open("/dev/null", O_WRONLY); /* it complains about keys that nobody has */
        if (no >= 0) dup2(no, 1), dup2(no, 2), close(no);
        snprintf(n, sizeof n, "%d", ready[1]);
        execle("/usr/bin/Xvfb", "Xvfb", ":9", "-screen", "0", "1448x1448x24", "-nolisten", "tcp", "-displayfd", n, "-terminate" /* with the browser, also when we are killed */, (char *)0, env), _exit(127);
    }
    close(ready[1]);
    char c = 0;
    while (c != '\n') if (read(ready[0], &c, 1) != 1) fails("the invisible screen"); /* its number and the end of the line: it falls when nobody reads both */
    fprintf(stderr, "front: the invisible screen after %.0f ms\n", now() - f->begun);
    close(ready[0]), dup2(sock, 0), close(sock);
    execle("/usr/share/near/engine", "engine", "/home", (char *)0, env), fails("engine");
}
static int starts(front *f) {
    int s[2];
    if (f->engine >= 0) return 1;
    if (room() < START_ROOM) { comes_not(f, NO_ROOM); return 0; }
    if (socketpair(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0, s)) { comes_not(f, NO_START); return 0; }
    const int wide = 1 << 20;
    setsockopt(s[0], SOL_SOCKET, SO_SNDBUFFORCE, &wide, sizeof wide); /* the browser may be busy for a while */
    sweeps();                                              /* a front that was killed may have left something */
    f->begun = f->looked = now(), f->pid = fork();
    if (!f->pid) { close(s[0]), becomes_browser(f, s[1]); _exit(1); }
    close(s[1]), f->engine = s[0], f->up = 0, f->free = room();
    if (f->pid < 0) { ends(f, "it could not be started"), comes_not(f, NO_START); return 0; }
    if (!f->warned) f->warned = 1, say("Without your computer: slower, no films.", 0);
    return 1;
}

/* ---- what the app says ---- */

/* A computer is there: it goes on as soon as he loses nothing by it, at his next address, or at once when there is no page here. Then we end, and Ink lets the app say again what it wants. */
static void gives_back(front *f, int goes) {
    if (!f->computer || (!goes && f->url[0] && (!f->asks[0] || !strcmp(f->asks, f->url)))) return; /* (the page he has, once more: the app does not know that he waits for it, so it would not come there) */
    if (!goes) say(f->asks[0] ? "Your computer is here again. The page is opened there ..." : "Your computer is here again.", f->asks[0] && !f->stands);
    ends(f, "the computer is there"), exit(0);
}
/* Who knows the addresses can be another one by now, or there was no Wi-Fi when the browser started. */
static void names(const front *f) { char p[64]; snprintf(p, sizeof p, "/proc/%d/root/tmp/resolv.conf", (int)f->pid), copy("/etc/resolv.conf", p); }
static void goes(front *f, const char *url) {
    if (f->up && !strcmp(f->asks, url)) return;            /* it is under way: Web only makes sure that we know */
    snprintf(f->asks, sizeof f->asks, "%s", url), share(1);
    if (f->up) { names(f); if (!give(f->engine, GO, url, (int)strlen(url))) deaf(f); else if (!f->stands) say("Loading ...", 1); return; }
    f->keeps |= f->url[0] != 0, snprintf(f->go, sizeof f->go, "%s", url), say("Starting the browser on this Kindle ...", !f->stands);
    if (now() < f->alone + WAIT) f->starts_at = f->alone + WAIT; else starts(f); /* the computer may have been away for a moment only */
}
static void app_says(front *f, int type, char *s, int n) {
    if (type == GO || type == HERE) gives_back(f, type == GO);
    if (type == AWAY) f->left = now(), f->starts_at = 0;
    if (type == HERE) {
        uint32_t has = 0;
        sscanf(s, "%*d %*d %*d %*d %*d %u", &has), snprintf(f->here, sizeof f->here, "%s", s), f->left = 0;
        tell(ALONE, "", 0);                                /* who answers here */
        if (!has) f->keeps = 0;                            /* it has no page, or none of that shape */
        if (f->engine < 0) { if (!f->starts_at) f->starts_at = now() + WAIT; if (has && has != f->edition) f->keeps = f->stands = 1; else start_page(f); } /* the page that he sees stays, as far as its rows are there */
        if (f->asks[0] && !f->up) share(1);                 /* once it is up, it says so itself */
    } else if (type == GO && s[strspn(s, " ")]) { goes(f, s); return; }
    else if (f->engine < 0 || f->keeps) {                  /* what he does brings him to where he was, if that was here */
        if (type == DO && (atoi(s) == 1 || atoi(s) == 4) && f->asks[0]) { comes_not(f, 0); if (f->up && !give(f->engine, DO, "4", 1)) deaf(f); } /* back, while a page is on its way: he stays */
        else if (type == DO && atoi(s) == 1) { if (f->url[0] || f->keeps) start_page(f); else tell(LEAVE, "", 0); }
        else if (type == GO) start_page(f);
        else if (f->asks[0]) return;                       /* he waits already */
        else if (type == TOUCH + 1 || (type == DO && atoi(s) == 3)) { if (f->url[0]) goes(f, f->url); else if (f->keeps) say("This page needs your computer. Type an address to go on with the browser on this Kindle.", 0); }
        return;
    }
    if (f->up && (type == DO || type == TOUCH + 1)) names(f);
    if (f->up && !give(f->engine, type, s, n)) deaf(f);
}
static void web_says(front *f, int type, const uint8_t *d, int n) {
    if (type == WHO) {                                     /* it is there: now it hears who we are, and where he wants to go */
        f->up = 1, fprintf(stderr, "front: up after %.0f ms, %ld KB free\n", now() - f->begun, room());
        for (int i = 0; i < f->heavies; i++) give(f->engine, PLAIN, f->heavy[i], (int)strlen(f->heavy[i]));
        if (f->here[0]) give(f->engine, HERE, f->here, (int)strlen(f->here));
        if (f->go[0]) give(f->engine, GO, f->go, (int)strlen(f->go)), f->go[0] = 0;
        return;
    }
    if (type == PAGE && n > 21 && !d[20] && f->keeps) return; /* its empty page is not for him yet */
    if (type == PAGE && n > 21 && d[20]) { uint32_t e; memcpy(&e, d, 4); f->keeps = 0; if (e != f->shown) f->shown = e, f->asks[0] = 0; }
    if (type == LOADING && n && d[0] == 100) f->asks[0] = 0;   /* it is here, or does not come */
    if (type == SAY && n > 1) { say((const char *)d + 1, d[0] && !(f->stands && (f->keeps || !f->url[0]))); return; } /* the browser does not know of the favourites, nor of a page that it does not have */
    if (type == PAGE && n > 21) snprintf(f->url, sizeof f->url, "%.*s", n - 20, (const char *)d + 20);
    tell(type, d, n);
}

static void too_large(front *f) {
    char url[256];                                         /* (a longer address is not a page he can come back to) */
    const char *page = f->asks[0] ? f->asks : f->url;
    int known = strlen(page) >= sizeof url || !page[0] || f->heavies == HEAVY;
    f->low = 0, snprintf(url, sizeof url, "%s", page);
    if (strchr(url, ':') && strcspn(strchr(url, ':') + 1, "/") == 0) url[strcspn(strchr(url, ':') + 3, "/?#") + (size_t)(strchr(url, ':') + 3 - url)] = 0; /* https://www.example.org */
    for (int i = 0; i < f->heavies; i++) known |= !strcmp(url, f->heavy[i]);
    if (known) { comes_not(f, page[0] ? "This page needs more memory than this Kindle has. It can be opened when your computer is connected." : NO_ROOM); return; }
    memcpy(f->heavy[f->heavies++], url, sizeof url), snprintf(f->go, sizeof f->go, "%s", page), f->starts_at = now() + 700; /* what it had is free by then */
    if (page == f->url) snprintf(f->asks, sizeof f->asks, "%.*s", (int)sizeof f->asks - 1, page);
    f->keeps |= f->url[0] != 0, share(1), say("This page is too large for this Kindle. It is opened in a simpler form ...", !f->stands);
}

/* ---- the loop ---- */

static int reads(front *f, int fd, pipe_in *in, int web) { /* 0: the other side has gone */
    ssize_t n = read(fd, in->b + in->n, (size_t)(MOST - in->n));
    int at = 0;
    if (n < 0 && errno == EINTR) return 1;
    if (n <= 0) return 0;
    in->n += (int)n;
    while (in->n - at >= HEAD) {
        const uint8_t *h = in->b + at;
        const int size = h[0] | h[1] << 8 | h[2] << 16 | h[3] << 24, type = h[5];
        if (size < 0 || size > MOST - HEAD - 1) return 0;
        if (in->n - at < HEAD + size) break;
        if (web) web_says(f, type, h + HEAD, size);
        else { char s[2048]; const int k = size < (int)sizeof s - 1 ? size : (int)sizeof s - 1; memcpy(s, h + HEAD, (size_t)k), s[k] = 0; if (h[4] == CHANNEL) app_says(f, type, s, k); else {
            const int was = f->computer;
            f->computer = type, gives_back(f, 0);
            if (!type && was) f->alone = now();
            if (type && !was) say("Your computer is here again. It takes over at your next address.", 0);
        } }
        if (web && f->engine < 0) return 1;                /* it has been ended meanwhile */
        at += HEAD + size;
    }
    memmove(in->b, in->b + at, (size_t)(in->n - at)), in->n -= at;
    return 1;
}
static volatile sig_atomic_t told_to_end;
static void stops(int sig) { (void)sig, told_to_end = 1; }
int main(int c, char **a) {
    front *f = &F;
    for (int i = 3; i < 256; i++) close(i);                /* what Ink has open is nobody's business here */
    if (c != 3) { fputs("front IMAGE FOLDER\n", stderr); return 2; }
    const ssize_t k = readlink("/proc/self/exe", f->own, sizeof f->own - 1);
    f->own[k > 0 ? k : 0] = 0;
    if (strrchr(f->own, '/')) *strrchr(f->own, '/') = 0;
    f->image = a[1], f->folder = a[2], f->engine = -1, f->alone = now(), f->edition = 0x20000000u | ((uint32_t)time(0) & 0xffffff) << 4, signal(SIGPIPE, SIG_IGN), signal(SIGTERM, stops), signal(SIGINT, stops);
    while (!told_to_end) {
        struct pollfd p[2] = {{0, POLLIN, 0}, {f->engine, POLLIN, 0}};
        if (poll(p, 2, f->engine < 0 && !f->starts_at ? -1 : LOOK) < 0) continue;
        const double t = now();
        if (p[0].revents && !reads(f, 0, &f->ink, 0)) break;
        if (f->engine >= 0 && f->engine == p[1].fd && p[1].revents && !reads(f, f->engine, &f->web, 1)) {
            const int was = f->up;
            ends(f, "it went by itself"), comes_not(f, was ? ENDED : NO_START);
        }
        if (f->starts_at && t >= f->starts_at) f->starts_at = 0, starts(f);
        gives_back(f, 0);                                      /* he may have gone back to the favourites */
        guards(f);
        if (f->low) too_large(f);
        else if (f->engine >= 0 && !f->up && t > f->begun + SLOW) ends(f, "it did not come up"), comes_not(f, NO_START);
        else if (f->engine >= 0 && f->left && t > f->left + IDLE) ends(f, "he has left Web");
    }
    ends(f, "Ink has gone, or wants it");
    return 0;
}
