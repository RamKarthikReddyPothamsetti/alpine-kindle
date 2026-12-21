/* Mac tests for the Terminal's scrollback (scroll.patch). Includes the real
 * patched term.c and runs its real main loop against a fake Kindle: a frame
 * buffer in memory, a scripted touch panel (the same Linux input records the
 * Kindle sends: ABS_MT_TRACKING_ID, ABS_MT_POSITION_X/Y, SYN_REPORT), a
 * scripted shell on the pty, and a virtual clock that moves only while the
 * terminal waits in poll. Each test runs in its own process, so every test
 * starts from a fresh terminal.
 *   test <font dir> <dir for the pictures>
 * Built and run by ../build.sh test. Prints one line per failed check and a
 * total; exits 1 if any check failed. */
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <pty.h>
#include <linux/fb.h>
#include <linux/input.h>

/* The system calls term.c makes, sent to the fake Kindle below. */
static int t_open(const char *path, int flags, ...);
static int t_close(int fd);
static int t_ioctl(int fd, unsigned long req, void *arg);
static void *t_mmap(void *a, size_t len, int prot, int flags, int fd, off_t off);
static int t_poll(struct pollfd *p, nfds_t n, int timeout);
static ssize_t t_read(int fd, void *buf, size_t n);
static ssize_t t_write(int fd, const void *buf, size_t n);
static int t_fcntl(int fd, int cmd, ...);
static pid_t t_forkpty(int *m, char *name, void *t, void *ws);
static int t_kill(pid_t p, int s);
static pid_t t_waitpid(pid_t p, int *st, int o);
static int t_clock_gettime(clockid_t c, struct timespec *ts);
#define open t_open
#define close t_close
#define ioctl t_ioctl
#define mmap t_mmap
#define poll t_poll
#define read t_read
#define write t_write
#define fcntl t_fcntl
#define forkpty t_forkpty
#define kill t_kill
#define waitpid t_waitpid
#define clock_gettime t_clock_gettime
#define main term_main
#include "term.c"
#undef main
#undef open
#undef close
#undef ioctl
#undef mmap
#undef poll
#undef read
#undef write
#undef fcntl
#undef forkpty
#undef kill
#undef waitpid
#undef clock_gettime

/* ---- the fake Kindle --------------------------------------------------------- */

enum { FB_FD = 1000, TOUCH_FD, KEY_FD, MASTER_FD };
#define SW 1072
#define SH 1448
static const char *font_dir, *pic_dir;
static unsigned char *fake_fb;
static double vnow = 1000;

typedef struct { double t, t_sent; int x, y, w, h, wf; } upd;
static upd upds[20000];
static int nupd;

static char typed[4096]; /* what the terminal sent to the shell */
static int ntyped;

static unsigned char outq[1 << 20]; /* shell output waiting to be read */
static int outq_n, outq_r;
static struct input_event touchq[8192];
static int touchq_n, touchq_r;
static int power_pending, power_sent;

enum { I_OUT, I_TOUCH, I_CALL };
typedef struct { double t; int kind, nev; struct input_event ev[4]; char *s; void (*fn)(void); } item;
static item items[20000];
static int nitems, cur;
static double st; /* script time cursor */

static void add(item it) {
    it.t = st;
    int i = nitems++;
    while (i > cur && items[i - 1].t > it.t) { items[i] = items[i - 1]; i--; }
    items[i] = it;
}
static void at(double dt) { st += dt; }
static void out(const char *fmt, ...) {
    char b[65536];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    add((item){.kind = I_OUT, .s = strdup(b)});
}
static struct input_event ie(int type, int code, int value) { struct input_event e = {{0, 0}, type, code, value}; return e; }
static void down(int x, int y) {
    add((item){.kind = I_TOUCH, .nev = 4, .ev = {ie(EV_ABS, ABS_MT_TRACKING_ID, 7), ie(EV_ABS, ABS_MT_POSITION_X, x), ie(EV_ABS, ABS_MT_POSITION_Y, y), ie(EV_SYN, SYN_REPORT, 0)}});
}
static void move(int x, int y) {
    add((item){.kind = I_TOUCH, .nev = 3, .ev = {ie(EV_ABS, ABS_MT_POSITION_X, x), ie(EV_ABS, ABS_MT_POSITION_Y, y), ie(EV_SYN, SYN_REPORT, 0)}});
}
static void lift(void) { add((item){.kind = I_TOUCH, .nev = 2, .ev = {ie(EV_ABS, ABS_MT_TRACKING_ID, -1), ie(EV_SYN, SYN_REPORT, 0)}}); }
static void call(void (*fn)(void)) { add((item){.kind = I_CALL, .fn = fn}); }
/* A short tap at (x, y). */
static void tap(int x, int y) { down(x, y); at(0.06); lift(); at(0.5); }
/* A finger dragged from (x, y0) to (x, y1) in steps, dt seconds apart. */
static void drag(int x, int y0, int y1, int steps, double dt) {
    down(x, y0);
    for (int i = 1; i <= steps; i++) { at(dt); move(x, y0 + (y1 - y0) * i / steps); }
    at(dt); lift(); at(0.6);
}

