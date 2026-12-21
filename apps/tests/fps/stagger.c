/* stagger: can the display work on several parts of a moving picture at the same time? Shows noise in a box for a few seconds, puts the old screen back.
 *   whole      one refresh after another for the whole box
 *   strips K   K boxes beside each other, each on its own clock
 *   fields K   the whole box each time, but only every K-th dot (in a fixed pattern) changes: K refreshes are under way at once
 * Build: as fps.c. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
struct update { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; };
#define SEND 0x4048462Eu
#define TAKEN 0x40044637u
#define WAIT 0xC008462Fu
static int fd, W, H, P;
static unsigned char *fb, *old;
static uint32_t marker = 97000;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint32_t send(int x, int y, int w, int h, int wave, int full) {
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = 26};
    if (ioctl(fd, SEND, &u) < 0) perror("send");
    return marker;
}
static void done(uint32_t m) { uint32_t w[2] = {m, 0}; if (ioctl(fd, WAIT, w) < 0) perror("wait"); }
static void taken(uint32_t m) { if (ioctl(fd, TAKEN, &m) < 0) perror("taken"); }
static uint32_t seed = 7;
static uint32_t rnd(void) { seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5; return seed; }
/* Turns about a quarter of the dots of field k (of n) over. */
static void noise(int x, int y, int w, int h, int k, int n) {
    for (int j = y; j < y + h; j++) {
        unsigned char *r = fb + j * P; uint32_t b = 0;
        for (int i = x; i < x + w; i++) {
            if (!((i - x) & 15)) b = rnd();
            if (n == 1 || (n == 2 ? (i + j) % 2 : n == 3 ? (i + j) % 3 : (i & 1) + 2 * (j & 1)) == k) if (!(b >> ((i & 15) * 2) & 3)) r[i] ^= 0xFF;
        }
    }
}
static void run(const char *name, int x, int y, int w, int h, int strips, int fields, int many) {
    for (int j = y; j < y + h; j++) memset(fb + j * P + x, 255, w);
    done(send(x, y, w, h, 4, 0));
    int k = strips * fields; uint32_t m[64] = {0}; double take = 0, draw = 0, s = ms();
    for (int i = 0; i < many * k; i++) {
        int strip = i % strips, field = i / strips % fields, sh = h / strips / 8 * 8;
        if (i >= k) done(m[i % k]);
        double a = ms(); noise(x, y + strip * sh, w, sh, field, fields); double b = ms();
        m[i % k] = send(x, y + strip * sh, w, sh, 4, 0), taken(m[i % k]); take += ms() - b, draw += b - a;
    }
    for (int i = 0; i < k; i++) done(m[i]);
    double t = (ms() - s) / (many * k);
    printf("%-26s %4d x %4d: %6.1f ms each, %5.2f a second; each dot %5.2f a second; driver %.1f ms, noise %.1f ms\n", name, w, h, t, 1000 / t, 1000 / t / k, take / (many * k), draw / (many * k)), fflush(stdout);
}
int main(int c, char **v) {
    (void)v; struct fb_var_screeninfo a; struct fb_fix_screeninfo f;
    fd = open("/dev/fb0", O_RDWR);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &a) || ioctl(fd, FBIOGET_FSCREENINFO, &f)) return 1;
    W = a.xres, H = a.yres, P = f.line_length; fb = mmap(0, P * H, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); old = malloc(P * H); memcpy(old, fb, P * H);
    int n = c > 1 ? 8 : 12;
    run("whole, landscape", 128, 0, 816, 1448, 1, 1, n);
    run("whole, portrait", 0, 400, 1072, 600, 1, 1, n);
    run("half size", 200, 400, 640, 360, 1, 1, n);
    run("strips 2, landscape", 128, 0, 816, 1440, 2, 1, n);
    run("strips 4, landscape", 128, 0, 816, 1440, 4, 1, n);
    run("fields 2, landscape", 128, 0, 816, 1448, 1, 2, n);
    run("fields 3, landscape", 128, 0, 816, 1448, 1, 3, n);
    run("fields 4, landscape", 128, 0, 816, 1448, 1, 4, n);
    run("fields 2, portrait", 0, 400, 1072, 600, 1, 2, n);
    run("fields 4, portrait", 0, 400, 1072, 600, 1, 4, n);
    memcpy(fb, old, P * H), done(send(0, 0, W, H, 2, 1));
}
