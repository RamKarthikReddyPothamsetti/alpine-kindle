/* desk: our Home, the house cut open (SPEC.md section 0, nos. 79 to 81). Each room is an app. Started from an Inkwell icon, so
 * Inkwell's home screen waits and does not draw over it.
 *
 * house.h puts the page together and moves its pieces: once, within ten seconds, when he comes Home; then it stands still,
 * and now and then one piece moves. shell.h, which every app of ours shares, does the rest: the top bar, the Control
 * Panel and the Glance sheet that a swipe down from the top opens, screenshots, and the gestures that go Home.
 *
 * Refresh rule (measured with him, NOTES.md section 20): the fast mode (A2) for what moves and for a page change, a full
 * flash (GC16) for every FLASH_EVERY-th change, after an app, and around sleep.
 *
 * The power button, the panel's Sleep button and 15 minutes without a touch put the Kindle to sleep (not those minutes
 * while the cable is in). "more" leads to the other apps, and there to Inkwell's own home screen. */
#pragma STDC FP_CONTRACT OFF /* the drawing must round exactly as the design's JavaScript does: no fused multiply-add */
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef DESK_TEST
#define SH_RULES_ONLY /* the tests need only the bar's and the panel's pure rules */
#elif defined DESK_SIM
#define SH_STANDIN /* sim.h stands in for the Kindle's clocks, battery, light, Wi-Fi and sleep */
#endif
#include "panel.h"
#include "shell.h" /* the top bar and the Control Panel */
#include "house.h"

#define W 1072
#define H 1448
#define ROW (W / 8)
#define PIC (ROW * H)
#define PIECE_MS 20000 /* at rest one piece moves after 20 to 40 s, until STILL_MS without a touch */
#define STILL_MS (15 * 60 * 1000)
#define WOKE_MS 1500 /* the press that woke the Kindle may arrive this late: it is no new press */
#define FLASH_EVERY 12
#define IDLE_MS (15 * 60 * 1000)
#define GUARD_MS 200  /* a tap this soon after a page came up cannot be an answer to it: nobody reacts that fast */
#define REPEAT_MS 400 /* ...and for a tap in the same spot as the one before, wait longer: it is an impatient repeat */
#define REPEAT_DOTS 60 /* "the same spot": within about 5 mm */

/* ---- what a tap means (also built on the Mac for tests) ---------------------- */

enum { HOME, ASLEEP, PICS };
static const char *const pic_name[PICS] = {"home", "asleep"};

enum { ACT_NONE, ACT_WEB, ACT_AI, ACT_BOOKS, ACT_NOTES, ACT_TERMINAL, ACT_FILES, ACT_SETTINGS, ACT_MORE, ACTS };
static const char *const act_name[ACTS] = {"none", "Web", "Sonnet", "Books", "Notes", "Terminal", "Files", "Settings", "more"};

static int is_home(int pic) { return pic == HOME; }

/* x, y in screen dots. The rooms (house_places.h) carry the names of act_name. */
static int action_at(int pic, int x, int y) {
    for (int i = 0; is_home(pic) && i < (int)(sizeof house_rooms / sizeof *house_rooms); i++) {
        if (x < house_rooms[i].x || x >= house_rooms[i].x + house_rooms[i].w || y < house_rooms[i].y || y >= house_rooms[i].y + house_rooms[i].h) continue;
        for (int a = 1; a < ACTS; a++) if (!strcmp(act_name[a], house_rooms[i].name)) return a;
    }
    return ACT_NONE;
}
static int local_minute(long long utc_seconds, int tz_min) { return sh_local_minute(utc_seconds, tz_min); }

/* Decides between the fast mode and a full flash for one change of picture.
 * *since counts the fast changes since the last flash. */
static int wants_flash(int from, int to, int *since) {
    (void)from, (void)to;
    if (*since + 1 >= sh_flash_every(FLASH_EVERY)) { *since = 0; return 1; }
    ++*since;
    return 0;
}

enum { DU = 1, GC16 = 2, A2 = 4 }; /* the screen's modes: full quality, and fast black-and-white */

/* What a finger did, or the power button: input_next() gives these one by one, in
 * the order they happened. LOST: the kernel dropped records, so no finger that
 * was on the glass can be trusted to be there still. */
enum { NOTHING, DOWN, MOVE, UP, LOST, POWER };
typedef struct { int what, slot, x, y; double when; } report; /* x, y in screen dots; when in ms */

/* ---- reading the touch panel's records (also built on the Mac for tests) ----- */

/* The kernel's 16-byte record. Spelled out because the C library's own version
 * can have 64-bit times. */
struct record { uint32_t sec, usec; uint16_t type, code; int32_t value; };
_Static_assert(sizeof(struct record) == 16, "input record");
enum { R_SYN = 0, R_ABS = 3, R_REPORT = 0, R_DROPPED = 3, R_SLOT = 0x2f, R_X = 0x35, R_Y = 0x36, R_ID = 0x39, SLOTS = 16 };

/* The panel reports each finger in its own "slot", and leaves out a coordinate
 * that has not changed since that finger's last report. So the last place of
 * every finger is kept. */
typedef struct {
    int xmin, xmax, ymin, ymax; /* the panel's own range */
    int slot;                   /* the finger the next records are about; -1 = one we do not keep */
    int x[SLOTS], y[SLOTS];     /* in screen dots */
    int known[SLOTS];           /* 1: x is known, 2: y is known */
    int down[SLOTS];            /* 1 while that finger touches the glass */
    int reach[SLOTS];           /* the lowest place (largest y) it reached while down */
    int landed;                 /* the finger that came down in this report, or -1 */
    int last;                   /* the finger of the last landing reported, or -1 */
    double landed_at;
    int fresh[SLOTS], moved[SLOTS]; /* it came down, or got a new place, in this report */
    report out[2 * SLOTS];      /* what the fingers did; the reader empties it after every record */
    int outs;
} touch;

