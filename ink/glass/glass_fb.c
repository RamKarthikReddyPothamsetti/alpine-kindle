/* glass_fb.c: the real display, /dev/fb0. */
#define _GNU_SOURCE
#include "glass_inside.h"
#ifdef __linux__
#include <errno.h>
#include <fcntl.h>
#include <linux/fb.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

/* The driver's own structure and calls (mxcfb of the i.MX6, as this Kindle's kernel has it). */
struct update {
    uint32_t top, left, width, height, wave, full, marker, hist_bw, hist_gray;
    int32_t temp;
    uint32_t flags, alt[7];
};
_Static_assert(sizeof(struct update) == 72, "the driver's own size is part of the number of the call");
#define SEND 0x4048462Eu
#define TAKEN 0x40044637u
#define DONE 0xC008462Fu

static double now(void *me) {
    struct timespec t;
    (void)me;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static void row(void *me, int x, int y, int w, const uint8_t *codes) {
    glass_fb *f = me;
    memcpy(f->top + (long)y * f->pitch + x, codes, w);
}

static const uint8_t *lies(void *me, int y) {
    const glass_fb *f = me;
    return f->top + (long)y * f->pitch;
}

/* A signal, or no memory for the moment: tried again for a fifth of a second. */
static int ask(int fd, unsigned long what, void *with) {
    int r = -1;
    for (int i = 0; i < 40 && (r = ioctl(fd, what, with)) < 0
        && (errno == EINTR || errno == EAGAIN || errno == ENOMEM); i++)
        nanosleep(&(struct timespec){0, 5000000}, 0);
    return r;
}

static void done(void *me, unsigned m) {
    glass_fb *f = me;
    uint32_t w[2] = {m, 0};
    ask(f->fd, DONE, w);
}

static void taken(void *me, unsigned m) {
    glass_fb *f = me;
    uint32_t w = m;
    if (ask(f->fd, TAKEN, &w) < 0) done(me, m);
}

static unsigned send(void *me, box b, int mode, int full, int told) {
    glass_fb *f = me;
    if (++f->marker == 0) f->marker = 1;
    /* hist_bw and hist_gray: when dots of this refresh still move, the driver sends it once more after them, and then it takes
     * the mode from here, not from `wave`. The maker's DU stood here: every such A2 became a DU, took 260 ms instead of 118 and
     * gave the ink 21 pushes where the table of states counts on 9 (measured 24 Dec 2026). */
    struct update u = {.top = b.y, .left = b.x, .width = b.w, .height = b.h, .wave = mode, .full = full,
        .marker = f->marker, .hist_bw = mode, .hist_gray = mode, .temp = told};
    return ask(f->fd, SEND, &u) < 0 ? 0 : f->marker;
}

int glass_fb_open(glass_fb *f, glass_out *out) {
    struct fb_var_screeninfo a;
    struct fb_fix_screeninfo x;
    f->map = MAP_FAILED;
    f->fd = open("/dev/fb0", O_RDWR | O_CLOEXEC);
    if (f->fd >= 0 && !ioctl(f->fd, FBIOGET_VSCREENINFO, &a) && !ioctl(f->fd, FBIOGET_FSCREENINFO, &x)
        && a.xres == GLASS_W && a.yres == GLASS_H && a.bits_per_pixel == 8) {
        f->pitch = x.line_length;
        f->size = x.smem_len;
        f->map = mmap(0, x.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, f->fd, 0);
    }
    if (f->map == MAP_FAILED) {
        if (f->fd >= 0) close(f->fd);
        f->fd = -1;
        return -1;
    }
    f->top = f->map + (long)a.yoffset * f->pitch;
    f->marker = 0x1000000u + ((unsigned)now(0) & 0xFFFFFF); /* no number that another program still waits for */
    *out = (glass_out){f, row, send, taken, now, done, lies};
    return 0;
}

void glass_fb_close(glass_fb *f) {
    if (f->fd >= 0) {
        munmap(f->map, f->size);
        close(f->fd);
    }
    f->fd = -1;
}

int glass_fb_degrees(void) {
    int c = 99;
    FILE *f = fopen("/sys/devices/platform/imx-i2c.0/i2c-0/0-003c/max77696-adc.0/display_temp_c", "re");
    if (f) {
        if (fscanf(f, "%d", &c) != 1) c = 99;
        fclose(f);
    }
    return c;
}
#else
int glass_fb_open(glass_fb *f, glass_out *out) {
    (void)out;
    f->fd = -1;
    return -1;
}

void glass_fb_close(glass_fb *f) {
    (void)f;
}

int glass_fb_degrees(void) {
    return 99;
}
#endif
