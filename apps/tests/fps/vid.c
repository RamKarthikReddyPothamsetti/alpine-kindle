/* vid: plays files made by film, one after the other, and puts the old screen back. The number of squares under the picture says which one it is. */
#include <fcntl.h>
#include <linux/fb.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
struct update { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; };
#define SEND 0x4048462Eu
#define TAKEN 0x40044637u
#define WAIT 0xC008462Fu
static int fd, W, H, P; static unsigned char *fb, *old; static uint32_t marker = 120000;
static int told = 26;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint32_t send(int x, int y, int w, int h, int wave, int full) {
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = told};
    if (ioctl(fd, SEND, &u) < 0) perror("send");
    return marker;
}
static void done(uint32_t m) { uint32_t w[2] = {m, 0}; if (m) ioctl(fd, WAIT, w); }
static void taken(uint32_t m) { ioctl(fd, TAKEN, &m); }
static uint32_t T[256][8], M[8]; static int words;
static void tables(int dot, int step) { /* 8 dots -> bytes: each dot `dot` wide, every step-th */
    words = 8 * dot * step / 4; unsigned char b[64];
    for (int v = 0; v < 256; v++) { memset(b, 0, sizeof b); for (int i = 0; i < 8; i++) if (!(v & 0x80 >> i)) memset(b + i * dot * step, 255, dot); memcpy(T[v], b, sizeof T[v]); }
    memset(b, 0, sizeof b); for (int i = 0; i < 8; i++) memset(b + i * dot * step, 255, dot); memcpy(M, b, sizeof M);
}
int main(int c, char **v) {
    struct fb_var_screeninfo a; struct fb_fix_screeninfo f;
    fd = open("/dev/fb0", O_RDWR); if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &a) || ioctl(fd, FBIOGET_FSCREENINFO, &f)) return 1;
    W = a.xres, H = a.yres, P = f.line_length; fb = mmap(0, P * H, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0); old = malloc(P * H); memcpy(old, fb, P * H);
    static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
    for (int n = 1; n < c; n++) {
        int wave = 4; told = 26; { char *at = strchr(v[n], '@'); if (at) *at = 0, sscanf(at + 1, "%d,%d", &wave, &told); } /* FILE@WAVE,TEMPERATURE */
        FILE *in = fopen(v[n], "rb"); struct stat st; if (!in || stat(v[n], &st)) { perror(v[n]); continue; }
        unsigned char *d = malloc(st.st_size); if (!d || fread(d, 1, st.st_size, in) != (size_t)st.st_size) { puts("short"); fclose(in); free(d); continue; }
        fclose(in); uint16_t q[8]; memcpy(q, d + 4, 16);
        int x = q[0], y = q[1], w = q[2], h = q[3], dot = q[4], K = q[5], step = K == 1 ? 1 : 2, row = w / step / 8, rows = K == 4 ? h / 2 : h, pw = w * dot, ph = h * dot;
        double rate = q[6] / 100.0; size_t size = (size_t)row * rows; int many = (int)((st.st_size - 20) / size);
        unsigned char *mem = malloc((size_t)(pw + 64) * h); memset(mem, 255, (size_t)(pw + 64) * h); tables(dot, step);
        memset(fb, 255, P * H);
        for (int i = 0; i < n; i++) for (int j = 0; j < 24; j++) memset(fb + (H - 40 + j) * P + W / 2 - c * 20 + i * 40, 0, 24);
        { int t = told; told = 26, done(send(0, 0, W, H, 2, 1)), told = t; }
        uint32_t m[4] = {0}; int shown = 0, at = -1, late = 0; double s = ms(), draw = 0, drv = 0, wait = 0;
        for (;;) {
            double t0 = ms(); done(m[shown % K]); wait += ms() - t0;
            int want = (int)((ms() - s) * rate / 1000), i = at + 1; /* the next field in turn, as near to the clock as it goes */
            while (i % K != shown % K) i++;
            while (i + K <= want) i += K, late++;
            if (i >= many) break;
            double until = s + i * 1000 / rate - ms(); if (until > 0) usleep((useconds_t)(until * 1000));
            double b = ms(); const unsigned char *src = d + 20 + size * i; int k = i % K;
            for (int r = 0; r < rows; r++, src += row) {
                int yy = K == 4 ? r * 2 + FY[k] : r, off = (K == 1 ? 0 : K == 2 ? (yy + k) & 1 : FX[k]) * dot; unsigned char *line = mem + (size_t)yy * (pw + 64);
                uint32_t *o = (uint32_t *)(void *)line; uint32_t e[8];
                if (!off) for (int g = 0; g < row; g++, o += words) for (int z = 0; z < words; z++) o[z] = (o[z] & ~M[z]) | T[src[g]][z];
                else for (int g = 0; g < row; g++, o += words) for (int z = 0; z < words; z++) { /* the dots between: shifted by one */
                    uint32_t mm = dot == 1 ? M[z] << 8 : M[z] << 16, tt = dot == 1 ? T[src[g]][z] << 8 : T[src[g]][z] << 16; o[z] = (o[z] & ~mm) | tt; }
                (void)e; for (int z = 0; z < dot; z++) memcpy(fb + (y + yy * dot + z) * P + x, line, pw);
            }
            double e = ms(); m[shown % K] = send(x, y, pw, ph, wave, 0), taken(m[shown % K]); drv += ms() - e, draw += e - b; at = i, shown++;
        }
        for (int i = 0; i < K; i++) done(m[i]);
        double t = (ms() - s) / 1000;
        printf("%d %-18s %4d x %4d dots of %d, %d fields: %5.1f refreshes a second (each dot %4.1f), %d left out; drawing %.1f ms, driver %.1f ms, waiting %.1f ms\n", n, strrchr(v[n], '/') ? strrchr(v[n], '/') + 1 : v[n], w, h, dot, K, shown / t, shown / t / K, late, draw / shown, drv / shown, wait / shown), fflush(stdout);
        free(d), free(mem); usleep(600000);
    }
    told = 26, memcpy(fb, old, P * H), done(send(0, 0, W, H, 2, 1));
}
