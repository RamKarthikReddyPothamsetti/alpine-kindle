/* session.h: an app that goes on running when he leaves it (contract: apps/SPEC-session.md). Include it after ui.h.
 * First user: the Terminal (apps/session.patch).
 *
 * The program that Desk starts is the "front": it only waits, and ends with the exit code it is given. The app itself
 * runs in a second process, the "session", which belongs to nobody. When he leaves the app, the session hides: it gives up
 * the screen, the touch panel and the power button, hands the front its exit code, and goes on taking its program's
 * output. The next front finds it on a Unix socket and shows it again.
 *
 * What goes over the socket: the front sends one byte, SESSION_SHOW, with its own stdin, stdout and stderr attached (so
 * the app's messages go where this launcher wants them, and a hidden session holds nothing of a launcher). The session
 * answers with the same byte, and when he leaves the app it sends the exit code, one byte. A socket that closes says that
 * the other side has gone. Nothing else is sent, and nothing he types is written anywhere.
 *
 * The files, in SESSION_DIR (in memory, for root only): NAME.sock, and NAME.lock, which a front keeps locked for as long as
 * it lives (a second start then ends at once, whatever the session is busy with) and which holds the session's process
 * number. If any of this cannot be set up, the app runs as without this file, after one message. */
#ifndef SESSION_H
#define SESSION_H
#include <dirent.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/wait.h>

#define SESSION_DIR "/run/alpine" /* INK_SESSION_DIR overrides */
#define SESSION_SHOW 's'
#define SESSION_PATIENCE 10 /* s a front waits for the answer of a session before it takes it for dead (and ends his programs with it) */

/* What the app defines. */
static int session_app_fd(void);     /* its program's output, to wait for while hidden; -1: the program has ended, so there is nothing to keep */
static void session_app_read(void);  /* takes some of that output, and draws nothing */
static void session_app_shown(void); /* the screen is open again: draws the whole page and refreshes it with a flash */

static int session_listen = -1;      /* the socket where the next front asks; -1: no session, the app ends when he leaves it */
static struct sockaddr_un session_at; /* its address */

static void session_timeout(int s, int which, int seconds) {
    struct timeval t = {seconds, 0}; /* 0: none */
    setsockopt(s, SOL_SOCKET, which, &t, sizeof t);
}
/* The next byte from the other side; -1 when it has gone, -2 when it does not answer in time. */
static int session_byte(int s) {
    unsigned char c;
    ssize_t n;
    while ((n = read(s, &c, 1)) < 0 && errno == EINTR) {}
    return n == 1 ? c : n < 0 && errno == EAGAIN ? -2 : -1;
}
static int session_send(int s, int byte) {
    unsigned char c = (unsigned char)byte;
    return write(s, &c, 1) == 1 ? 0 : -1;
}

/* SESSION_SHOW and the standard streams: from the front... */
typedef union { struct cmsghdr h; char room[CMSG_SPACE(3 * sizeof(int))]; } session_streams;
static int session_ask(int s) {
    static const int streams[3] = {0, 1, 2};
    char what = SESSION_SHOW;
    session_streams c;
    struct iovec v = {&what, 1};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = &c, .msg_controllen = CMSG_SPACE(sizeof streams)};
    memset(&c, 0, sizeof c);
    c.h.cmsg_len = CMSG_LEN(sizeof streams), c.h.cmsg_level = SOL_SOCKET, c.h.cmsg_type = SCM_RIGHTS;
    memcpy(CMSG_DATA(&c.h), streams, sizeof streams);
    return sendmsg(s, &m, 0) == 1 ? 0 : -1;
}
/* ...and in the session, which uses them from now on. */
static int session_asked(int s) {
    int streams[3];
    char what = 0;
    session_streams c;
    struct iovec v = {&what, 1};
    struct msghdr m = {.msg_iov = &v, .msg_iovlen = 1, .msg_control = &c, .msg_controllen = sizeof c};
    memset(&c, 0, sizeof c);
    if (recvmsg(s, &m, 0) != 1 || m.msg_controllen < CMSG_LEN(sizeof streams) || c.h.cmsg_type != SCM_RIGHTS || c.h.cmsg_len != CMSG_LEN(sizeof streams)) return -1;
    memcpy(streams, CMSG_DATA(&c.h), sizeof streams);
    for (int i = 0; i < 3; i++) if (streams[i] < 3) {
        int fd = fcntl(streams[i], F_DUPFD, 3);
        if (fd < 0) { for (int k = 0; k < 3; k++) if (streams[k] > 2) close(streams[k]); return -1; }
        streams[i] = fd;
    }
    for (int i = 0; i < 3; i++) dup2(streams[i], i);
    for (int i = 0; i < 3; i++) if (streams[i] > 2) close(streams[i]);
    return what == SESSION_SHOW ? 0 : -1;
}

/* ---- the session ------------------------------------------------------------------------------------------------ */