static void touch_init(touch *t, int xmin, int xmax, int ymin, int ymax) {
    memset(t, 0, sizeof *t);
    t->xmin = xmin, t->xmax = xmax, t->ymin = ymin, t->ymax = ymax, t->landed = t->last = -1;
}
/* What the app before us last saw of the first finger. A place that we saw ourselves is newer: an app that a swipe
 * ended (Go Home) was gone before that finger lifted. */
static void touch_set(touch *t, int x, int y) {
    if (!(t->known[0] & 1)) t->x[0] = x;
    if (!(t->known[0] & 2)) t->y[0] = y;
    t->known[0] = 3;
}
static void touch_out(touch *t, int what, int s, double when) {
    if (t->outs < (int)(sizeof t->out / sizeof *t->out)) t->out[t->outs++] = (report){what, s, t->x[s], t->y[s], when};
}

/* Feeds n records. Returns 1 if a finger landed at a known place: then *x, *y
 * (screen dots) and *when (ms) are set, for the last one if several landed. What
 * every finger did is added to t->out; a finger that lands at an unknown place is
 * not reported as DOWN. */
static int touch_feed(touch *t, const struct record *r, int n, int *x, int *y, double *when) {
    int got = 0;
    for (int i = 0; i < n; i++) {
        int v = r[i].value, s = t->slot;
        double ms = r[i].sec * 1e3 + r[i].usec / 1e3;
        if (r[i].type == R_ABS && r[i].code == R_SLOT) t->slot = v >= 0 && v < SLOTS ? v : -1;
        else if (r[i].type == R_ABS && s >= 0 && r[i].code == R_X) { t->x[s] = (int)((long long)(v - t->xmin) * (W - 1) / (t->xmax - t->xmin)); t->known[s] |= 1, t->moved[s] = 1; }
        else if (r[i].type == R_ABS && s >= 0 && r[i].code == R_Y) { t->y[s] = (int)((long long)(v - t->ymin) * (H - 1) / (t->ymax - t->ymin)); t->known[s] |= 2, t->moved[s] = 1; }
        else if (r[i].type == R_ABS && s >= 0 && r[i].code == R_ID) {
            if (t->fresh[s] && t->known[s] == 3) touch_out(t, DOWN, s, ms); /* it landed and lifted within one report */
            if (t->down[s]) touch_out(t, UP, s, ms); /* also before a new landing: then its own lift was lost */
            t->down[s] = t->fresh[s] = v >= 0, t->moved[s] = 0;
            if (v >= 0) t->landed = s, t->landed_at = ms, t->reach[s] = -1;
        } else if (r[i].type == R_SYN && r[i].code == R_REPORT) {
            for (int k = 0; k < SLOTS; k++) {
                if (t->down[k] && (t->known[k] & 2) && t->y[k] > t->reach[k]) t->reach[k] = t->y[k];
                if (t->down[k] && t->known[k] == 3 && (t->fresh[k] || t->moved[k])) touch_out(t, t->fresh[k] ? DOWN : MOVE, k, ms);
                t->fresh[k] = t->moved[k] = 0;
            }
            if (t->landed >= 0 && t->known[t->landed] == 3) { *x = t->x[t->landed]; *y = t->y[t->landed]; *when = t->landed_at; t->last = t->landed; got = 1; }
            t->landed = -1;
        } else if (r[i].type == R_SYN && r[i].code == R_DROPPED) {
            /* The kernel's queue overflowed and records are missing: no finger's place can be trusted now,
             * and a swipe or slide in progress is given up. */
            t->landed = -1;
            memset(t->known, 0, sizeof t->known);
            memset(t->down, 0, sizeof t->down);
            memset(t->fresh, 0, sizeof t->fresh);
            touch_out(t, LOST, 0, ms);
        }
    }
    return got;
}

#ifndef DESK_TEST
static void ptr_covered(int top, int bottom); /* the Mac's arrow: a refresh of these rows may have wiped it from the display */
#ifdef DESK_SIM
#define RK_TEST_CLOCK /* the Mac's pipe runs on the stand-in's clock */
#endif
#include "../apps/realkeys.h" /* the Mac's keys and mouse (apps/SPEC-mackeys.md) */
#include "../apps/arrow.h"
static int tx, ty; /* where the tap being handled landed */
static FILE *logf_;

#ifdef DESK_SIM
#include "sim.h" /* the Mac stand-in for the Kindle's screen, touch panel, clock, files and apps */
#else
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

#define LOGFILE "/tmp/desk.log"      /* /tmp is in memory, so this never reaches the drive */
#define TOUCH_STATE "/run/own/touch" /* Inkwell's apps hand the last finger position on here */

/* ---- screen (as in lab.c) ---------------------------------------------------- */

struct update { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; };
_Static_assert(sizeof(struct update) == 72, "the PW3 kernel wants 72 bytes");
#define SEND_UPDATE 0x4048462Eu
#define WAIT_UPDATE 0xC008462Fu
#define WAIT_TAKEN 0x40044637u

static int fbfd, pitch;
static uint8_t *fb;
static uint32_t marker = 70000;

