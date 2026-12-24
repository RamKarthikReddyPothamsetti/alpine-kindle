/* Tests of apps/live.h alone: reconnect waits and a broken line (no SIGPIPE).  Built and run by test_fixes.py. */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>

enum { W = 1072, H = 1448, PITCH = 1088, WHITE = 255, WF_DU = 1, WF_A2 = 2, WF_GC16 = 3 };
struct mxcfb_rect { unsigned top, left, width, height; };
struct mxcfb_update_data { struct mxcfb_rect region; int waveform; unsigned marker; int hist_bw, hist_gray, temp; };
#define MXCFB_SEND_UPDATE 1
#define MXCFB_WAIT_FOR_UPDATE_COMPLETE 2
#define PANEL_SENSOR "/nonexistent"
static unsigned char fb_buf[PITCH * H], *fb = fb_buf;
static int ink_off = 40, fbfd = -1;
static unsigned marker;

static int fake_ioctl(int fd, unsigned long req, void *p) { (void)fd; (void)req; (void)p; return 0; }
static int panel_dark;
static void panel_sent(int x, int y, int w, int h, int fast, int full, double now) { (void)x; (void)y; (void)w; (void)h; (void)fast; (void)full; (void)now; }
static void idle_touch(void) {}
static void ink_note_inv(int x, int y, int w, int h, int dark) { (void)x; (void)y; (void)w; (void)h; (void)dark; }

static double fake_ms;
static int fake_clock_gettime(clockid_t id, struct timespec *t) {
    (void)id;
    t->tv_sec = (time_t)(fake_ms / 1000.0);
    t->tv_nsec = (long)((fake_ms / 1000.0 - (double)t->tv_sec) * 1e9);
    return 0;
}
#define ioctl fake_ioctl
#define clock_gettime fake_clock_gettime
#include "../live.h"
#undef ioctl
#undef clock_gettime

static int bad;

static void ok(int cond, const char *what) {
    if (!cond) { bad++; printf("FAILED: %s\n", what); }
}

static void pump_fail(void) {
    for (int i = 0; i < 2000 && live_fd >= 0; i++) {
        if (!live_joining) break; /* connected when the port was meant to be closed */
        struct pollfd p = {live_fd, POLLOUT, 0};
        poll(&p, 1, 20);
        live_turn();
    }
}

static void test_backoff(void) {
    int s = socket(AF_INET, SOCK_STREAM, 0);
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    socklen_t al = sizeof a;
    bind(s, (struct sockaddr *)&a, sizeof a);
    getsockname(s, (struct sockaddr *)&a, &al);
    close(s);
    char port[16];
    snprintf(port, sizeof port, "%d", ntohs(a.sin_port));
    setenv("INK_LIVE_PORT", port, 1);

    live_place = (typeof(live_place)){32, 200, 640, 360};
    live_on = 1;
    fake_ms = 0;
    live_open();
    pump_fail();
    ok(live_fd < 0, "first connect fails");
    ok(fabs((live_try - fake_ms) - 3000) < 1, "wait after first failure is 3 s");

    static const int waits[] = {6000, 15000, 30000, 30000};
    for (int i = 0; i < 4; i++) {
        double at = live_try;
        fake_ms = at - 1;
        live_turn();
        ok(live_fd < 0 && fabs((live_try - fake_ms) - 1) < 1, "no attempt before the wait ends");
        fake_ms = at;
        live_turn();
        pump_fail();
        ok(live_fd < 0, "scheduled attempt fails");
        ok(fabs((live_try - fake_ms) - waits[i]) < 1, "next wait follows 3, 6, 15, 30, 30 s");
    }

    fake_ms += 4000;
    double before = live_try - fake_ms;
    live_box(32, 200, 640, 360);
    pump_fail();
    ok(live_fd < 0, "live_box tries at once and fails");
    ok(fabs((live_try - fake_ms) - 3000) < 1 && before > 3000, "live_box resets the wait to 3 s");
}

static void test_sigpipe(void) {
    signal(SIGPIPE, SIG_DFL);
    int lfd = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(lfd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in a = {.sin_family = AF_INET, .sin_addr.s_addr = htonl(INADDR_LOOPBACK)};
    socklen_t al = sizeof a;
    bind(lfd, (struct sockaddr *)&a, sizeof a);
    getsockname(lfd, (struct sockaddr *)&a, &al);
    listen(lfd, 1);
    char port[16];
    snprintf(port, sizeof port, "%d", ntohs(a.sin_port));
    setenv("INK_LIVE_PORT", port, 1);

    live_place.w = 0;
    live_on = 1;
    fake_ms = 0;
    live_open();
    for (int i = 0; i < 200 && live_fd >= 0 && live_joining; i++) {
        struct pollfd p = {live_fd, POLLOUT, 0};
        poll(&p, 1, 20);
        live_turn();
    }
    ok(live_fd >= 0 && !live_joining, "connected to the test listener");
    int cfd = accept(lfd, 0, 0);
    ok(cfd >= 0, "listener accepted the second end");
    struct linger lg = {1, 0};
    setsockopt(cfd, SOL_SOCKET, SO_LINGER, &lg, sizeof lg);
    close(cfd);
    close(lfd);
    usleep(50000);
    live_say("state 1 2 3\n");
    usleep(10000);
    live_say("state 1 2 3\n");
    ok(live_fd < 0, "a broken line hangs up without killing the app");
}

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "backoff")) test_backoff();
    else if (!strcmp(argv[1], "sigpipe")) test_sigpipe();
    else return 2;
    if (bad) { printf("%d failed\n", bad); return 1; }
    printf("%s ok\n", argv[1]);
    return 0;
}
