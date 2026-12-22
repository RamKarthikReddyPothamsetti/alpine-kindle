/* touch_dev.c: see touch_dev.h. */
#define _GNU_SOURCE
#include "touch_dev.h"
#include <string.h>
#ifdef __linux__
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <stdio.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#ifndef input_event_sec
#define input_event_sec time.tv_sec
#define input_event_usec time.tv_usec
#endif
#else
enum { EV_SYN = 0, EV_ABS = 3, SYN_REPORT = 0, SYN_DROPPED = 3, ABS_MT_SLOT = 0x2f, ABS_MT_POSITION_X = 0x35, ABS_MT_POSITION_Y = 0x36, ABS_MT_TRACKING_ID = 0x39 };
#endif

static void add(touch_dev *d, int what, touch_raw r) {
    int at = (d->from + d->n) % TOUCH_DEV_QUEUE;
    d->q[at].what = what, d->q[at].r = r, d->n++;
}
/* The finger in this slot as it is now: a landing or a move. */
static void place(touch_dev *d, int i, double ms) {
    if (!d->s[i].down || !d->s[i].fresh || !d->s[i].know_x || !d->s[i].know_y) return;
    d->s[i].fresh = 0, d->s[i].told = 1;
    add(d, TOUCH_DEV_RAW, (touch_raw){ms, i, 1, d->s[i].x, d->s[i].y});
}
static void lifted(touch_dev *d, int i, double ms) {
    place(d, i, ms);
    if (d->s[i].told) add(d, TOUCH_DEV_RAW, (touch_raw){ms, i, 0, d->s[i].x, d->s[i].y});
    d->s[i].down = d->s[i].told = d->s[i].fresh = 0;
}
void touch_dev_start(touch_dev *d, int w, int h, int x0, int x1, int y0, int y1) {
    memset(d, 0, sizeof *d);
    d->fd = -1, d->w = w, d->h = h, d->x0 = x0, d->x1 = x1 > x0 ? x1 : x0 + 1, d->y0 = y0, d->y1 = y1 > y0 ? y1 : y0 + 1;
}
void touch_dev_take(touch_dev *d, int type, int code, int value, double ms) {
    if (type == EV_SYN && code == SYN_DROPPED) {
        for (int i = 0; i < TOUCH_SLOTS; i++) d->s[i].down = d->s[i].told = d->s[i].fresh = 0; /* a lift may be among what is missing */
        d->from = d->n = 0, d->skip = 1;
        add(d, TOUCH_DEV_LOST, (touch_raw){.ms = ms});
        return;
    }
    if (d->skip) { /* the rest of a report whose beginning is missing */
        if (type == EV_ABS && code == ABS_MT_SLOT) d->slot = value;
        if (type == EV_SYN && code == SYN_REPORT) d->skip = 0;
        return;
    }
    if (type == EV_SYN && code == SYN_REPORT) { for (int i = 0; i < TOUCH_SLOTS; i++) place(d, i, ms); return; } /* only now is a place complete */
    if (type != EV_ABS) return;
    if (code == ABS_MT_SLOT) { d->slot = value; return; }
    if (d->slot < 0 || d->slot >= TOUCH_SLOTS) return;
    int i = d->slot;
    if (code == ABS_MT_TRACKING_ID) {
        if (d->s[i].down) lifted(d, i, ms); /* also a new number while it is down: its lift got lost */
        /* A finger that lands exactly where the last one of this slot lifted sends no place: the old one is it. */
        if (value >= 0) d->s[i].down = d->s[i].fresh = 1;
    } else if (code == ABS_MT_POSITION_X) d->s[i].x = (value - d->x0) * (d->w - 1) / (d->x1 - d->x0), d->s[i].know_x = d->s[i].fresh = 1;
    else if (code == ABS_MT_POSITION_Y) d->s[i].y = (value - d->y0) * (d->h - 1) / (d->y1 - d->y0), d->s[i].know_y = d->s[i].fresh = 1;
}
static int pop(touch_dev *d, touch_raw *r) {
    int what = d->q[d->from].what;
    *r = d->q[d->from].r;
    d->from = (d->from + 1) % TOUCH_DEV_QUEUE, d->n--;
    return what;
}