static int screen_open(void) {
    char s[64] = "";
    int fd = open("/sys/class/graphics/fb0/stride", O_RDONLY);
    if (fd < 0 || read(fd, s, sizeof s - 1) <= 0) return -1;
    close(fd);
    pitch = atoi(s);
    fbfd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (fbfd < 0 || pitch < W) return -1;
    fb = mmap(0, pitch * H, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    if (fb == MAP_FAILED) return -1;
    panel_start(fb, pitch, W, H);
    return 0;
}
static double screen_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
/* Refreshes the screen rows top .. top + height - 1 and waits until it is done. */
static void update(int wave, int full, int top, int height) {
    struct update u = {.top = top, .width = W, .height = height, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = GC16, .temp = panel_temp(), .flags = sh_dark_flags()};
    uint32_t w[2] = {marker, 0};
    if (ioctl(fbfd, SEND_UPDATE, &u) < 0) perror("desk: send update");
    else {
        sh_inv_note(0, top, W, height, (u.flags & 1) != 0);
        panel_dark = u.flags & 1, panel_sent(0, top, W, height, wave == A2, full, screen_ms());
        if (ioctl(fbfd, WAIT_UPDATE, w) < 0) perror("desk: wait for update");
    }
}
/* For panel_finish() (panel.h): comes back when the driver has taken the dots in, long before the display is done. */
static void finish_send(int x, int y, int w, int h, int a2) {
    ptr_covered(y, y + h - 1);
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = a2 ? A2 : DU, .marker = ++marker, .hist_bw = 1, .hist_gray = GC16, .temp = panel_temp(), .flags = sh_dark_flags()};
    uint32_t m = marker, all[2] = {marker, 0};
    if (ioctl(fbfd, SEND_UPDATE, &u) < 0) perror("desk: send update");
    else if (ioctl(fbfd, WAIT_TAKEN, &m) < 0) ioctl(fbfd, WAIT_UPDATE, all);
}
/* A box, fast mode, and back as soon as the driver has the dots: for the Mac's arrow, which is in the frame buffer only for that long. */
static void update_box(int x, int y, int w, int h, int wave) {
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = 0, .marker = ++marker, .hist_bw = 1, .hist_gray = GC16, .temp = panel_temp(), .flags = sh_dark_flags()};
    uint32_t m = marker, all[2] = {marker, 0};
    if (ioctl(fbfd, SEND_UPDATE, &u) < 0) perror("desk: send update");
    else {
        sh_inv_note(x, y, w, h, (u.flags & 1) != 0);
        if (ioctl(fbfd, WAIT_TAKEN, &m) < 0) ioctl(fbfd, WAIT_UPDATE, all);
    }
}
static void refresh(int wave, int full) { update(wave, full, 0, H); }
/* A box of the house that has changed for good (unlike the arrow's: panel.h must know it). */
static void update_piece(int x, int y, int w, int h) { update_box(x, y, w, h, A2), panel_dark = sh_dark_flags() != 0, panel_sent(x, y, w, h, 1, 0, screen_ms()); }
static void pause_ms(double ms) { if (ms > 0) usleep((useconds_t)(ms * 1000)); }
/* Only some rows, in the fast mode. what names them in the Mac's test output. */
static void refresh_part(int top, int bottom, const char *what) { (void)what; update(A2, 0, top, bottom - top + 1); }

/* ---- touch and the power button ---------------------------------------------- */

static int touchfd = -1, keyfd = -1;
static touch panel;

static void touch_state_read(void) {
    int x, y;
    FILE *f = fopen(TOUCH_STATE, "r");
    if (!f) return;
    if (fscanf(f, "%d %d", &x, &y) == 2) touch_set(&panel, x, y);
    fclose(f);
}
static void touch_state_write(void) {
    FILE *f = panel.known[0] == 3 ? fopen(TOUCH_STATE, "w") : 0;
    if (f) { fprintf(f, "%d %d\n", panel.x[0], panel.y[0]); fclose(f); }
}
static int input_open(void) {
    for (int n = 0; n < 8; n++) {
        char path[32], name[64] = "";
        struct input_absinfo a, b;
        snprintf(path, sizeof path, "/dev/input/event%d", n);
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) continue;
        ioctl(fd, EVIOCGNAME(sizeof name - 1), name);
        if (touchfd < 0 && !ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &a) && !ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &b) && a.maximum > a.minimum && b.maximum > b.minimum) { touchfd = fd; touch_init(&panel, a.minimum, a.maximum, b.minimum, b.maximum); }
        else if (keyfd < 0 && strstr(name, "onkey")) keyfd = fd;
        else close(fd);
    }
    if (touchfd >= 0) touch_state_read();
    return touchfd < 0 ? -1 : 0;
}

/* The next thing that happened; NOTHING when no more is waiting. The power button comes first. */
static int input_next(report *r) {
    static struct record rec[64];
    static int n, at, out; /* records read; records fed; reports handed out */
    struct record key[16];
    int k, x, y;
    double when;
    *r = (report){0};
    while (keyfd >= 0 && (k = read(keyfd, key, sizeof key)) > 0)
        for (int i = 0; i < k / (int)sizeof *key; i++)
            if (key[i].type == EV_KEY && key[i].code == KEY_POWER && key[i].value == 1) r->what = POWER;
    while (!r->what) {
        if (out < panel.outs) { *r = panel.out[out++]; break; }
        panel.outs = out = 0;
        if (at == n) {
            k = touchfd >= 0 ? read(touchfd, rec, sizeof rec) : 0;
            at = 0, n = k > 0 ? k / (int)sizeof *rec : 0;
            if (!n) break;
        }
        touch_feed(&panel, &rec[at++], 1, &x, &y, &when);
    }
    return r->what;
}
static void input_wait(int ms) {
    struct pollfd p[2] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}};
    /* Nothing has changed for a moment and no finger is down: what the fast mode left pale gets its last pushes (panel.h). */
    static int was;
    int finger = 0;
    for (int i = 0; i < (int)(sizeof panel.down / sizeof *panel.down); i++) finger |= panel.down[i] != 0;
    if (finger || was) panel_hold(screen_ms());
    was = finger;
    double due = finger ? 1e9 : panel_due(screen_ms());
    if (due <= 0) panel_finish(finish_send);
    else if (due < ms) ms = (int)due + 1;
    if (rk_fd() >= 0) { /* the Mac's pipe, when there is one: nothing comes through it unless the Mac is switched over */
        struct pollfd q[3] = {p[0], p[1], {rk_fd(), POLLIN, 0}};
        poll(q, 3, ms);
        return;
    }
    poll(p, 2, ms);
}
static FILE *log_open(void) {
    FILE *f = fopen(LOGFILE, "ae");
    if (f) setvbuf(f, 0, _IOLBF, 0); /* every line reaches the file at once */
    return f;
}

/* ---- being asked to stop, and starting other programs ------------------------ */

