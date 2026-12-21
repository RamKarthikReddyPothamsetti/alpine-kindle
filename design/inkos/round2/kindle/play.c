/* Second version: a picture marked 0xFFFF is a whole one with a clean flash (falling asleep, waking up).
 * play FILE [TIMES]: shows a doodle clip (round2/src/clip.js) on the Kindle and gives the screen back as it was.
 * Only the boxes that changed are sent, in the fast mode. It ends by itself, and cleanly on a signal. It refuses while a video plays.
 * With -DSIM (Mac): writes every picture it would show to standard output, for the test. */
#include <fcntl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include "../../../../desk/panel.h"
#define W 1072
#define H 1448
enum { GC16 = 2, A2 = 4, DU = 1, BOXES = 64 };
static int pitch = W, fbfd = -1;
static uint8_t *fb, *d, *end;
static volatile sig_atomic_t stop;
static void on_stop(int s) { (void)s; stop = 1; }
static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void nap(double ms) { if (ms > 0 && !stop) usleep((useconds_t)(ms * 1000)); }
static uint32_t marker = 91000;
static void refresh(int x, int y, int w, int h, int wave, int full) {
#ifndef SIM
    struct { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; } u = {.top = y, .left = x, .width = w, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = GC16, .temp = panel_temp()};
    _Static_assert(sizeof u == 72, "the PW3 kernel wants 72 bytes");
    if (ioctl(fbfd, 0x4048462Eu, &u) < 0) perror("send update");
#endif
    panel_sent(x, y, w, h, wave == A2, full, now_ms());
}
static void settle(void) {
#ifndef SIM
    uint32_t w[2] = {marker, 0};
    if (ioctl(fbfd, 0xC008462Fu, w) < 0) perror("wait");
#endif
}
static void finish_send(int x, int y, int w, int h, int a2) { refresh(x, y, w, h, a2 ? A2 : DU, 0), settle(); }
static int u16(const uint8_t *p) { return p[0] | p[1] << 8; }
/* One picture: its boxes into the glass. Returns their number, -1 if the file is not whole. */
static int flash; /* the last picture wants the clean flash */
static int draw(int box[][4]) {
    if (end - d < 2) return -1;
    int n = u16(d);
    d += 2;
    if ((flash = n == 0xFFFF)) n = 1;
    if (n > BOXES) return -1;
    for (int k = 0; k < n; k++) {
        if (end - d < 8) return -1;
        int x = u16(d), y = u16(d + 2), w = u16(d + 4), h = u16(d + 6);
        d += 8;
        if ((x | w) & 7 || !w || !h || x + w > W || y + h > H || end - d < (long)w / 8 * h) return -1;
        uint8_t row[W];
        for (int j = 0; j < h; j++, d += w / 8) {
            for (int i = 0; i < w; i++) row[i] = d[i >> 3] & 128 >> (i & 7) ? 0 : 255;
            memcpy(fb + (size_t)(y + j) * pitch + x, row, w);
        }
        box[k][0] = x, box[k][1] = y, box[k][2] = w, box[k][3] = h;
    }
    return n;
}
#ifndef SIM
/* Which program of ours is open (0 = Inkwell's home alone). */
static int now_top(void) {
    FILE *p = popen("pidof desk books web notes files term sketch settings wifi ai more 2>/dev/null", "r");
    int sum = 0, v;
    if (!p) return -1;
    while (fscanf(p, "%d", &v) == 1) sum = sum * 31 + v;
    pclose(p);
    return sum;
}
#endif
int main(int argc, char **argv) {
    int times = argc > 2 ? atoi(argv[2]) : 1, box[BOXES][4], bad = 0;
    FILE *f = argc > 1 ? fopen(argv[1], "rb") : 0;
    if (!f) return fprintf(stderr, "play FILE [TIMES]\n"), 2;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    rewind(f);
    uint8_t *file = size > 8 ? malloc(size) : 0;
    if (!file || fread(file, 1, size, f) != (size_t)size || memcmp(file, "INK1", 4)) return fprintf(stderr, "not a clip\n"), 2;
    fclose(f);
    end = file + size;
    int fps = u16(file + 4), count = u16(file + 6);
    if (fps < 1 || fps > 30) return 2;
#ifdef SIM
    fb = malloc(W * H);
#else
    if (!system("pidof video vid >/dev/null 2>&1")) return fprintf(stderr, "a video plays: not now\n"), 3;
    char s[32] = "";
    int fd = open("/sys/class/graphics/fb0/stride", O_RDONLY);
    if (fd < 0 || read(fd, s, sizeof s - 1) <= 0) return 4;
    close(fd), pitch = atoi(s), fbfd = open("/dev/fb0", O_RDWR);
    if (fbfd < 0 || pitch < W) return 4;
    fb = mmap(0, (size_t)pitch * H, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    if (fb == MAP_FAILED) return 4;
#endif
    uint8_t *keep = malloc((size_t)pitch * H);
    if (!keep) return 4;
    memcpy(keep, fb, (size_t)pitch * H);
#ifndef SIM
    int top = now_top();
#endif
    signal(SIGTERM, on_stop), signal(SIGINT, on_stop), signal(SIGHUP, on_stop);
    panel_start(fb, pitch, W, H);
    double late = 0, t0 = now_ms();
    for (int r = 0; r < times && !stop && !bad; r++) {
        d = file + 8;
        double due = now_ms();
        for (int n = 0; n < count && !stop; n++) {
            int k = draw(box);
            if (k < 0) { bad = 1; break; }
            if (!n || flash) refresh(0, 0, W, H, GC16, 1), settle(), due = now_ms(); /* the whole page once, clean */
            else for (int i = 0; i < k; i++) refresh(box[i][0], box[i][1], box[i][2], box[i][3], A2, 0);
#ifdef SIM
            fwrite(fb, 1, W * H, stdout);
            continue;
#endif
            double step = 1000. / fps, least = panel_ms(1) + 8; /* cold ink needs longer: then slower, not smeared */
            due += step > least ? step : least;
            double left = due - now_ms();
            if (left < 0) { if (-left > late) late = -left; due = now_ms(); }
            nap(left);
        }
    }
#ifndef SIM
    fprintf(stderr, "%d times %d pictures, %d a second, told %d degrees, %.0f ms late at most, %.1f s\n", times, count, fps, panel_told, late, (now_ms() - t0) / 1000);
    if (!bad) settle(), nap(PANEL_REST_MS), panel_finish(finish_send), nap(2500);
    /* The screen goes back only to the program that drew it. Desk closes itself after 5 minutes without a touch, also during a clip; its old
     * picture over Inkwell's home is then dead: no tap does what it shows (seen 20 Dec 2026). Exit 6 = the caller must open Desk again. */
    int same = now_top() == top;
    if (same) memcpy(fb, keep, (size_t)pitch * H), refresh(0, 0, W, H, GC16, 1), settle();
    if (!same) return fprintf(stderr, "another program has the screen now: open Desk again\n"), 6;
#endif
    return bad ? 5 : 0;
}
