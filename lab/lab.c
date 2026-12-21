/* lab: tests the Kindle's fast screen mode. Started from an Inkwell icon, so
 * the home screen waits and does not draw over it.
 *
 * Tap the picture: next sample screen. Bottom bar: cleaning method, pictures
 * from the Mac, close. The power button closes too, and so do five minutes
 * without a touch or a picture (Lab has no sleep of its own).
 *
 * Pictures are 1072 x 1448, one bit per pixel, 1 = black, leftmost pixel in
 * the top bit. From the Mac they arrive on a named pipe, which only someone
 * logged in over SSH can write to; no network port is opened. */
#include <errno.h>
#include <fcntl.h>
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

#define W 1072
#define H 1448
#define BAR_H 96
#define ROW (W / 8)
#define PIC (ROW * H)
#define BAR (ROW * BAR_H)
#define MAGIC "LAB1"
#define PIPE "/run/lab.pipe"
#define LOGFILE "/tmp/lab.log" /* /tmp is in memory, so this never reaches the drive */
#define TOUCH_STATE "/run/own/touch" /* Inkwell's apps hand the last finger position on here */
#define IDLE_MS (5 * 60 * 1000)
#define FLASH_EVERY 6

/* ---- unpacking and framing (also built on the Mac for tests) ---------------- */

static uint8_t spread[256][8];
static void spread_init(void) {
    for (int b = 0; b < 256; b++)
        for (int i = 0; i < 8; i++) spread[b][i] = b & (0x80 >> i) ? 0x00 : 0xFF;
}
static void unpack(const uint8_t *src, uint8_t *dst, int rows, int pitch) {
    for (int y = 0; y < rows; y++, dst += pitch)
        for (int i = 0; i < ROW; i++) memcpy(dst + i * 8, spread[*src++], 8);
}

/* Collects a byte stream into pictures, each sent as MAGIC then PIC bytes.
 * Returns how many bytes of p it used; *done is set when a picture is whole.
 * Bytes that are not a picture start are skipped, so it recovers from a
 * sender that stopped halfway. */
typedef struct { uint8_t pic[PIC]; int head, have; } frames;
static int frames_feed(frames *f, const uint8_t *p, int n, int *done) {
    int used = 0;
    *done = 0;
    while (used < n) {
        if (f->head < 4) {
            uint8_t c = p[used++];
            if (c == (uint8_t)MAGIC[f->head]) f->head++;
            else f->head = c == (uint8_t)MAGIC[0];
            f->have = 0;
            continue;
        }
        int take = PIC - f->have < n - used ? PIC - f->have : n - used;
        memcpy(f->pic + f->have, p + used, take);
        f->have += take;
        used += take;
        if (f->have == PIC) { f->head = f->have = 0; *done = 1; break; }
    }
    return used;
}

#ifndef LAB_TEST
#include <linux/input.h>

/* ---- screen --------------------------------------------------------------------- */

struct update { uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray; int32_t temp; uint32_t flags, alt[7]; };
_Static_assert(sizeof(struct update) == 72, "the PW3 kernel wants 72 bytes");
#define SEND_UPDATE 0x4048462Eu
#define WAIT_UPDATE 0xC008462Fu
enum { GC16 = 2, A2 = 4 };

static int fbfd, pitch;
static uint8_t *fb;
static uint32_t marker = 80000;

static int screen_open(void) {
    char s[64] = "";
    int fd = open("/sys/class/graphics/fb0/stride", O_RDONLY);
    if (fd < 0 || read(fd, s, sizeof s - 1) <= 0) return -1;
    close(fd);
    pitch = atoi(s);
    fbfd = open("/dev/fb0", O_RDWR);
    if (fbfd < 0 || pitch < W) return -1;
    fb = mmap(0, pitch * H, PROT_READ | PROT_WRITE, MAP_SHARED, fbfd, 0);
    return fb == MAP_FAILED ? -1 : 0;
}
static uint32_t refresh(int y, int h, int wave, int full) {
    struct update u = {.top = y, .width = W, .height = h, .wave = wave, .full = full, .marker = ++marker, .hist_bw = 1, .hist_gray = GC16, .temp = 0x1000};
    if (ioctl(fbfd, SEND_UPDATE, &u) < 0) perror("send update");
    return marker;
}
static void finish(uint32_t m) {
    uint32_t w[2] = {m, 0};
    if (ioctl(fbfd, WAIT_UPDATE, w) < 0) perror("wait for update");
}