static void run_item(item *it) {
    if (it->kind == I_OUT) { int n = strlen(it->s); memcpy(outq + outq_n, it->s, n); outq_n += n; }
    else if (it->kind == I_TOUCH) for (int i = 0; i < it->nev; i++) touchq[touchq_n++] = it->ev[i];
    else { st = vnow; it->fn(); }
}
static int has_data(int fd) {
    if (fd == TOUCH_FD) return touchq_r < touchq_n;
    if (fd == KEY_FD) return power_pending;
    if (fd == MASTER_FD) return outq_r < outq_n;
    return 0;
}

static int t_poll(struct pollfd *p, nfds_t n, int timeout) {
    double end = vnow + (timeout < 0 ? 1e6 : timeout / 1000.0);
    for (;;) {
        while (cur < nitems && items[cur].t <= vnow + 1e-9) run_item(&items[cur++]);
        int ready = 0;
        for (nfds_t i = 0; i < n; i++) {
            p[i].revents = has_data(p[i].fd) ? POLLIN : 0;
            if (p[i].revents) ready++;
        }
        if (ready) return ready;
        if (cur == nitems && !power_sent) { power_pending = power_sent = 1; continue; } /* the script is over: power button ends the app */
        double next = cur < nitems ? items[cur].t : 1e18;
        if (next > end) { vnow = end; return 0; }
        vnow = next;
        if (vnow > 1e5) { fprintf(stderr, "runaway\n"); exit(3); }
    }
}
static ssize_t t_read(int fd, void *buf, size_t n) {
    if (fd == TOUCH_FD && touchq_r < touchq_n) {
        int k = (touchq_n - touchq_r) < (int)(n / sizeof *touchq) ? touchq_n - touchq_r : (int)(n / sizeof *touchq);
        memcpy(buf, touchq + touchq_r, k * sizeof *touchq);
        touchq_r += k;
        return k * sizeof *touchq;
    }
    if (fd == KEY_FD && power_pending) {
        power_pending = 0;
        *(struct input_event *)buf = ie(EV_KEY, KEY_POWER, 1);
        return sizeof(struct input_event);
    }
    if (fd == MASTER_FD && outq_r < outq_n) {
        int k = outq_n - outq_r < (int)n ? outq_n - outq_r : (int)n;
        memcpy(buf, outq + outq_r, k);
        outq_r += k;
        return k;
    }
    if (fd >= FB_FD) { errno = EAGAIN; return -1; }
    return read(fd, buf, n);
}
static ssize_t t_write(int fd, const void *buf, size_t n) {
    if (fd == MASTER_FD) { memcpy(typed + ntyped, buf, n); ntyped += n; typed[ntyped] = 0; return n; }
    return write(fd, buf, n);
}
static int t_open(const char *path, int flags, ...) {
    if (!strcmp(path, "/dev/fb0")) return FB_FD;
    if (!strcmp(path, "/dev/input/event0")) return TOUCH_FD;
    if (!strcmp(path, "/dev/input/event1")) return KEY_FD;
    if (!strncmp(path, "/dev/", 5)) return -1;
    if (!strncmp(path, FONT_DIR, strlen(FONT_DIR))) {
        char p[512];
        snprintf(p, sizeof p, "%s/%s", font_dir, path + strlen(FONT_DIR));
        return open(p, flags);
    }
    return open(path, flags);
}
static int t_close(int fd) { return fd >= FB_FD ? 0 : close(fd); }
static int t_ioctl(int fd, unsigned long req, void *arg) {
    if (fd == FB_FD && req == FBIOGET_VSCREENINFO) {
        *(struct fb_var_screeninfo *)arg = (struct fb_var_screeninfo){SW, SH, SW, SH, 0, 0, 8};
        return 0;
    }
    if (fd == FB_FD && req == FBIOGET_FSCREENINFO) { *(struct fb_fix_screeninfo *)arg = (struct fb_fix_screeninfo){SW * SH, SW}; return 0; }
    if (fd == FB_FD && req == MXCFB_SEND_UPDATE) {
        struct mxcfb_update_data *u = arg;
        upds[nupd++] = (upd){vnow, 0, u->region.left, u->region.top, u->region.width, u->region.height, u->waveform};
        return 0;
    }
    if (fd == TOUCH_FD && (req == EVIOCGABS(ABS_MT_POSITION_X) || req == EVIOCGABS(ABS_MT_POSITION_Y))) {
        *(struct input_absinfo *)arg = (struct input_absinfo){0, 0, req == EVIOCGABS(ABS_MT_POSITION_X) ? SW - 1 : SH - 1};
        return 0;
    }
    if (fd == KEY_FD && req == EVIOCGNAME(64)) { strcpy(arg, "max77696-onkey"); return 0; }
    if (fd == TOUCH_FD && req == EVIOCGNAME(64)) { strcpy(arg, "touch"); return 0; }
    if (fd >= FB_FD) return fd == MASTER_FD ? 0 : -1;
    return -1;
}
static void *t_mmap(void *a, size_t len, int prot, int flags, int fd, off_t off) {
    if (fd == FB_FD) return fake_fb;
    return mmap(a, len, prot, flags, fd, off);
}
static int t_fcntl(int fd, int cmd, ...) { return 0; }
static pid_t t_forkpty(int *m, char *name, void *t, void *ws) { *m = MASTER_FD; return 4242; }
static int t_kill(pid_t p, int s) { return 0; }
static pid_t t_waitpid(pid_t p, int *st, int o) { return p; }
static int t_clock_gettime(clockid_t c, struct timespec *ts) {
    ts->tv_sec = (time_t)vnow;
    ts->tv_nsec = (long)((vnow - (double)ts->tv_sec) * 1e9);
    return 0;
}