static volatile sig_atomic_t stop_flag;
static volatile pid_t child;
static void on_stop(int sig) {
    stop_flag = 1;
    if (child > 0) kill(child, sig); /* an app we started must not be left alone with the screen */
}
static void stop_setup(void) {
    struct sigaction a = {.sa_handler = on_stop}; /* no SA_RESTART: the wait for input ends at once */
    sigemptyset(&a.sa_mask);
    sigaction(SIGTERM, &a, 0), sigaction(SIGINT, &a, 0), sigaction(SIGHUP, &a, 0);
}
static int stop_asked(void) { return stop_flag; }
static int can_run(const char *path) { return access(path, X_OK) == 0; }

/* Starts a program and waits for it, as Inkwell's home screen does. Returns its exit code, or -1. */
static int run_child(const char *cmd) {
    int status = -1;
    sigset_t stops, old;
    sigemptyset(&stops), sigaddset(&stops, SIGTERM), sigaddset(&stops, SIGINT), sigaddset(&stops, SIGHUP);
    sigprocmask(SIG_BLOCK, &stops, &old); /* so a stop cannot fall between starting the app and noting its number */
    pid_t p = fork();
    if (p == 0) { sigprocmask(SIG_SETMASK, &old, 0); execl(cmd, cmd, (char *)0); _exit(127); }
    child = p;
    sigprocmask(SIG_SETMASK, &old, 0);
    if (p > 0) while (waitpid(p, &status, 0) < 0 && errno == EINTR) {}
    child = 0;
    panel_start(fb, pitch, W, H); /* what it left on the screen */
    return p > 0 && WIFEXITED(status) ? WEXITSTATUS(status) : -1;
}
#endif /* the Kindle */

/* ---- the page ---------------------------------------------------------------- */

static void page_rows(int y0, int y1) { for (int y = y0; y < y1; y++) memcpy(fb + (size_t)y * pitch, house_page + (size_t)y * W, W); }

/* ---- the app ----------------------------------------------------------------- */

static int shown = -1, since_flash, last_x = -10000, last_y = -10000;
static double shown_at, active;

/* The clocks are shell.h's (on the Mac, sim.h's). */
static double now_ms(void) { return sh_dev_wall_ms(); }
static double steady_ms(void) { return sh_dev_steady_ms(); }
static long long wall_seconds(void) { return sh_dev_seconds(); }

/* The apps. Our own builds live in /root/apps, each under its name; until one is there, its old place is used:
 * Inkwell's own app, as /etc/own/apps lists it. */
#define OUR_APPS "/root/apps/"
#define EXIT_INKWELL 14 /* apps/more/more.c: he asks for Inkwell's home screen */
#define TERM_SMALL "/root/term-small/term" /* our first Terminal with a shorter keyboard */
static const struct { const char *name, *old; } apps[ACTS] = {[ACT_WEB] = {"web", 0}, [ACT_AI] = {"ai", 0}, [ACT_NOTES] = {"notes", 0}, [ACT_FILES] = {"files", 0}, [ACT_BOOKS] = {"books", "/usr/local/bin/books"}, [ACT_TERMINAL] = {"term", "/usr/local/bin/term"}, [ACT_SETTINGS] = {"settings", "/usr/local/bin/settings"}, [ACT_MORE] = {"more", 0}};
static const char *app_path(int act) {
    static char ours[64];
    snprintf(ours, sizeof ours, OUR_APPS "%s", apps[act].name);
    if (can_run(ours)) return ours;
    if (act == ACT_TERMINAL && can_run(TERM_SMALL)) return TERM_SMALL;
    return apps[act].old && can_run(apps[act].old) ? apps[act].old : 0;
}

static int sheet_up(void);
static double woke = -1e9, next_step, next_piece; /* steady clock */
static int building; /* 1 while the page is drawn on which the clock will be built */
static int drawn; /* what house_page is now: HOME or ASLEEP */

static const char *date_now(void) { static char out[40]; sh_long_date(wall_seconds(), sh_tz(), out); return out; }
static int clock_now(void) { int m = local_minute(wall_seconds(), sh_tz()); return house_time(m / 60, m % 60); }
/* Draws Home at rest, or asleep, with the live top bar. */
static void draw(int pic) {
    clock_now();
    house_draw(pic == ASLEEP, date_now());
    if (building) { /* waking: the clock still lies in pieces */
        house_box b[HOUSE_MOST];
        int n = 0;
        house_clock(0, -1, -1, HP_PILE_BOTH, b, &n);
    }
    drawn = pic;
    page_rows(0, H);
    if (pic != ASLEEP) sh_bar_draw();
    else sh_bar_off(); /* the sleeping screen shows no status: it would go stale */
}
/* Shows a picture, with the live top bar. start is when the finger landed; force asks for a flash. */
static void show(int pic, int force, double start) {
    double t0 = now_ms();
    int flash = wants_flash(shown, pic, &since_flash);
    if (force) flash = 1, since_flash = 0;
    ptr_covered(0, H - 1);
    draw(pic);
    double t1 = now_ms();
    int was_off = sh_dark_off;
    sh_dark_off = pic == ASLEEP; /* the house at night stays as it is */
    refresh(flash ? GC16 : A2, flash);
    sh_dark_off = was_off;
    shown_at = now_ms();
    fprintf(logf_, "show %s flash=%d react=%.0f draw=%.0f screen=%.0f total=%.0f\n", pic_name[pic], flash, t0 - start, t1 - t0, shown_at - t1, shown_at - start);
    fflush(logf_);
    shown = pic;
    next_piece = steady_ms() + PIECE_MS + rand() % PIECE_MS;
}
/* ---- what moves on Home ------------------------------------------------------ */