static double now_ms(void) {
    struct timespec t;
    clock_gettime(CLOCK_REALTIME, &t); /* the clock that stamps touch events */
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

/* ---- touch ------------------------------------------------------------------------ */

/* The kernel's 16-byte record. Spelled out because the C library's own
 * version can have 64-bit times. */
struct record { uint32_t sec, usec; uint16_t type, code; int32_t value; };
_Static_assert(sizeof(struct record) == 16, "input record");

static int touchfd = -1, keyfd = -1, tx, ty;
static struct input_absinfo ax, ay;

static void input_open(void) {
    for (int n = 0; n < 8; n++) {
        char path[32], name[64] = "";
        struct input_absinfo a, b;
        snprintf(path, sizeof path, "/dev/input/event%d", n);
        int fd = open(path, O_RDONLY | O_NONBLOCK);
        if (fd < 0) continue;
        ioctl(fd, EVIOCGNAME(sizeof name), name);
        if (touchfd < 0 && !ioctl(fd, EVIOCGABS(ABS_MT_POSITION_X), &a) && !ioctl(fd, EVIOCGABS(ABS_MT_POSITION_Y), &b) && a.maximum > a.minimum && b.maximum > b.minimum) { touchfd = fd; ax = a; ay = b; }
        else if (keyfd < 0 && strstr(name, "onkey")) keyfd = fd;
        else close(fd);
    }
    /* The kernel leaves out a coordinate that has not changed since the last touch. */
    FILE *f = fopen(TOUCH_STATE, "r");
    if (f) { if (fscanf(f, "%d %d", &tx, &ty) != 2) tx = ty = 0; fclose(f); }
}

enum { NOTHING, DOWN, POWER };
/* Reads what is waiting. A touch counts when the finger lands, not when it lifts. */
static int input_read(double *when) {
    struct record r[64];
    int n, got = NOTHING;
    static int landing;
    while (keyfd >= 0 && (n = read(keyfd, r, sizeof r)) > 0)
        for (int i = 0; i < n / (int)sizeof *r; i++)
            if (r[i].type == EV_KEY && r[i].code == KEY_POWER && r[i].value == 1) got = POWER;
    while (touchfd >= 0 && (n = read(touchfd, r, sizeof r)) > 0)
        for (int i = 0; i < n / (int)sizeof *r; i++) {
            if (r[i].type == EV_ABS && r[i].code == ABS_MT_POSITION_X) tx = (r[i].value - ax.minimum) * (W - 1) / (ax.maximum - ax.minimum);
            if (r[i].type == EV_ABS && r[i].code == ABS_MT_POSITION_Y) ty = (r[i].value - ay.minimum) * (H - 1) / (ay.maximum - ay.minimum);
            if (r[i].type == EV_ABS && r[i].code == ABS_MT_TRACKING_ID && r[i].value >= 0) { landing = 1; *when = r[i].sec * 1e3 + r[i].usec / 1e3; }
            if (r[i].type == EV_SYN && r[i].code == SYN_REPORT && landing) { landing = 0; if (got != POWER) got = DOWN; }
        }
    return got;
}

/* ---- the app ------------------------------------------------------------------------ */

enum { NONE, WIPE, FLASH, METHODS };
static const char *const method_name[] = {"none", "wipe", "flash"};
static const char *const pic_file[] = {"home.bit", "page.bit", "tubes.bit", "waiting.bit"};
static const char *const bar_file[] = {"bar-none.bit", "bar-wipe.bit", "bar-flash.bit"};
static uint8_t pics[4][PIC], bars[METHODS][BAR];
static FILE *logf_;

static int load(const char *dir, const char *name, uint8_t *to, int size) {
    char path[256];
    snprintf(path, sizeof path, "%s/%s", dir, name);
    FILE *f = fopen(path, "rb");
    int ok = f && (int)fread(to, 1, size, f) == size && fgetc(f) == EOF;
    if (f) fclose(f);
    if (!ok) fprintf(stderr, "lab: %s is missing or has the wrong size\n", path);
    return ok;
}

/* Shows a sample picture with the bar over its foot. start is when the finger landed. */
static void show(const uint8_t *pic, int method, int flash, double start) {
    static int since_flash;
    double t0 = now_ms();
    if (method == WIPE && !flash) { memset(fb, 0xFF, pitch * H); finish(refresh(0, H, A2, 0)); }
    if (method == FLASH && ++since_flash >= FLASH_EVERY) flash = 1;
    if (flash) since_flash = 0;
    unpack(pic, fb, H - BAR_H, pitch);
    unpack(bars[method], fb + (H - BAR_H) * pitch, BAR_H, pitch);
    double t1 = now_ms();
    finish(refresh(0, H, flash ? GC16 : A2, flash));
    double t2 = now_ms();
    fprintf(logf_, "tap method=%s flash=%d react=%.0f draw=%.0f screen=%.0f total=%.0f\n", method_name[method], flash, t0 - start, t1 - t0, t2 - t1, t2 - start);
    fflush(logf_);
}

int main(int argc, char **argv) {
    const char *dir = argc > 1 ? argv[1] : "/root/lab";
    static frames in;
    static uint8_t buf[65536];
    int pic = 0, method = NONE, mac = 0, count = 0, r;
    double first = 0, last_data = 0, when = 0;

    signal(SIGPIPE, SIG_IGN);
    for (int i = 0; i < 4; i++) if (!load(dir, pic_file[i], pics[i], PIC)) return 1;
    for (int i = 0; i < METHODS; i++) if (!load(dir, bar_file[i], bars[i], BAR)) return 1;
    if (!(logf_ = fopen(LOGFILE, "a"))) logf_ = stderr;
    if (screen_open()) { fprintf(stderr, "lab: cannot open the screen\n"); return 1; }
    spread_init();
    input_open();
    if (touchfd < 0) { fprintf(stderr, "lab: no touch panel\n"); return 1; }
    unlink(PIPE);
    if (mkfifo(PIPE, 0600)) perror("lab: pipe");
    int pipefd = open(PIPE, O_RDWR | O_NONBLOCK); /* read-write, so it stays open between senders */

    show(pics[0], method, 1, now_ms());
    while (input_read(&when)) {} /* drop touches from before the first picture */
    double active = now_ms();
    for (;;) {
        struct pollfd p[3] = {{touchfd, POLLIN, 0}, {keyfd, POLLIN, 0}, {mac ? pipefd : -1, POLLIN, 0}};
        poll(p, 3, 1000);
        double t = now_ms();
        if (t < active) active = t; /* the clock was set back */
        if (t - active > IDLE_MS) break;

        int e = input_read(&when);
        if (e == POWER) break;
        if (e == DOWN) {
            active = t;
            if (ty >= H - BAR_H) {
                if (tx >= W * 2 / 3) break; /* close */
                if (tx >= W / 3) { mac = !mac; in.head = in.have = count = 0; show(pics[mac ? 3 : pic], method, 1, when); continue; }
                method = (method + 1) % METHODS;
                show(pics[mac ? 3 : pic], method, 1, when); /* start each method from a clean screen */
            } else if (!mac) {
                pic = (pic + 1) % 3;
                show(pics[pic], method, 0, when);
            }
            continue;
        }
        if (!mac || pipefd < 0) continue;
        if (in.head && t - last_data > 1000) in.head = in.have = 0; /* the sender gave up halfway */
        r = read(pipefd, buf, sizeof buf);
        for (int used = 0, done; r > 0 && used < r;) {
            last_data = t;
            used += frames_feed(&in, buf + used, r - used, &done);
            if (!done) continue;
            double a = now_ms();
            unpack(in.pic, fb, H - BAR_H, pitch); /* the bar stays, so Close always works */
            double b = now_ms();
            finish(refresh(0, H - BAR_H, A2, 0));
            active = now_ms();
            if (!count++) first = active;
            fprintf(logf_, "frame %d draw=%.0f screen=%.0f average=%.2f/s\n", count, b - a, active - b, count > 1 ? (count - 1) * 1e3 / (active - first) : 0);
            fflush(logf_);
        }
    }
    unlink(PIPE);
    FILE *f = fopen(TOUCH_STATE, "w");
    if (f) { fprintf(f, "%d %d\n", tx, ty); fclose(f); }
    return 0;
}
#endif