/* ---- checks ------------------------------------------------------------------- */

static int *npass, *nfail; /* shared between the test processes */
static const char *test_name;
#define CHECK(cond, ...) do { if (cond) ++*npass; else { ++*nfail; printf("FAIL %s (line %d): ", test_name, __LINE__); printf(__VA_ARGS__); printf("\n"); } } while (0)

/* The text of a row of cells, trailing spaces cut. ASCII is enough here. */
static void cells_text(const cell *l, char *o) {
    int n = 0;
    for (int c = 0; c < cols; c++) o[n++] = l[c].c >= 32 && l[c].c < 127 ? (char)l[c].c : '?';
    while (n && o[n - 1] == ' ') n--;
    o[n] = 0;
}
/* What the terminal draws on screen row r (draw_row reads the same line). */
static void row_text(int r, char *o) { cells_text(view_line(r), o); }
/* The i-th kept line, oldest first. */
static const cell *kept(int i) { return hist[(hist_head - hist_n + i + 2 * HIST) % HIST]; }

/* Every line the shell has written, in order, as the test expects it: the
 * banner the terminal prints at start, then the script's lines. */
static char *lines[6000];
static int nlines;
static void expect_banner(void) {
    lines[nlines++] = "Inkwell terminal";
    lines[nlines++] = "ssh you@192.168.15.201 reaches the computer on the USB cable.";
    lines[nlines++] = "";
}
/* Shell output of numbered lines from a to b, each ended by a newline. */
static void out_lines(int a, int b) {
    char *big = malloc(64 * (b - a + 1) + 1), *p = big;
    for (int i = a; i <= b; i++) {
        char l[64];
        snprintf(l, sizeof l, "line %d", i);
        lines[nlines++] = strdup(l);
        p += sprintf(p, "%s\r\n", l);
    }
    out("%s", big);
    free(big);
}
/* Checks that kept lines + screen rows are exactly the expected lines in order. */
static void check_continuity(void) {
    char t[256];
    int total = hist_n + cy, ok = 1; /* rows above the cursor row; the cursor row is empty */
    int first = nlines - total;
    CHECK(first >= 0, "more lines on screen and kept (%d) than written (%d)", total, nlines);
    if (first < 0) return;
    for (int i = 0; i < hist_n && ok; i++) {
        cells_text(kept(i), t);
        if (strcmp(t, lines[first + i])) { ok = 0; CHECK(0, "kept line %d is '%s', expected '%s'", i, t, lines[first + i]); }
    }
    for (int r = 0; r < cy && ok; r++) {
        cells_text(grid[r], t);
        if (strcmp(t, lines[first + hist_n + r])) { ok = 0; CHECK(0, "grid row %d is '%s', expected '%s'", r, t, lines[first + hist_n + r]); }
    }
    if (ok) CHECK(1, "");
}
/* Checks the rows on screen show the lines that end `back` lines above the cursor row. */
static void check_view(int back) {
    char t[256];
    int ok = 1;
    /* When live, screen row r shows line nlines - cy + r (the cursor row is past the last line). */
    for (int r = 0; r < rows && ok; r++) {
        int idx = nlines - cy + r - back;
        const char *want = idx >= 0 && idx < nlines ? lines[idx] : "";
        row_text(r, t);
        if (strcmp(t, want)) { ok = 0; CHECK(0, "view row %d is '%s', expected '%s' (scrolled back %d)", r, t, want, back); }
    }
    if (ok) CHECK(1, "");
}
static int count_scroll_refreshes(double since) {
    int n = 0;
    for (int i = 0; i < nupd; i++) if (upds[i].t >= since && upds[i].wf == WF_A2 && upds[i].y == term_y && upds[i].h == rows * lh) n++;
    return n;
}
static void save_pgm(const char *name) {
    char p[512];
    snprintf(p, sizeof p, "%s/%s.pgm", pic_dir, name);
    FILE *o = fopen(p, "wb");
    if (!o) { perror(p); return; }
    fprintf(o, "P5\n%d %d\n255\n", W, H);
    for (int y = 0; y < H; y++) fwrite(fb + y * PITCH, 1, W, o);
    fclose(o);
}