/* Puts the next picture of the programme on the screen. */
static void house_turn(void) {
    house_box b[HOUSE_MOST];
    int n = house_step(b);
    for (int i = 0; i < n; i++) {
        for (int y = b[i].y; y < b[i].y + b[i].h; y++) memcpy(fb + (size_t)y * pitch + b[i].x, house_page + (size_t)y * W + b[i].x, (size_t)b[i].w);
        ptr_covered(b[i].y, b[i].y + b[i].h - 1);
        update_piece(b[i].x, b[i].y, b[i].w, b[i].h);
    }
}
/* He comes Home: a clean page, then everything moves once. waking: the clock is built first. */
static void home(double start, int waking) {
    building = waking, show(HOME, 1, start), building = 0;
    house_home(waking);
    next_step = steady_ms();
}
/* A minute later: only the digits that changed. */
static void new_minute(void) {
    static uint8_t old[sizeof house_page];
    memcpy(old, house_page, sizeof old);
    if (!clock_now()) return;
    house_draw(0, date_now());
    int l = W, t = H, right = -1, u = -1;
    for (int y = SH_BAR_ROWS; y < H; y++) {
        const uint8_t *a = old + (size_t)y * W, *b = house_page + (size_t)y * W;
        if (!memcmp(a, b, W)) continue;
        int i = 0, j = W - 1;
        while (a[i] == b[i]) i++;
        while (a[j] == b[j]) j--;
        l = i < l ? i : l, right = j > right ? j : right, t = y < t ? y : t, u = y;
    }
    if (u < 0) return;
    l &= ~7, right |= 7;
    for (int y = t; y <= u; y++) memcpy(fb + (size_t)y * pitch + l, house_page + (size_t)y * W + l, (size_t)(right - l + 1));
    ptr_covered(t, u), update_piece(l, t, right - l + 1, u - t + 1);
}
/* In how many ms home_tick() has something to do. */
static double home_wait(void) {
    if (!is_home(shown) || sheet_up()) return 1000;
    return (house_moves() ? next_step : next_piece) - steady_ms();
}
static void home_tick(void) {
    double now = steady_ms();
    if (!is_home(shown) || sheet_up()) return;
    if (house_moves()) {
        if (now < next_step) return;
        next_step = now - next_step > HOUSE_MS ? now + HOUSE_MS : next_step + HOUSE_MS; /* late: the pace goes on from here */
        house_turn();
        if (!house_moves()) next_piece = steady_ms() + PIECE_MS + rand() % PIECE_MS;
        return;
    }
    new_minute();
    if (now < next_piece) return;
    if (now - active > STILL_MS) { next_piece = now + PIECE_MS; return; }
    fprintf(logf_, "piece %d moves\n", house_piece((unsigned)rand()));
    next_step = now;
}

/* ---- the fingers ------------------------------------------------------------- */

/* Desk hands the first finger on the glass to shell.h, as the apps do; while a sheet is up, the last one to land. A
 * page tap acts HOLD_MS after that finger landed. Any other finger may be part of the screenshot's swipe, so its tap
 * waits for its lift. */
enum { MOUSE_SLOT = SLOTS - 1 }; /* the finger of the Mac's mouse button (the touch panel never reports so many) */
static int mouse_down;           /* that finger is on the "glass" */
static int followed = -1;       /* the slot of shell.h's finger; -1 = none */
static int waiting[SLOTS];      /* 1: this finger's tap waits for its lift */
static sh_path waiting_at[SLOTS];

/* Fingers that land together (his: up to 75 ms apart) are a screenshot or a slip, never taps. So the first finger's tap
 * waits until no other can follow: HOLD_MS after its landing, or its lift if that comes first. */
#define HOLD_MS 100
static int held;         /* the followed finger's tap waits... */
static double held_till; /* ...until then (steady clock) */
static double landed;    /* when the last finger landed (wall clock) */

/* Forgets every finger: those on the glass now do nothing more until they land again. */
static void fingers_forget(void) {
    held = 0;
    followed = -1;
    memset(waiting, 0, sizeof waiting);
    memset(&sh_fingers, 0, sizeof sh_fingers);
    sh_drop();
}
/* Drops whatever was touched until now. */
static void input_drop(void) {
    report r;
    while (input_next(&r)) {}
    fingers_forget();
}

/* Starts an app and waits for it. Returns the app's exit code. */
static int run_app(int act) {
    double t0 = steady_ms();
    touch_state_write();
    fflush(logf_);
    const char *path = app_path(act);
    if (!path) { fprintf(logf_, "no app for %s\n", act_name[act]); return 0; }
    int code = run_child(path);
    sh_dark_reload();   /* the app may have switched dark mode in its Control Panel */
    input_drop();       /* what was touched inside the app... */
    touch_state_read(); /* ...and if the kernel lost some of it, the finger's place from the app, which saw it last */
    fprintf(logf_, "app %s exit=%d ran=%.1fs\n", act_name[act], code, (steady_ms() - t0) / 1e3);
    return code;
}

/* Logs the end and hands the finger's place on. Returns the exit code that ends Desk. */
static int desk_end(int result) {
    fprintf(logf_, "desk ends with %d\n", result);
    fflush(logf_);
    touch_state_write();
    return result;
}

/* ---- what shell.h asks of Desk (the top of shell.h says what each one means) --- */

static void sh_host_refresh_rows(int top, int bottom, const char *what) { ptr_covered(top, bottom), refresh_part(top, bottom, what); }
static void sh_host_flash(void) { ptr_covered(0, H - 1), refresh(GC16, 1), since_flash = 0; } /* the count of fast changes restarts */
static int sheet_up(void) { return sh_sheet_up(); }
static void sh_host_repaint(int top, int bottom) { page_rows(top, bottom + 1); }
static void sh_host_covers(int top, int bottom) { (void)top, (void)bottom; } /* Desk draws its page again from the picture */
static void sh_host_uncover(void) { draw(HOME); }
/* Closing a sheet is a normal page change. */
static void sh_host_closed(double when, int top, int bottom) {
    (void)top, (void)bottom;
    last_x = tx, last_y = ty;
    show(HOME, 0, when);
}
/* Before sleep: the clock is taken apart, the lights go out, and the house is asleep. After it: the clock is built again. */
static void sh_host_sleep(int going) {
    if (going) {
        if (sh_sheet_up() || house_moves()) draw(HOME), refresh(A2, 0);
        house_falls();
        while (house_moves()) { double t = steady_ms(); house_turn(), pause_ms(t + HOUSE_MS - steady_ms()); }
        show(ASLEEP, 1, now_ms());
        return;
    }
    woke = steady_ms();
    home(now_ms(), 1);
    input_drop(); /* the press that woke it, and anything touched meanwhile */
    last_x = last_y = -10000;
    active = steady_ms();
}
/* Restart (11) or Power off (12): Inkwell's home screen acts on these exit codes, as it does for its Settings. */
static int sh_host_send(void) { return 0; } /* Home sends its screen. */
static void sh_host_leave(int code) { exit(desk_end(code)); }

