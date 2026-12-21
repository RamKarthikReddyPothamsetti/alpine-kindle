/* fps: how many pictures a second the panel can show, and what the time goes into. Draws moving bars over whatever is there, puts the old screen back.
 *   fps [N]    N pictures per way (default 10). Build: zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -s */
#include <fcntl.h>
#include <linux/fb.h>
#include <math.h>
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
static unsigned char *fb, *old, *page;
static uint32_t marker = 91000;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static uint32_t send(int y, int h, int wave, int full, int temp) {
    struct update u = {.top = y, .width = W, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = temp};
    if (ioctl(fd, SEND, &u) < 0) perror("send");
    return marker;
}
static void done(uint32_t m) { uint32_t w[2] = {m, 0}; if (ioctl(fd, WAIT, w) < 0) perror("wait"); }
static void draw(int by, int y0, int y1) { for (int y = y0; y < y1; y++) memcpy(fb + y * P, page + (y + by) % H * P, W); }
int main(int c, char **v) {
    struct fb_var_screeninfo a; struct fb_fix_screeninfo f;
    int n = c > 1 ? atoi(v[1]) : 10;
    fd = open("/dev/fb0", O_RDWR);
    if (fd < 0 || ioctl(fd, FBIOGET_VSCREENINFO, &a) || ioctl(fd, FBIOGET_FSCREENINFO, &f)) return 1;
    W = a.xres, H = a.yres, P = f.line_length;
    fb = (unsigned char *)mmap(0, f.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0) + a.yoffset * P;
    old = malloc(P * H), page = malloc(P * H); memcpy(old, fb, P * H); memset(page, 255, P * H);
    if (c > 1 && !strcmp(v[1], "finish")) {   /* does A2 take a dot to a grey without a push, so that DU can finish the push from there? Then DU has something to do and needs its time. */
        struct { const char *name; int from, a2, then; } t[] = {{"DU white, stays white", 255, 255, 255}, {"DU white, by A2 to 0x20, to white", 255, 0x20, 255}, {"DU black, stays black", 0, 0, 0}, {"DU black, by A2 to 0x30, to black", 0, 0x30, 0}, {"DU white to black", 255, 255, 0}, {"DU black to white", 0, 0, 255}};
        int X = W - 8, Y = H - 8;
        for (unsigned i = 0; i < sizeof t / sizeof *t; i++) {
            double took[2];
            int step[3] = {t[i].from, t[i].a2, t[i].then}, mode[3] = {2, 4, 1};
            for (int k = 0; k < 3; k++) {
                for (int y = Y; y < H; y++) memset(fb + y * P + X, step[k], 8);
                struct update u = {.top = Y, .left = X, .width = 8, .height = 8, .wave = mode[k], .full = k == 0, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = 26};
                double s = ms(); ioctl(fd, SEND, &u), done(marker); if (k) took[k - 1] = ms() - s;
            }
            printf("%-36s A2 %4.0f ms, DU %4.0f ms\n", t[i].name, took[0], took[1]), fflush(stdout);
        }
        for (int y = Y; y < H; y++) memcpy(fb + y * P + X, old + y * P + X - 8, 8);
        done(send(Y, 8, 2, 0, 26));
        return 0;
    }
    if (c > 1 && !strcmp(v[1], "dot")) {   /* every mode at every temperature, on a box of 8 x 8 dots in the lower right corner: the time does not depend on the size */
        int warm[] = {0x1000, 18, 22, 24, 26, 32, 40}, cold[] = {0, 4, 7, 10, 13, 16, 19}, *t = c > 2 ? cold : warm; static const char *name[] = {"", "DU", "GC16", "3", "A2", "GL16", "6", "7"};
        printf("told       "); for (int i = 0; i < 7; i++) t[i] == 0x1000 ? printf("    own") : printf("%7d", t[i]); puts("");
        for (int w = 1; w < 6; w++) if (w != 3 && (c < 3 || w == 1 || w == 4)) {
            printf("%-11s", name[w]);
            for (int i = 0; i < 7; i++) {
                double sum = 0;
                for (int k = 0; k < 2; k++) {
                    for (int y = H - 8; y < H; y++) memset(fb + y * P + W - 8, k % 2 ? 255 : 0, 8);
                    struct update u = {.top = H - 8, .left = W - 8, .width = 8, .height = 8, .wave = w, .marker = ++marker, .hist_bw = 1, .hist_gray = 2, .temp = t[i]};
                    double s = ms(); ioctl(fd, SEND, &u), done(marker), sum += ms() - s;
                }
                printf("%7.0f", sum / 2), fflush(stdout);
            }
            puts("");
        }
        for (int y = H - 8; y < H; y++) memcpy(fb + y * P + W - 8, old + y * P + W - 16, 8);
        done(send(H - 8, 8, 2, 0, 0x1000));
        return 0;
    }
    srand(4);
    for (int y = 40; y + 30 < H; y += 48) if (y / 48 % 6) for (int x = 60; x < 900 + rand() % 100;) { int w = 20 + rand() % 120; if (x + w > W - 60) break; for (int j = 0; j < 26; j++) for (int i = 0; i < w; i++) if ((i % 14 < 5) | (j % 12 < 4)) page[(y + j) * P + x + i] = 0; x += w + 18; }
    memset(fb, 255, P * H), done(send(0, H, 2, 1, 0x1000));
    double t0 = ms(); for (int i = 0; i < 10; i++) draw(i, 0, H); printf("draw a whole picture: %.1f ms\n", (ms() - t0) / 10);
    draw(0, 0, H); t0 = ms(); uint32_t m = send(0, H, 4, 0, 0x1000); printf("send it: %.1f ms\n", ms() - t0); done(m);
    int by = 0, temps[] = {0x1000, 22, 26, 30, 34, 38, 42, 46, 50};
    for (unsigned k = 0; k < sizeof temps / sizeof *temps; k++) {          /* one at a time, drawn while the one before is on its way */
        double worst = 0; t0 = ms();
        for (int i = 0; i < n; i++) { double s = ms(); draw(by += 24, 0, H), done(send(0, H, 4, 0, temps[k])); s = ms() - s; if (s > worst) worst = s; }
        printf("A2 %s %d: %.1f ms each, worst %.1f\n", temps[k] == 0x1000 ? "own temperature" : "as if", temps[k] == 0x1000 ? 0 : temps[k], (ms() - t0) / n, worst);
    }
    for (int k = 0; k < 2; k++) {                                            /* sent before the one before is finished: the driver waits for it */
        uint32_t last = 0; t0 = ms();
        for (int i = 0; i < n; i++) { draw(by += 24, 0, H); if (!k && last) done(last); last = send(0, H, 4, 0, 0x1000); if (k && i % 2) done(last); }
        done(last); printf("A2 %s: %.1f ms each\n", k ? "two queued" : "drawn ahead", (ms() - t0) / n);
    }
    { uint32_t q[3] = {0}; t0 = ms();                                         /* three bands, each on its own clock */
      for (int i = 0; i < 3 * n; i++) { int b = i % 3, y = b * H / 3, e = (b + 1) * H / 3; if (q[b]) done(q[b]); if (!b) by += 24; draw(by, y, e); q[b] = send(y, e - y, 4, 0, 0x1000); }
      for (int b = 0; b < 3; b++) done(q[b]); printf("three bands: %.1f ms for all three\n", (ms() - t0) / n); }
    for (int w = 1; w < 8; w++) if (w != 2 && w != 4) { draw(by += 24, 0, H); t0 = ms(); done(send(0, H, w, 0, 0x1000)); double one = ms() - t0; draw(by += 24, 0, H); t0 = ms(); done(send(0, H, w, 0, 0x1000)); printf("mode %d: %.1f, %.1f ms\n", w, one, ms() - t0); }
    memcpy(fb, old, P * H), done(send(0, H, 2, 1, 0x1000));
    return 0;
}