/* Lets go of the front: first of its streams, so that nothing of it is in use any more when it ends. */
static void session_dismiss(int code) {
    int null = open("/dev/null", O_RDWR);
    fflush(stdout);
    if (null >= 0) {
        for (int i = 0; i < 3; i++) dup2(null, i);
        if (null > 2) close(null);
    }
    if (code != INK_FRONT_GONE) session_send(ink_front, code);
    close(ink_front), ink_front = -1;
}
/* The session is over. The socket's name goes first: once the socket itself has closed, a front may make a new one there. */
static void session_close(void) {
    unlink(session_at.sun_path);
    close(session_listen), session_listen = -1;
}

static void session_put_down(void) {
    ink_forget();
    if (fb_map) munmap(fb_map, fb_len), fb_map = 0, fb = 0;
    if (fbfd >= 0) close(fbfd), fbfd = -1;
    if (touchfd >= 0) close(touchfd), touchfd = -1;
    if (keyfd >= 0) close(keyfd), keyfd = -1;
}
/* A front asks. Returns 1 when the app is on the screen again. */
static int session_show(void) {
    int s = accept(session_listen, 0, 0);
    if (s < 0) return 0;
    ink_front = s;
    session_timeout(s, SO_RCVTIMEO, 1); /* it has sent its byte, or it is no front of ours */
    if (session_asked(s) || session_send(s, SESSION_SHOW)) { session_dismiss(INK_FRONT_GONE); return 0; }
    if (fb_open()) { session_put_down(), session_dismiss(1); return 0; } /* 1: as an app that finds no screen at its start */
    input_open();
    idle_touch();
    session_app_shown();
    return 1;
}

/* Every way out of the app, with the exit code for the front. Returns 1 once the app shows again: it goes on, with no
 * finger down and nothing pressed. Returns 0 when the app must end, because there is no session, its program has ended
 * (also while hidden), or the Kindle restarts or goes off (10, 11, 12); the front has its code by then. */
static int session_hide(int code) {
    if (session_listen < 0) return 0;
    int over = session_app_fd() < 0 || (code >= 10 && code <= 12);
    session_put_down();
    if (over) session_close();
    session_dismiss(code);
    while (!over) {
        struct pollfd p[2] = {{session_listen, POLLIN, 0}, {session_app_fd(), POLLIN, 0}};
        if (ink_sys_poll(p, 2, -1) <= 0) continue;
        if (p[1].revents) session_app_read();
        if (session_app_fd() < 0) session_close(), over = 1;
        else if (p[0].revents && session_show()) return 1;
    }
    return 0;
}

/* ---- the front -------------------------------------------------------------------------------------------------- */

/* Is this session's program older than the one on the disk, and is nothing running in its shell? Then a fresh start loses nothing but
 * old lines on the screen. (20 Dec 2026: a Terminal of 10:44 was shown again and again, hours after better ones had been installed.) */
static int session_outdated(int pid) {
    const char *proc = getenv("SESSION_PROC"), *gone = " (deleted)"; /* the tests have a /proc of their own */
    char at[300], to[300], mine[300]; int n, kids[64], many = 0, busy = 0, seen[2048][2], all = 0;
    if (!proc) proc = "/proc";
    snprintf(at, sizeof at, "%s/%d/exe", proc, pid);
    if ((n = readlink(at, to, sizeof to - 1)) < 0) return 0;
    to[n] = 0;
    snprintf(at, sizeof at, "%s/self/exe", proc);
    if ((n = readlink(at, mine, sizeof mine - 1 - strlen(gone))) < 0) return 0;
    strcpy(mine + n, gone);
    if (strcmp(to, mine)) return 0; /* the number may have gone to a program of another kind */
    DIR *d = opendir(proc);
    if (!d) return 0;
    for (struct dirent *e; (e = readdir(d));) {
        char line[400]; int id = atoi(e->d_name), up = 0; FILE *f;
        if (id < 2) continue;
        if (all == 2048) { busy = 1; break; }
        snprintf(at, sizeof at, "%s/%d/stat", proc, id);
        if (!(f = fopen(at, "r"))) continue;
        char *end = fgets(line, sizeof line, f) ? strrchr(line, ')') : 0; /* its name may hold anything */
        fclose(f);
        if (!end || sscanf(end + 1, " %*c %d", &up) != 1) continue;
        seen[all][0] = id, seen[all++][1] = up;
        if (up == pid && many < 64) kids[many++] = id;
    }
    closedir(d);
    for (int i = 0; i < all; i++) for (int k = 0; k < many; k++) busy |= seen[i][1] == kids[k];
    return !busy && many < 64;
}
static void session_end_outdated(int lock) {
    char pid[16] = ""; int p;
    if (pread(lock, pid, sizeof pid - 1, 0) <= 0 || (p = atoi(pid)) <= 1 || !session_outdated(p)) return;
    kill(p, SIGTERM); /* its shell hears that its terminal has gone */
    for (int i = 0; i < 50 && kill(p, 0) == 0; i++) usleep(20000);
    if (kill(p, 0) == 0) kill(p, SIGKILL), usleep(50000);
}