/* ---- landings ---------------------------------------------------------------- */

/* A landing that comes too soon after the page came up was aimed at the old page: the second tap of a
 * double tap, for example. The Home button of a page sits where Books is on Home. */
static int too_early(double when) {
    int repeat = !sh_sheet_up() && abs(tx - last_x) <= REPEAT_DOTS && abs(ty - last_y) <= REPEAT_DOTS;
    if (when >= shown_at + (repeat ? REPEAT_MS : GUARD_MS)) return 0;
    fprintf(logf_, "tap %d,%d dropped: %.0f ms after the page came up%s\n", tx, ty, when - shown_at, repeat ? ", same spot as the last tap" : "");
    return 1;
}

/* A tap on the page at tx, ty. Returns 0 to go on, -1 to close Desk, or the exit code that ends Desk. */
static int tap(double when) {
    (void)when;
    int act = action_at(shown, tx, ty);
    fprintf(logf_, "tap %d,%d on %s: %s\n", tx, ty, pic_name[shown], act_name[act]);
    if (act != ACT_NONE) last_x = tx, last_y = ty; /* the tap that brings up the next page */
    if (act == ACT_MORE && !can_run(OUR_APPS "more")) return EXIT_INKWELL; /* no More: Inkwell's home screen, through own-init */
    if (apps[act].name && !app_path(act)) { fprintf(logf_, "no app for %s\n", act_name[act]); return 0; }
    if (apps[act].name) {
        int code = run_app(act);
        /* Inkwell's Settings asks for "stock Kindle UI", "restart" and "power off" with the exit codes 10, 11
         * and 12. Inkwell's home screen acts on them, so hand them on by ending with the same code. 13 is an
         * app's Go Home, and ends here: own-init takes a 13 from Desk for a crash of the home screen. */
        if (code >= 10 && code <= 12) return code;
        if (stop_asked()) return -1;
        /* Since Desk is the home screen own-init starts (SPEC.md section 0, no. 102), it hands the ask on: own-init
         * then runs Inkwell's home screen once. Under Inkwell's home screen (the old way) Desk simply ends. */
        if (act == ACT_MORE && code == EXIT_INKWELL) return EXIT_INKWELL;
        home(now_ms(), 0); /* the app drew its own screens: start clean */
        last_x = last_y = -10000;
        input_drop();
        active = steady_ms();
    }
    return 0;
}

/* A landing that acts only now, at its finger's lift: shell.h had held it back, or another finger was down. */
static int late_tap(const sh_path *p) {
    tx = p->x0, ty = p->y0;
    return too_early(p->when) ? 0 : tap(p->when);
}

/* shell.h's way Home: a tap on "InkOS", or a swipe up from the bottom edge. */
static void go_home(void) { fprintf(logf_, "go Home: it is Home already\n"); }

/* What shell.h says about its finger. Returns as tap(). */
static int shell_says(int r) {
    if (r == SH_OPENED) shown_at = now_ms(); /* the guard against early landings counts from here */
    else if (r == SH_HOME) go_home();
    /* Any other lift from the bottom edge is an ordinary tap here. */
    else if (r == SH_TAP || r == SH_SHORT) return late_tap(&sh_at);
    return 0;
}

/* A finger landed. Returns as tap(). */
static int finger_down(const report *r) {
    active = steady_ms();
    sh_hand_id(&sh_fingers, r->slot, 1, !sh_sheet_up(), r->when);
    sh_hand_y(&sh_fingers, r->slot, r->y), sh_hand_x(&sh_fingers, r->slot, r->x);
    if (followed >= 0 && !sh_sheet_up()) {
        int together = r->when - landed <= HOLD_MS;
        waiting[r->slot] = !sh_fingers.done && !together;
        landed = r->when;
        if (together) held = 0;
        sh_path_start(&waiting_at[r->slot], r->x, r->y, r->when);
        return 0;
    }
    tx = r->x, ty = r->y, waiting[r->slot] = 0, landed = r->when;
    if (too_early(r->when)) { followed = -1, sh_drop(); return 0; }
    followed = r->slot;
    int whose = sh_landing(tx, ty, r->when, r->slot == MOUSE_SLOT ? 0 : !is_home(shown));
    sh_mouse = r->slot == MOUSE_SLOT;
    if (r->slot == MOUSE_SLOT && whose == SH_HELD) { /* no edge swipe from the mouse: only the bar takes a click (it opens the sheets) */
        if (ty < SH_BAR_ROWS && sh_zone != SH_ZONE_HIDDEN) sh_zone = SH_ZONE_BAR;
        else sh_drop(), whose = SH_YOURS;
    }
    if (whose == SH_YOURS) held = 1, held_till = steady_ms() + (r->slot == MOUSE_SLOT ? 1e9 : HOLD_MS); /* a click acts at its lift: until then the line may still break */
    return 0;
}