#ifdef __linux__
static double clock_ms(int which) {
    struct timespec t;
    clock_gettime(which, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
int touch_dev_open(touch_dev *d, const char *path, int w, int h) {
    struct input_absinfo x, y, s = {0};
    char name[32];
    int fd = -1, steady = 0;
    for (int i = 0; i < 16 && fd < 0; i++) {
        snprintf(name, sizeof name, "/dev/input/event%d", i);
        fd = open(path ? path : name, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd >= 0 && (ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &x) < 0 || x.maximum <= x.minimum || ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &y) < 0)) close(fd), fd = -1;
        if (path) break;
    }
    if (fd < 0) return -1;
    touch_dev_start(d, w, h, x.minimum, x.maximum, y.minimum, y.maximum);
    d->fd = fd;
    if (ioctl(fd, EVIOCGABS(ABS_MT_SLOT), &s) == 0) d->slot = s.value;
#ifdef EVIOCSCLOCKID
    steady = CLOCK_MONOTONIC;
    d->steady = ioctl(fd, EVIOCSCLOCKID, &steady) == 0; /* newer kernels only; without it see touch_dev_next */
#endif
#ifdef EVIOCGMTSLOTS
    /* Where the last fingers were before we came. Newer kernels only; without it the first tap in a slot can get lost if it lands where the last one lifted. */
    struct { __u32 code; __s32 v[TOUCH_SLOTS]; } m;
    memset(&m, 0, sizeof m), m.code = ABS_MT_POSITION_X;
    int n = ioctl(fd, EVIOCGMTSLOTS(sizeof m), &m) < 0 ? 0 : s.maximum + 1 < TOUCH_SLOTS ? s.maximum + 1 : TOUCH_SLOTS;
    for (int i = 0; i < n; i++) d->slot = i, touch_dev_take(d, EV_ABS, ABS_MT_POSITION_X, m.v[i], 0);
    memset(&m, 0, sizeof m), m.code = ABS_MT_POSITION_Y;
    if (n && ioctl(fd, EVIOCGMTSLOTS(sizeof m), &m) < 0) n = 0;
    for (int i = 0; i < n; i++) d->slot = i, touch_dev_take(d, EV_ABS, ABS_MT_POSITION_Y, m.v[i], 0);
    d->slot = s.value;
#endif
    return fd;
}
int touch_dev_next(touch_dev *d, touch_raw *r) {
    while (!d->n) {
        struct input_event e; /* one at a time: a few dozen a second, and nothing is ever left between two buffers */
        long got = read(d->fd, &e, sizeof e);
        if (got != (long)sizeof e) return got < 0 && (errno == EAGAIN || errno == EINTR) ? TOUCH_DEV_NONE : TOUCH_DEV_GONE;
        double now = clock_ms(CLOCK_MONOTONIC), ms = e.input_event_sec * 1e3 + e.input_event_usec / 1e3;
        if (!d->steady) ms += now - clock_ms(CLOCK_REALTIME); /* the wall clock's stamp; if that clock was just set, the limits below hold */
        if (ms > now) ms = now;
        if (ms < d->last) ms = d->last;
        d->last = ms;
        touch_dev_take(d, e.type, e.code, e.value, ms);
        if (d->skip && e.type == EV_SYN && e.code == SYN_DROPPED) {
            struct input_absinfo s;
            if (ioctl(d->fd, EVIOCGABS(ABS_MT_SLOT), &s) == 0) d->slot = s.value;
        }
    }
    return pop(d, r);
}
void touch_dev_close(touch_dev *d) { if (d->fd >= 0) close(d->fd); d->fd = -1; }
#else
int touch_dev_open(touch_dev *d, const char *path, int w, int h) { (void)path; touch_dev_start(d, w, h, 0, w - 1, 0, h - 1); return -1; }
int touch_dev_next(touch_dev *d, touch_raw *r) { return d->n ? pop(d, r) : TOUCH_DEV_NONE; }
void touch_dev_close(touch_dev *d) { d->fd = -1; }
#endif