/* Centre of the key with this code on the keyboard, and of the extra key. */
static void key_xy(int code, int *x, int *y) {
    for (int i = 0; i < kb_nkeys; i++)
        if (kb_keys[i].code == code) { *x = kb_keys[i].r.x + kb_keys[i].r.w / 2; *y = kb_keys[i].r.y + kb_keys[i].r.h / 2; return; }
    for (int i = 0; i < NEXTRA; i++)
        if (extra_def[i].code == code) { *x = extra_r[i].x + extra_r[i].w / 2; *y = extra_r[i].y + extra_r[i].h / 2; return; }
    *x = *y = -1;
}

/* ---- the tests --------------------------------------------------------------- */

#define TX 500 /* x of drags in the text area */
#define TY 300 /* y where drags start (keys shown: text area is 118..934) */
static double mark_t;
static int saved_off, saved_n, saved_rows;
static char saved_view[MAXR][256];
static unsigned char *saved_fb;

static void save_view(void) {
    for (int r = 0; r < rows; r++) row_text(r, saved_view[r]);
    saved_off = sb_off; saved_n = hist_n; saved_rows = rows;
}
static void view_unchanged(void) {
    char t[256];
    int ok = 1;
    for (int r = 0; r < rows && ok; r++) { row_text(r, t); if (strcmp(t, saved_view[r])) { ok = 0; CHECK(0, "row %d changed from '%s' to '%s'", r, saved_view[r], t); } }
    if (ok) CHECK(1, "");
}

/* 1. History order and content after N lines. */
static void c_hist_100(void) { CHECK(hist_n == 100 + 3 - (rows - 1), "kept %d lines, expected %d", hist_n, 100 + 3 - (rows - 1)); check_continuity(); check_view(0); CHECK(sb_off == 0 && !sb_shown, "not live"); }
static void t_history(void) { out_lines(1, 100); at(1); call(c_hist_100); }

/* 2. The bound at the maximum. */
static void c_bound(void) {
    char t[256];
    CHECK(hist_n == HIST, "kept %d lines, bound is %d", hist_n, HIST);
    check_continuity();
    cells_text(kept(0), t);
    CHECK(!strcmp(t, lines[nlines - cy - HIST]), "oldest kept '%s', expected '%s'", t, lines[nlines - cy - HIST]);
}
static void t_bound(void) { for (int k = 0; k < 5; k++) { out_lines(k * 600 + 1, k * 600 + 600); at(0.05); } at(1); call(c_bound); }

