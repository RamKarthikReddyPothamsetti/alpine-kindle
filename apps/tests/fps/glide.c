/* glide: a long page under the finger, drawn in four ways, to pick one by eye. FILE: 1 bit a dot, 1 = black, 136 bytes a row; its first BAR rows are the bar with the buttons.
 * First try (20 Dec 2026, 15:47): four refreshes under way as in the video, each with every fourth dot, or with every dot that is free: 20 a second, but he sees them all smear ("everything except 1").
 * Now he mixes it himself. Three knobs in the bar, a tap goes to the next value:
 *   Parts 1 2 3 4        so many refreshes are under way at once; 1 = the whole page, then wait, as the browser did: 7 a second
 *   Dots | Lines | Bands | Free    what a part is: every n-th dot; every n-th line of the page; a piece of the height, with all its dots; every dot that no refresh works on
 *   Ink 9 12 14 16       pushes a dot gets: more is blacker at once and takes longer. With 9 the rest comes 0.6 s after the end of the drag, without a flash
 * Numbers of every drag go to /tmp/glide.log. `glide FILE auto` drags by itself, for measuring. Build: as fps.c. */
#include <fcntl.h>
#include <linux/fb.h>
#include <linux/input.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include "../../../desk/panel.h"
enum { W = 1072, H = 1448, BAR = 96, TALL = H - BAR, ROW = 136, WORDS = ROW / 4, CELLS = 4, A2 = 4, DU = 1, GC = 2 };
struct update { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; };
#define SEND 0x4048462Eu
#define TAKEN 0x40044637u
#define WAIT 0xC008462Fu
static const struct { int wave, told, pushes; } ink[4] = {{A2, 26, 9}, {DU, 40, 12}, {DU, 35, 14}, {DU, 32, 16}};
enum { DOTS, LINES, BANDS, FREE, KINDS };
static int parts = 2, kind = DOTS, push;
static int band(int k) { return k >= parts ? TALL : k * (TALL / 8 / parts) * 8; } /* where band k begins */
static int fd, touch = -1, P;
static struct input_absinfo ax, ay;
static unsigned char *fb, bytes8[256][8];
static uint32_t *labels, *page, marker = 99000, under[4], cur[TALL * WORDS], busy[3][TALL * WORDS];
static int rows;
static volatile sig_atomic_t ended;
static void end(int s) { (void)s; ended = 1; }
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint32_t send(int x, int y, int w, int h, int wave, int full, int told) {
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = DU, .hist_gray = GC, .temp = told ? told : panel_temp()};
    if (ioctl(fd, SEND, &u) < 0) perror("send");
    uint32_t m = marker; ioctl(fd, TAKEN, &m);
    if (!told) panel_sent(x, y, w, h, wave == A2, full, ms()); /* it reads the glass, 10 ms: for the quick ways once, at the end */
    return marker;
}
static void done(uint32_t m) { uint32_t w[2] = {m, 0}; if (m) ioctl(fd, WAIT, w); }
static void finish(int x, int y, int w, int h, int a2) { struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = a2 ? A2 : DU, .marker = ++marker, .hist_bw = DU, .hist_gray = GC, .temp = panel_temp()}; ioctl(fd, SEND, &u); uint32_t m = marker; ioctl(fd, TAKEN, &m); }
/* Brings the glass nearer to the page at OFF; returns how many words of dots are still missing (it was not their turn, or they were not free). */
static int draw(int off, int step, int *drawn) {
    static const uint32_t third[3] = {0x49249249u, 0x92492492u, 0x24924924u}; /* bits 0 3 6.., 1 4 7.., 2 5 8.. */
    int left = 0, n = parts, k = step % n; *drawn = 0;
    uint32_t *now = n > 1 ? busy[step % (n - 1)] : 0;
    for (int y = 0; y < TALL; y++) {
        const uint32_t *t = page + (BAR + off + y) * WORDS; uint32_t *c = cur + y * WORDS; unsigned char *out = fb + (BAR + y) * P;
        uint32_t line = n == 1 || kind == FREE ? ~0u : kind == LINES ? y % n == k ? ~0u : 0 : kind == BANDS ? y >= band(k) && y < band(k + 1) ? ~0u : 0 :
            n == 2 ? (y + k) & 1 ? 0xAAAAAAAAu : 0x55555555u : n == 4 ? (y & 1) != (k & 1) ? 0 : (k == 1 || k == 2) ? 0xAAAAAAAAu : 0x55555555u : 0;
        for (int i = 0; i < WORDS; i++) {
            uint32_t want = t[i] ^ c[i], work = 0, field = kind == DOTS && n == 3 ? third[(step + 2 * (2 * i + y)) % 3] : line; int at = y * WORDS + i;
            if (n > 1) for (int b = 0; b < n - 1; b++) work |= busy[b][at]; /* also the oldest: only the one before it is done */
            uint32_t ch = want & ~work & field;
            if (now) now[at] = ch;
            if (want != ch) left++;
            if (!ch) continue;
            c[i] ^= ch, ++*drawn;
            for (int b = 0; b < 4; b++) if (ch >> b * 8 & 255) memcpy(out + i * 32 + b * 8, bytes8[c[i] >> b * 8 & 255], 8);
        }
    }
    return left;
}
/* The file begins with the cells of the bar: for each cell its values below each other, BAR rows each (only the cell's own columns count). */
static void bar(void) {
    int at[CELLS] = {parts - 1, parts == 1 ? KINDS : kind, push, 0};
    for (int y = 0; y < BAR; y++) for (int i = 0; i < ROW; i++) memcpy(fb + y * P + i * 8, bytes8[((unsigned char *)(labels + (at[i * 8 * CELLS / W < CELLS ? i * 8 * CELLS / W : CELLS - 1] * BAR + y) * WORDS))[i]], 8);
    done(send(0, 0, W, BAR, DU, 0, 0));
}
/* The finger: where it is, or -1. Takes what waits, or waits up to `wait` ms for something. */
static int fx = -1, fy = -1, down;
static int finger(int wait) {
    struct pollfd p = {touch, POLLIN, 0}; struct input_event e; static int slot, x, y;
    int some = 0;
    while (poll(&p, 1, some ? 0 : wait) > 0 && read(touch, &e, sizeof e) == sizeof e) {
        some = 1;
        if (e.type == EV_ABS && e.code == ABS_MT_SLOT) slot = e.value;
        else if (slot) continue;
        else if (e.type == EV_ABS && e.code == ABS_MT_TRACKING_ID) { if (e.value < 0) { down = 0; return 1; } down = 1; }
        else if (e.type == EV_ABS && e.code == ABS_MT_POSITION_X) x = (e.value - ax.minimum) * (W - 1) / (ax.maximum - ax.minimum);
        else if (e.type == EV_ABS && e.code == ABS_MT_POSITION_Y) y = (e.value - ay.minimum) * (H - 1) / (ay.maximum - ay.minimum);
        else if (e.type == EV_SYN) fx = x, fy = y;
    }
    return some;
}
static int most(void) { return rows - BAR - TALL; }
static int clamp(int v) { return v < 0 ? 0 : v > most() ? most() : v; }
static int step, off;
/* One refresh; 0 if there was nothing to draw. */
static double took_draw, took_send; static int count;
static int go(int *left) {
    int n = parts, k = step % parts, some; double a; int told = parts == 1 && !push ? 0 : ink[push].told, y0 = kind == BANDS && n > 1 ? band(k) : 0, y1 = kind == BANDS && n > 1 ? band(k + 1) : TALL;
    done(under[step % n]); under[step % n] = 0;
    a = ms(); *left = draw(off, step, &some); double b = ms();
    if (some) under[step % n] = send(0, BAR + y0, W, y1 - y0, ink[push].wave, 0, told), count++, took_draw += b - a, took_send += ms() - b;
    if (some && n == 1) done(under[0]), under[0] = 0;
    step++;
    return some;
}
static void settle(void) { int left = 1; for (int i = 0; i < 12 && left; i++) if (!go(&left) && left) usleep(12000); if (parts > 1 || push) panel_sent(0, BAR, W, TALL, ink[push].wave == A2, 0, ms()); }
static void tell(const char *what, double t) {
    FILE *f = fopen("/tmp/glide.log", "a");
    if (f) fprintf(f, "%d parts, %s, %d pushes, %s: %d refreshes in %.0f ms = %.1f a second; drawing %.1f ms, driver %.1f ms\n", parts, (const char *[]){"dots", "lines", "bands", "free"}[kind], ink[push].pushes, what, count, t, count * 1000 / t, took_draw / (count ? count : 1), took_send / (count ? count : 1)), fclose(f);
    count = 0, took_draw = took_send = 0;
}
static void fresh(void) {
    for (int i = 0; i < 4; i++) done(under[i]), under[i] = 0;
    memset(busy, 0, sizeof busy);
    for (int y = 0; y < TALL; y++) for (int i = 0; i < ROW; i++) memcpy(fb + (BAR + y) * P + i * 8, bytes8[((unsigned char *)(page + (BAR + off + y) * WORDS))[i]], 8);
    memcpy(cur, page + (BAR + off) * WORDS, sizeof cur), done(send(0, 0, W, H, GC, 1, 0));
}
int main(int c, char **v) {
    struct fb_fix_screeninfo f; struct stat st; int in = c > 1 ? open(v[1], O_RDONLY) : open("/root/apps/glide.page", O_RDONLY);
    if (in < 0 || fstat(in, &st)) return perror("page"), 1;
    rows = st.st_size / ROW, labels = mmap(0, rows * ROW, PROT_READ, MAP_PRIVATE, in, 0), page = labels + (KINDS + 1 - 1) * BAR * WORDS, rows -= KINDS * BAR; /* the page begins under the last row of labels */
    fd = open("/dev/fb0", O_RDWR); if (fd < 0 || ioctl(fd, FBIOGET_FSCREENINFO, &f)) return perror("fb0"), 1;
    P = f.line_length, fb = mmap(0, P * H, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    for (int i = 0; i < 256; i++) for (int b = 0; b < 8; b++) bytes8[i][b] = i >> b & 1 ? 0 : 255;
    char name[32]; for (int i = 0; i < 8 && touch < 0; i++) { snprintf(name, sizeof name, "/dev/input/event%d", i); int t = open(name, O_RDONLY | O_NONBLOCK); if (t < 0) continue;
        if (!ioctl(t, EVIOCGABS(ABS_MT_POSITION_X), &ax) && !ioctl(t, EVIOCGABS(ABS_MT_POSITION_Y), &ay) && ax.maximum > ax.minimum && ay.maximum > ay.minimum) touch = t; else close(t); }
    if (touch < 0) return fprintf(stderr, "no touch panel\n"), 1;
    signal(SIGTERM, end), signal(SIGINT, end); ioctl(touch, EVIOCGRAB, 1); /* the app below gets nothing of it */
    unsigned char *old = malloc(P * H); memcpy(old, fb, P * H);
    panel_start(fb, P, W, H); fresh(), bar();
    if (c > 2) {
        for (parts = 1; parts <= 4; parts++) for (kind = 0; kind < (parts > 1 ? KINDS : 1); kind++) for (push = 0; push < 4 && !ended; push += 2) {
            bar(); double s = ms(), t; int left; count = 0; while ((t = ms() - s) < 1500) { off = clamp((int)(500 - 500 * cos(t / 1500 * 2 * M_PI))); if (!go(&left)) usleep(3000); } tell("by itself", ms() - s); settle();
            if (memcmp(cur, page + (BAR + off) * WORDS, sizeof cur)) printf("parts %d kind %d: not the page at rest\n", parts, kind);
        }
        goto back;
    }
    double last = ms();
    while (!ended && ms() - last < 600000) {
        double due = panel_due(ms()); int wait = due > 1000 ? 1000 : due < 0 ? 0 : (int)due;
        if (!finger(wait) && panel_due(ms()) <= 0) panel_finish(finish);
        if (!down) continue;
        for (int i = 0; i < 5 && down && fy < 0; i++) finger(20);
        last = ms();
        if (fy < BAR) {
            int at = fx * CELLS / W; while (down && !ended) finger(200);
            if (at == CELLS - 1) break;
            settle(); if (at == 0) parts = parts % 4 + 1; else if (at == 1) kind = parts == 1 ? kind : (kind + 1) % KINDS; else push = (push + 1) % 4;
            fresh(), bar(); continue;
        }
        int from = fy, was = off, left = 0; double s = ms(); count = 0;
        while (down && !ended) { off = clamp(was + from - fy); panel_hold(ms()); if (!go(&left)) finger(10); else finger(0); }
        settle(), tell("finger", ms() - s), last = ms(), fx = fy = -1;
    }
back:
    for (int i = 0; i < 4; i++) done(under[i]);
    memcpy(fb, old, P * H), done(send(0, 0, W, H, GC, 1, 0));
    return 0;
}