/* The pid still runs the program we are, perhaps with its old file unlinked. */
static int session_same_exe(int pid) {
    const char *proc = getenv("SESSION_PROC");
    char at[300], to[300], mine[300];
    int n;
    if (!proc) proc = "/proc";
    snprintf(at, sizeof at, "%s/self/exe", proc);
    if ((n = readlink(at, mine, sizeof mine - 1)) < 0) return 1; /* no /proc here (the Mac's stand-in): it cannot tell, so as before */
    mine[n] = 0;
    snprintf(at, sizeof at, "%s/%d/exe", proc, pid);
    if ((n = readlink(at, to, sizeof to - 1)) < 0) return 0;
    to[n] = 0;
    n = (int)strlen(mine);
    return !strcmp(to, mine) || (strncmp(to, mine, (size_t)n) == 0 && !strcmp(to + n, " (deleted)"));
}

/* Asks the session that listens there to show itself, and waits until he leaves the app. Returns the exit code, or -1 if
 * there is no session (any more). lock: the open lock file. */
static int session_front(int lock) {
    session_end_outdated(lock);
    int s = socket(AF_UNIX, SOCK_STREAM, 0), code = -1, answer;
    if (s < 0) return -1;
    session_timeout(s, SO_SNDTIMEO, SESSION_PATIENCE), session_timeout(s, SO_RCVTIMEO, SESSION_PATIENCE);
    if (connect(s, (struct sockaddr *)&session_at, sizeof session_at) == 0 && session_ask(s) == 0) {
        if ((answer = session_byte(s)) == SESSION_SHOW) {
            session_timeout(s, SO_RCVTIMEO, 0);
            code = session_byte(s);
            if (code < 0) code = 0; /* the session died on the screen */
        } else if (answer == -2) { /* it hangs. It must not come back later, when another one has the screen */
            char pid[16] = "";
            if (pread(lock, pid, sizeof pid - 1, 0) > 0 && atoi(pid) > 1 && session_same_exe(atoi(pid))) kill(atoi(pid), SIGKILL);
        }
    }
    close(s);
    return code;
}

/* Starts a session: an own process with an own session id, which is no child of the launcher's. Returns 1 in the session, 0 in
 * the front, -1 if it cannot be. *s = the socket between the two. */
static int session_fork(int lock, int *s) {
    int pair[2], status = -1;
    unlink(session_at.sun_path); /* nobody answered there */
    if ((session_listen = socket(AF_UNIX, SOCK_STREAM, 0)) < 0) return -1;
    if (bind(session_listen, (struct sockaddr *)&session_at, sizeof session_at) || listen(session_listen, 4) || socketpair(AF_UNIX, SOCK_STREAM, 0, pair)) return -1;
    pid_t p = fork();
    if (p == 0) {
        char pid[16];
        setsid();
        if ((p = fork())) _exit(p < 0); /* init takes care of the session's end */
        int n = snprintf(pid, sizeof pid, "%d\n", (int)getpid());
        if (ftruncate(lock, 0) || pwrite(lock, pid, n, 0) != n) {} /* only wanted if the session ever hangs */
        close(lock), close(pair[0]);
        *s = pair[1];
        return 1;
    }
    if (p > 0) waitpid(p, &status, 0);
    close(pair[1]);
    *s = pair[0];
    if (status) { int e = errno; close(pair[0]); errno = e; return -1; }
    close(session_listen), session_listen = -1;
    return 0;
}

/* Call it first in main(). It returns in the process that is to run the app; a front ends in here. name: for the files. */
static void session_begin(const char *name) {
    const char *dir = getenv("INK_SESSION_DIR");
    char lockfile[sizeof session_at.sun_path];
    int fd, lock = -1, s = -1, role = -1;
    while ((fd = open("/dev/null", O_RDWR)) >= 0 && fd < 3) {} /* the standard streams must be open: they are handed on */
    if (fd >= 0) close(fd);
    signal(SIGPIPE, SIG_IGN); /* the other side may be gone at any moment */
    if (!dir || !*dir) dir = SESSION_DIR;
    session_at.sun_family = AF_UNIX;
    errno = ENAMETOOLONG;
    if (snprintf(session_at.sun_path, sizeof session_at.sun_path, "%s/%s.sock", dir, name) < (int)sizeof session_at.sun_path &&
        snprintf(lockfile, sizeof lockfile, "%s/%s.lock", dir, name) < (int)sizeof lockfile &&
        (mkdir(dir, 0700) == 0 || errno == EEXIST) && chmod(dir, 0700) == 0 && (lock = open(lockfile, O_RDWR | O_CREAT, 0600)) >= 0) {
        if (flock(lock, LOCK_EX | LOCK_NB)) {
            if (errno == EWOULDBLOCK) exit(0); /* the app is on the screen already */
        } else {
            int code = session_front(lock);
            if (code >= 0) exit(code);
            role = session_fork(lock, &s);
        }
    }
    if (role == 0) {
        int code = session_byte(s);
        exit(code < 0 ? 0 : code); /* 0: it died */
    }
    if (role > 0) { ink_front = s, ink_hide = session_hide; return; }
    fprintf(stderr, "%s: no session in %s (%s): it ends when you leave it\n", name, dir, strerror(errno));
    if (session_listen >= 0) session_close();
    if (lock >= 0) close(lock);
}
#endif