/* 3. Attributes survive into the history and back onto the screen. */
static void c_attr_kept(void) {
    /* the attribute line is the 1st written after the banner: find it in the kept lines */
    const cell *l = kept(3);
    char t[256];
    cells_text(l, t);
    CHECK(!strcmp(t, "bold rev under plain"), "kept line is '%s'", t);
    CHECK(l[0].a == A_BOLD && l[3].a == A_BOLD, "bold lost: %d %d", l[0].a, l[3].a);
    CHECK(l[4].a == 0, "space after bold has attr %d", l[4].a);
    CHECK(l[5].a == A_REV && l[7].a == A_REV, "reverse lost");
    CHECK(l[9].a == A_UNDER && l[13].a == A_UNDER, "underline lost");
    CHECK(l[15].a == 0, "plain has attr %d", l[15].a);
}
static void c_attr_drawn(void) {
    /* scrolled to the top: screen row 3 is the attribute line. Its reverse cells are drawn black. */
    CHECK(sb_off == hist_n, "not at the top: off %d of %d", sb_off, hist_n);
    char t[256];
    row_text(3, t);
    CHECK(!strcmp(t, "bold rev under plain"), "row 3 shows '%s'", t);
    int y = term_y + 3 * lh, black = 0, all = 0;
    for (int j = 2; j < lh - 2; j++) for (int x = TERM_X + 5 * cw; x < TERM_X + 8 * cw; x++, all++) black += fb[(y + j) * PITCH + x] == BLACK;
    CHECK(black * 2 > all, "reverse cells not drawn black (%d of %d)", black, all);
    int under = 0;
    for (int x = TERM_X + 9 * cw; x < TERM_X + 14 * cw; x++) under += fb[(y + lh - 4) * PITCH + x] == BLACK;
    CHECK(under == 5 * cw, "underline drawn on %d of %d px", under, 5 * cw);
}
static void t_attrs(void) {
    lines[nlines++] = "bold rev under plain";
    out("\033[1mbold\033[0m \033[7mrev\033[0m \033[4munder\033[0m plain\r\n");
    out_lines(1, 60);
    at(1); call(c_attr_kept);
    drag(TX, TY, TY + 600, 10, 0.03); /* far past the top */
    drag(TX, TY, TY + 600, 10, 0.03);
    drag(TX, TY, TY + 600, 10, 0.03);
    at(0.5); call(c_attr_drawn);
}

/* 4. Drags show the right lines; pixels of moved rows equal the live ones. */
static void c_live_snap(void) {
    check_view(0);
    saved_fb = malloc((size_t)PITCH * H);
    memcpy(saved_fb, fb, (size_t)PITCH * H);
    save_pgm("scroll-before");
}
static void c_down5(void) {
    CHECK(sb_off == 5, "drag of 5 lines down: off %d", sb_off);
    CHECK(sb_shown, "no tag shown");
    check_view(5);
    /* screen row r (r >= 5) shows what live row r - 5 showed: same pixels, moved */
    int ok = 1;
    for (int r = 5; r < rows && ok; r++) {
        if (r - 5 == cy) continue; /* the cursor */
        for (int j = 0; j < lh && ok; j++)
            if (memcmp(fb + (term_y + r * lh + j) * PITCH, saved_fb + (term_y + (r - 5) * lh + j) * PITCH, W)) { ok = 0; CHECK(0, "pixels of row %d differ from live row %d", r, r - 5); }
    }
    if (ok) CHECK(1, "");
    /* the tag says 5 lines and is black */
    CHECK(fb[(sb_r.y + 2) * PITCH + sb_r.x + 2] == BLACK, "tag not drawn");
}
static void c_up2(void) { CHECK(sb_off == 3, "drag of 2 lines up: off %d", sb_off); check_view(3); }
static void c_back_live(void) {
    CHECK(sb_off == 0 && !sb_shown, "drag up past the bottom: off %d tag %d", sb_off, sb_shown);
    check_view(0);
    CHECK(fb[(sb_r.y + 2) * PITCH + sb_r.x + 2] == WHITE, "tag not erased");
    int gc = 0;
    for (int i = 0; i < nupd; i++) gc += upds[i].wf == WF_GC16 && upds[i].x == sb_r.x && upds[i].y == sb_r.y;
    CHECK(gc == 1, "tag erased with %d GC16 refreshes", gc);
    CHECK(ntyped == 0, "drags typed '%s'", typed);
    CHECK(show_kb == 1, "drags hid the keys");
}
static void c_after12(void) { CHECK(sb_off == 12, "off %d", sb_off); save_pgm("scroll-after"); }
static void t_drag(void) {
    out_lines(1, 100);
    at(1); call(c_live_snap);
    drag(TX, TY, TY + 5 * lh + 10, 6, 0.04); call(c_down5);
    drag(TX, TY, TY - 2 * lh - 10, 4, 0.04); call(c_up2);
    drag(TX, TY, TY - 20 * lh, 10, 0.04); call(c_back_live);
    drag(TX, TY, TY + 12 * lh + 5, 8, 0.04); call(c_after12);
}