/* A finger lifted. Returns as tap(). */
static int finger_up(const report *r) {
    int s = r->slot;
    sh_hand_id(&sh_fingers, s, 0, 0, r->when);
    if (s == followed) {
        followed = -1;
        int say = sh_lift(r->x, r->y, r->when);
        if (held) return held = 0, tx = sh_at.x0, ty = sh_at.y0, tap(sh_at.when);
        return shell_says(say == SH_GIVEN_UP ? SH_SHORT : say);
    }
    if (!waiting[s]) return 0;
    waiting[s] = 0;
    sh_path_add(&waiting_at[s], r->x, r->y);
    return waiting_at[s].moved < SH_DEAD && !sh_sheet_up() ? late_tap(&waiting_at[s]) : 0;
}

/* One thing that happened. Returns 0 to go on, -1 to close Desk, or the exit code that ends Desk. */
static int handle(const report *r) {
    int code = 0;
    if (r->what == POWER) {
        if (steady_ms() - woke < WOKE_MS) fprintf(logf_, "power: the press that woke it\n");
        else sh_sleep();
        return 0;
    }
    if (r->what == DOWN && r->slot != MOUSE_SLOT && mouse_down) mouse_down = 0, fingers_forget(); /* a real finger wins: the mouse's is cancelled, not lifted */
    if (r->what == LOST) fingers_forget();
    else if (r->what == DOWN) code = finger_down(r);
    else if (r->what == UP) code = finger_up(r);
    else {
        sh_hand_y(&sh_fingers, r->slot, r->y), sh_hand_x(&sh_fingers, r->slot, r->x);
        if (waiting[r->slot]) sh_path_add(&waiting_at[r->slot], r->x, r->y);
        if (r->slot == followed && sh_place(r->x, r->y, r->when) == SH_HOME) go_home(); /* given up: it stays a tap, at its lift */
    }
    if (!code) {
        int gesture = sh_report();
        if (gesture == SH_SHOT || gesture == SH_SEND || gesture == SH_WIPED) held = 0, memset(waiting, 0, sizeof waiting);
    }
    return code;
}

/* ---- the Mac's mouse and keys (apps/SPEC-mackeys.md 3.1, 3.3, 3.4) ------------------------------------------------ */

/* The arrow is in the frame buffer only while its box is sent (what it covers is kept and put back at once), so that shell.h and show() never meet it.
 * What the display shows of it is looked after here: when a refresh of Desk or shell.h has covered it, it is drawn again. */
enum { MOUSE_MS = 66, MOUSE_HIDE_MS = 3000 };
static struct {
    int vis, init, x10, y10;   /* wanted; has a place; the tip in 1/10 px (1 point of the Mac = 1.6 px) */
    int shown, sx, sy;         /* the display shows it, with the tip here */
    int damaged;               /* a refresh has covered it */
    int grey;                  /* grey dots lay under a fast refresh: a clean one follows when the arrow goes */
    double last, next;         /* steady clock: the last mouse line; the earliest next drawing */
    uint8_t under[PTR_H * PTR_W];
} mp;
static int mouse_on;           /* the Mac's keys came and "off" has not yet */

static void ptr_covered(int top, int bottom) {
    int y0 = mp.sy - PTR_TIP;
    if (mp.shown && top <= y0 + PTR_H - 1 && bottom >= y0) mp.damaged = 1;
}
static void ptr_box(int x, int y, int *bx, int *by, int *bw, int *bh) {
    int x0 = x - PTR_TIP, y0 = y - PTR_TIP, x1 = x0 + PTR_W, y1 = y0 + PTR_H;
    *bx = x0 < 0 ? 0 : x0, *by = y0 < 0 ? 0 : y0;
    x1 = x1 > W ? W : x1, y1 = y1 > H ? H : y1;
    *bw = x1 > *bx ? x1 - *bx : 0, *bh = y1 > *by ? y1 - *by : 0;
}
static int ptr_grey(int x, int y, int w, int h) {
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) if (fb[(size_t)j * pitch + i] != 0x00 && fb[(size_t)j * pitch + i] != 0xFF) return 1;
    return 0;
}
/* Sends the box of an arrow with its tip at x, y: with the arrow's dots in it (draw) or as the page has it. */
static void ptr_send(int x, int y, int draw) {
    int bx, by, bw, bh;
    ptr_box(x, y, &bx, &by, &bw, &bh);
    if (bw <= 0 || bh <= 0) return;
    if (draw) {
        ptr_make();
        for (int j = 0; j < bh; j++) {
            uint8_t *row = fb + (size_t)(by + j) * pitch + bx;
            memcpy(mp.under + j * PTR_W, row, (size_t)bw);
            for (int i = 0; i < bw; i++) {
                int v = ptr_bm[by - (y - PTR_TIP) + j][bx - (x - PTR_TIP) + i];
                if (v) row[i] = v == 2 ? 0x00 : 0xFF;
            }
        }
    }
    int grey = !draw && ptr_grey(bx, by, bw, bh);
    update_box(bx, by, bw, bh, grey ? GC16 : A2);
    if (draw) for (int j = 0; j < bh; j++) memcpy(fb + (size_t)(by + j) * pitch + bx, mp.under + j * PTR_W, (size_t)bw);
}
/* Brings the display's arrow to what is wanted. Called when Desk has nothing else to do. */
static void ptr_sync(void) {
    double now = steady_ms();
    if (mp.vis && now - mp.last >= MOUSE_HIDE_MS) mp.vis = 0;
    if (!mp.vis) {
        if (mp.shown) ptr_send(mp.sx, mp.sy, 0), mp.shown = mp.damaged = 0;
        return;
    }
    int tx_ = mp.x10 / 10, ty_ = mp.y10 / 10;
    if (mp.shown && !mp.damaged && tx_ == mp.sx && ty_ == mp.sy) return;
    if (now < mp.next) return;
    if (mp.shown && !mp.damaged) ptr_send(mp.sx, mp.sy, 0); /* the old place, as the page has it */
    ptr_send(tx_, ty_, 1);
    mp.shown = 1, mp.sx = tx_, mp.sy = ty_, mp.damaged = 0, mp.next = steady_ms() + MOUSE_MS;
}
/* When the loop must wake for the arrow. */
static int ptr_wait_ms(int ms) {
    double now = steady_ms();
    if (mp.vis) {
        double hide = mp.last + MOUSE_HIDE_MS - now;
        if (hide < ms) ms = hide > 0 ? (int)hide + 1 : 0;
        if ((mp.x10 / 10 != mp.sx || mp.y10 / 10 != mp.sy || mp.damaged || !mp.shown) && mp.next - now < ms) ms = mp.next > now ? (int)(mp.next - now) + 1 : 0;
    } else if (mp.shown) ms = 0;
    if (mouse_down) {
        double dead = (double)(rk_line_ms + RK_LIFE_MS - rk_now_ms()); /* its own clock: the sign of life "." moves it too */
        if (dead < ms) ms = dead > 0 ? (int)dead + 1 : 0;
    }
    return ms;
}

