/* modes: how long each refresh mode of the driver takes, on 8 x 8 dots in the bottom right corner, told 26 degrees. The time tells which table the driver
 * takes: a frame is 11.8 ms (A2 10 frames, DU 22, DU4 24, GC16 and GL16 38), and dots that get no push take next to nothing.
 *   modes        every mode number from 1 to 11; then DU4 from and to its greys; then five bands of the screen in five modes at once
 * Puts the old screen back. Build: zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s */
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
#define WAIT 0xC008462Fu
static int fd, W, H, P;
static unsigned char *fb;
static uint32_t marker = 95000;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint32_t send(int x, int y, int w, int h, int wave, int full) {
    struct update u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = 26};
    if (ioctl(fd, SEND, &u) < 0) { perror("send"); return 0; }
    return marker;
}
static void done(uint32_t m) { uint32_t w[2] = {m, 0}; if (m && ioctl(fd, WAIT, w) < 0) perror("wait"); }
static double dot(int grey, int wave, int full) {
    for (int y = H - 8; y < H; y++) memset(fb + y * P + W - 8, grey, 8);
    double s = ms(); done(send(W - 8, H - 8, 8, 8, wave, full)); return ms() - s;
}
int main(void) {
    struct fb_var_screeninfo a; struct fb_fix_screeninfo f;
    fd = open("/dev/fb0", O_RDWR);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &a) || ioctl(fd, FBIOGET_FSCREENINFO, &f)) return 1;
    W = a.xres, H = a.yres, P = f.line_length;
    fb = (unsigned char *)mmap(0, f.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0) + a.yoffset * P;
    unsigned char *old = malloc(P * H); memcpy(old, fb, P * H);
    for (int m = 1; m <= 11; m++) {
        dot(255, 2, 1);
        double b = dot(0, m, 0), w = dot(255, m, 0), stay = dot(255, m, 1);
        printf("mode %2d: white to black %3.0f, black to white %3.0f, white stays (full) %3.0f ms\n", m, b, w, stay);
    }
    int g[] = {0, 0x55, 0xAA, 0xFF, 0x33};
    for (int i = 0; i < 5; i++) { printf("DU4 from %02x:", g[i]); for (int j = 0; j < 4; j++) { dot(g[i], 2, 1); printf("  to %02x %3.0f", g[j], dot(g[j], 7, 0)); } printf(" ms\n"); }
    int way[5][2] = {{4, 0}, {7, 0}, {2, 0}, {5, 1}, {2, 1}}; /* A2, DU4, GC16, GL16 full, GC16 full */
    for (int turn = 0; turn < 2; turn++) {
        uint32_t m[5]; double s = ms();
        for (int i = 0; i < 5; i++) { for (int y = 120 + i * 224; y < 340 + i * 224; y++) memset(fb + y * P, turn ? 255 : 0, W); m[i] = send(0, 120 + i * 224, W, 220, way[i][0], way[i][1]); }
        printf("five bands at once, sent in %.0f ms, done after", ms() - s);
        for (int i = 0; i < 5; i++) { done(m[i]); printf(" %.0f", ms() - s); }
        printf(" ms\n");
    }
    memcpy(fb, old, P * H); done(send(0, 0, W, H, 2, 1));
    return 0;
}