/* 5. Many move reports: few refreshes, at least SB_GAP apart, and the view
 * ends where the finger lifted. */
static void c_mark(void) { mark_t = vnow; }
static void c_flood(void) {
    int n = 0;
    double last = -1, mingap = 1e9;
    for (int i = 0; i < nupd; i++) {
        if (upds[i].t < mark_t || upds[i].wf != WF_A2 || upds[i].y != term_y || upds[i].h != rows * lh) continue;
        if (last >= 0 && upds[i].t - last < mingap) mingap = upds[i].t - last;
        last = upds[i].t; n++;
    }
    /* 100 moves over 1.0 s: about 1.0 / 0.2 + 1 redraws, never one per move */
    CHECK(n >= 3 && n <= 7, "%d scroll refreshes for 100 moves in 1 s", n);
    CHECK(mingap >= SB_GAP - 1e-6, "two scroll refreshes only %.3f s apart", mingap);
    CHECK(sb_off == 15, "view at %d lines, finger lifted at 15", sb_off);
    check_view(15);
}
static void t_flood(void) {
    out_lines(1, 200);
    at(1); call(c_mark);
    drag(TX, TY, TY + 15 * lh + 10, 100, 0.01);
    call(c_flood);
}

/* 6. A key, or a tap on the tag, goes back to the live bottom. */
static void c_scrolled(void) { CHECK(sb_off == 8, "off %d", sb_off); }
static void c_key_bottom(void) {
    CHECK(sb_off == 0 && !sb_shown, "a key left the view at %d", sb_off);
    CHECK(!strcmp(typed, "a"), "typed '%s', expected 'a'", typed);
    check_view(0);
}
static void tap_key_a(void) { int x, y; key_xy('a', &x, &y); tap(x, y); }
static void tap_tag(void) { tap(sb_r.x + sb_r.w / 2, sb_r.y + sb_r.h / 2); }
static void c_tag_bottom(void) {
    CHECK(sb_off == 0 && !sb_shown, "a tap on the tag left the view at %d", sb_off);
    CHECK(!strcmp(typed, "a"), "the tag tap typed: '%s'", typed);
    check_view(0);
}
static void t_bottom(void) {
    out_lines(1, 100);
    at(1);
    drag(TX, TY, TY + 8 * lh + 5, 5, 0.04); call(c_scrolled);
    call(tap_key_a); at(0.7); call(c_key_bottom);
    drag(TX, TY, TY + 8 * lh + 5, 5, 0.04); call(c_scrolled);
    call(tap_tag); at(0.7); call(c_tag_bottom);
}

/* 7. New output while scrolled back: the view stays on the same text, the
 * history stays in order; at the bound the view follows the oldest line. */
static void c_more(void) {
    CHECK(sb_off == 5 + 3, "after 3 new lines off %d, expected 8", sb_off);
    view_unchanged();
    check_continuity();
    check_view(8);
}
static void c_top(void) { CHECK(sb_off == HIST && hist_n == HIST, "not at the top: off %d n %d", sb_off, hist_n); save_view(); }
static void c_top_more(void) {
    char t[256], k[256];
    CHECK(sb_off == HIST, "off %d", sb_off);
    check_continuity();
    row_text(0, t); cells_text(kept(0), k);
    CHECK(!strcmp(t, k), "top row '%s' is not the oldest kept '%s'", t, k);
    check_view(HIST);
}
static void t_output(void) {
    out_lines(1, 100);
    at(1);
    drag(TX, TY, TY + 5 * lh + 5, 5, 0.04); call(save_view);
    out_lines(101, 103); at(1); call(c_more);
}
static void t_output_top(void) {
    out_lines(1, 2600); at(1);
    for (int i = 0; i < 60; i++) drag(TX, 130, 1440, 3, 0.03); /* 38 lines a drag, to the top */
    call(c_top);
    out_lines(2601, 2610); at(1); call(c_top_more);
}