/* The mouse's finger ends without a lift: Desk forgets it, so that nothing is tapped. */
static void mouse_cancel(void) {
    if (!mouse_down) return;
    mouse_down = 0, mp.vis = 0;
    fingers_forget();
}
static int real_finger(void) {
#ifdef DESK_SIM
    for (int i = 0; i < SLOTS; i++) if (i != MOUSE_SLOT && sim_slot[i]) return 1;
#else
    for (int i = 0; i < SLOTS; i++) if (i != MOUSE_SLOT && panel.down[i]) return 1;
#endif
    return 0;
}
static int mouse_report(int what, double when) { /* as one of the panel's reports */
    report r = {what, MOUSE_SLOT, mp.x10 / 10, mp.y10 / 10, when};
    return handle(&r);
}
/* One line of the Mac. Returns as handle(): 0 to go on, -1 to close Desk, or an exit code. */
static int mouse_event(const rk_event *e) {
    double now = steady_ms();
    active = now;
    if (e->type == RK_ON) { mouse_on = 1; mouse_cancel(); return 0; }
    if (e->type == RK_OFF) { mouse_on = 0, mp.vis = 0; mouse_cancel(); return 0; }
    if (e->type == RK_KEY) {
        int home = e->key == RK_K_H && e->mods == RK_MOD_CMD;
        if (sh_sheet_up() && (home || e->key == RK_K_ESC)) sh_close(now_ms());
        if ((home || (e->key == RK_K_ESC && !e->mods && !sh_sheet_up())) && !is_home(shown)) go_home(); /* Esc is Back, and Back is Home here */
        return 0;
    }
    if (e->type != RK_MOVE && e->type != RK_BUTTON) return 0;
    mp.last = now, mp.vis = 1;
    if (!mp.init) mp.init = 1, mp.x10 = W * 5, mp.y10 = H * 5;
    if (e->type == RK_MOVE) {
        mp.x10 += e->dx * 16, mp.y10 += e->dy * 16;
        mp.x10 = mp.x10 < 0 ? 0 : mp.x10 > (W - 1) * 10 ? (W - 1) * 10 : mp.x10;
        mp.y10 = mp.y10 < 0 ? 0 : mp.y10 > (H - 1) * 10 ? (H - 1) * 10 : mp.y10;
        if (mouse_down) return mouse_report(MOVE, now_ms());
        return 0;
    }
    if (e->down && !mouse_down && !real_finger() && rk_here()) { mouse_down = 1; return mouse_report(DOWN, now_ms()); }
    if (!e->down && mouse_down) { mouse_down = 0; return mouse_report(UP, now_ms()); }
    return 0;
}
/* The pipe's lines, and the mouse's finger that has lost its line. */
static int mouse_turn(void) {
    rk_event e;
    int code = 0;
    while (!code && rk_fd() >= 0 && rk_next(&e)) code = mouse_event(&e);
    if (!code && mouse_down && !rk_here()) mouse_cancel();
    return code;
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : "/root/desk";
    int code = 0;

    (void)rk_bytes, (void)rk_close; /* realkeys.h has them for the Terminal and the apps */

    if (house_load(dir)) return 1;
    if (sh_load(dir)) return 1;
    if (!(logf_ = log_open())) logf_ = stderr;
    sh_log = logf_;
    if (screen_open() || sh_screen(fb, pitch, W, H)) { fprintf(stderr, "desk: cannot open the screen\n"); return 1; }
    if (input_open()) { fprintf(stderr, "desk: no touch panel\n"); return 1; }
    stop_setup();

    rk_open(); /* a Kindle without the pipe's folder just has no mouse */
    srand((unsigned)wall_seconds());
    sh_bar_no_time = 1; /* the clock stands on the roof */
    home(now_ms(), 0);
    input_drop(); /* touches from before the first picture */
    active = steady_ms();
    while (!stop_asked()) {
        int ms = sh_wait_ms(); /* it wakes for what sh_tick has to do, and for a finger that has waited long enough */
        if (held && held_till - steady_ms() < ms) ms = held_till > steady_ms() ? (int)(held_till - steady_ms()) + 1 : 0;
        if (home_wait() < ms) ms = home_wait() > 0 ? (int)home_wait() + 1 : 0;
        input_wait(ptr_wait_ms(ms));
        if (steady_ms() - active > IDLE_MS) {
            if (sh_drawn.mac || sh_drawn.charging) {} /* on the cable it stays awake, and still (home_tick() moves nothing now) */
            else sh_sleep();
        }
        double t = now_ms();
        if (t < shown_at) shown_at = t; /* the wall clock was set back: without this, taps would look too early for a long time */

        report r;
        int things = 0;
        while (!code && input_next(&r)) things++, code = handle(&r);
        if (!code) code = mouse_turn();
        if (!code) code = shell_says(sh_follow());
        if (!code && held && steady_ms() >= held_till) held = 0, tx = sh_at.x0, ty = sh_at.y0, code = tap(sh_at.when);
        if (code) break;
        if (!things) home_tick();
        sh_tick(); /* the bar's check, a "Sure?" not answered in time, a screenshot */
        ptr_sync();
    }
    return desk_end(code > 0 ? code : 0);
}
#endif