/* 8. Full-screen programs add nothing to the history. */
static void c_n(void) { saved_n = hist_n; check_continuity(); }
static void c_same_n(void) {
    CHECK(hist_n == saved_n, "history grew from %d to %d", saved_n, hist_n);
    CHECK(sb_off == 0, "view scrolled to %d", sb_off);
}
static void c_alt_after(void) {
    c_same_n();
    check_continuity(); /* the main screen is back as it was */
    CHECK(ntyped == 0, "drag typed '%s'", typed);
}
static void t_fullscreen(void) {
    out_lines(1, 40);
    at(1); call(c_n);
    /* alternate screen, with a hundred scrolling lines inside it */
    out("\033[?1049h\033[H\033[2J");
    for (int i = 0; i < 100; i++) out("alt %d\r\n", i);
    at(1); call(c_same_n);
    drag(TX, TY, TY + 6 * lh, 4, 0.04); /* a drag on the alternate screen does nothing */
    call(c_same_n);
    out("\033[?1049l"); at(1); call(c_alt_after);
    /* vi-style: a scroll region above a status line, lines scrolled inside it */
    out("\033[1;%dr\033[%d;1H", 23, 23);
    for (int i = 0; i < 50; i++) out("region %d\n", i);
    out("\033[%d;1Hstatus\033[r", 24);
    at(1); call(c_same_n);
    /* top-style: home, clear, full-screen redraw that ends on the last row without a newline */
    for (int k = 0; k < 5; k++) {
        out("\033[H\033[J");
        for (int i = 0; i < 23; i++) out("top %d %d\r\n", k, i);
        out("top %d last", k);
        at(0.3);
    }
    at(1); call(c_same_n);
    /* reverse index at the top and insert/delete line: no history either */
    out("\033[H\033M\033M\033[3M\033[3L"); at(1); call(c_same_n);
}

/* 9. Keys hidden: a tap in the text area still shows the keys; a drag does not. */
static void c_hidden(void) { CHECK(show_kb == 0, "keys not hidden"); }
static void c_shown(void) { CHECK(show_kb == 1, "tap did not show the keys"); CHECK(ntyped == 0, "typed '%s'", typed); }
static void tap_hide(void) { tap(kb_btn.x + kb_btn.w / 2, kb_btn.y + kb_btn.h / 2); }
static void c_hidden_dragged(void) {
    CHECK(show_kb == 0, "a drag showed the keys");
    CHECK(sb_off == 7, "drag with keys hidden: off %d", sb_off);
    CHECK(ntyped == 0, "typed '%s'", typed);
}
static void t_hidden(void) {
    out_lines(1, 100);
    at(1); call(tap_hide); at(1); call(c_hidden);
    /* a tap with a little jitter (12 px, under DRAG_MIN) is still a tap */
    down(500, 700); at(0.03); move(508, 712); at(0.03); lift(); at(1);
    call(c_shown);
    call(tap_hide); at(1); call(c_hidden);
    drag(TX, 700, 700 + 7 * lh + 5, 5, 0.04); call(c_hidden_dragged);
}
static void c_flick(void) { CHECK(show_kb == 0 && sb_off == 5 && ntyped == 0, "flick: keys %d off %d typed '%s'", show_kb, sb_off, typed); }
static void t_flick(void) {
    out_lines(1, 100);
    at(1); call(tap_hide); at(1);
    /* a quick flick: the only move comes in the same report as the lift, so
     * no EV_MOVE reaches the app, only the lift point in the tap */
    down(500, 400); at(0.03);
    add((item){.kind = I_TOUCH, .nev = 3, .ev = {ie(EV_ABS, ABS_MT_POSITION_Y, 400 + 5 * lh + 5), ie(EV_ABS, ABS_MT_TRACKING_ID, -1), ie(EV_SYN, SYN_REPORT, 0)}});
    at(0.6); call(c_flick);
}

/* 10. Drags across the text area type nothing; taps on keys, the extra row,
 * and the back arrow still work. */
static void c_nothing_typed(void) { CHECK(ntyped == 0 && show_kb == 1, "drag typed '%s' keys %d", typed, show_kb); }
static void tap_keys(void) {
    int x, y;
    key_xy('q', &x, &y); tap(x, y);
    key_xy(X_ESC, &x, &y); tap(x, y);
    key_xy(X_UP, &x, &y); tap(x, y);
}
static void c_typed(void) { CHECK(!strcmp(typed, "q\033\033[A"), "typed '%s'", typed); }
static int back_quit;
static void tap_back(void) { tap(60, 55); at(5); out("after back\r\n"); }
static void t_gestures(void) {
    out_lines(1, 100);
    at(1);
    drag(TX, TY, 1200, 8, 0.04); /* from the text area down onto the keyboard */
    call(c_nothing_typed);
    drag(TX, 800, 200, 8, 0.04); /* and up */
    call(c_nothing_typed);
    call(tap_keys); at(2); call(c_typed);
    call(tap_back);
}

/* 11. Clearing: 2J keeps the history, 3J forgets it. */
static void c_2j(void) { CHECK(hist_n == saved_n && saved_n > 0, "2J changed the history %d -> %d", saved_n, hist_n); }
static void c_3j(void) { CHECK(hist_n == 0 && sb_off == 0 && !sb_shown, "3J: kept %d off %d tag %d", hist_n, sb_off, sb_shown); check_view(0); }
static void t_clear(void) {
    out_lines(1, 100);
    at(1); call(c_n);
    out("\033[H\033[2J"); at(1); call(c_2j);
    drag(TX, TY, TY + 4 * lh + 5, 4, 0.04);
    out("\033[3J"); at(1); call(c_3j);
}

/* 12. Showing the keys shrinks the screen: the lines that leave the top are kept. */
static void t_resize(void) {
    out_lines(1, 30);
    at(1); call(tap_hide); at(1);
    out_lines(31, 80); at(1); call(c_n);
    down(500, 600); at(0.05); lift(); at(1); /* tap the text: keys come back, 14 rows fewer */
    call(check_continuity);
}

typedef struct { const char *name; void (*fn)(void); } test;
static const test tests[] = {
    {"history order and content", t_history},
    {"history bound", t_bound},
    {"attributes", t_attrs},
    {"drag shows the right lines", t_drag},
    {"move flood, refresh timing", t_flood},
    {"key and tag go to the bottom", t_bottom},
    {"new output while scrolled back", t_output},
    {"new output at the bound", t_output_top},
    {"full-screen programs", t_fullscreen},
    {"keys hidden: tap vs drag", t_hidden},
    {"flick without move reports", t_flick},
    {"gestures still work", t_gestures},
    {"clear", t_clear},
    {"keys shown: lines kept", t_resize},
};

int main(int argc, char **argv) {
    if (argc != 3) { fprintf(stderr, "usage: test fontdir picdir\n"); return 2; }
    font_dir = argv[1]; pic_dir = argv[2];
    npass = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED | MAP_ANON, -1, 0);
    nfail = npass + 1;
    int crashed = 0;
    for (unsigned i = 0; i < sizeof tests / sizeof *tests; i++) {
        int before = *nfail, pb = *npass;
        fflush(stdout);
        pid_t p = fork();
        if (p == 0) {
            test_name = tests[i].name;
            fake_fb = calloc(SW, SH);
            W = SW; H = SH; PITCH = SW; /* for the key layout below; fb_open sets the same */
            kb_layout();
            set_geometry(); /* cw, lh and rows, for the script; main does the same */
            expect_banner();
            st = vnow;
            tests[i].fn();
            int r = term_main();
            if (tests[i].fn == t_gestures) CHECK(cur < nitems, "the back arrow did not quit");
            else CHECK(cur == nitems, "the app quit before the script ended");
            CHECK(r == 0, "main returned %d", r);
            exit(0);
        }
        int stt;
        waitpid(p, &stt, 0);
        if (!WIFEXITED(stt) || WEXITSTATUS(stt)) { crashed++; printf("CRASH %s (status %d)\n", tests[i].name, stt); }
        printf("%-34s %3d checks, %d failed\n", tests[i].name, *npass - pb + *nfail - before, *nfail - before);
    }
    printf("total: %d checks passed, %d failed, %d tests crashed\n", *npass, *nfail, crashed);
    return *nfail || crashed;
}
