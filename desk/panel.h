/* panel.h: tells the display how warm it really is, and finishes what its fast mode began. Used by Desk (desk.c) and by
 * every app (apps/eink.patch).
 *
 * The driver takes the display for about 18 degrees, whatever its sensor says. Warm ink then gets more than it needs and cold
 * ink far too little. The maker's table in the display has fourteen ranges, from 0 degrees up (apps/tests/fps/waveform.py); one
 * frame is 11.8 ms. Measured on the Kindle at 32 degrees (20 Dec 2026, apps/tests/fps): told 18 | 22 | 26, a black-and-white
 * refresh (A2) of the whole screen takes 204 | 169 | 145 ms and a clean one (GC16, GL16) 666 | 561 | 466 ms. Above 26 nothing
 * gets faster. Near 0 degrees the same two take 0.44 s and 1.6 s: the ink is that slow, and less leaves nothing to read. */
#ifndef PANEL_H
#define PANEL_H
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define PANEL_SENSOR "/sys/devices/platform/imx-i2c.0/i2c-0/0-003c/max77696-adc.0/display_temp_c"
enum { PANEL_OWN = 0x1000 };

/* Frames of each mode, and the steps that finish a dot (see below): 1, 2 or 3 of panel_step, 0 for none. */
static const struct { int below, a2, du, gc, step[2]; } panel_range[] = {
    {3, 35, 73, 131, {2, 1}}, {6, 31, 65, 116, {2, 1}}, {9, 28, 57, 102, {3}}, {12, 24, 51, 90, {3}}, {15, 21, 43, 77, {2}},
    {18, 17, 37, 66, {2}}, {21, 15, 31, 55, {1}}, {24, 12, 26, 46, {1}}, {PANEL_OWN, 10, 22, 38, {1}}, {PANEL_OWN + 1, 15, 31, 55, {0}}};
static int panel_told = PANEL_OWN, panel_force = -1;
static inline int panel_at(void) { int i = 0; while (panel_told >= panel_range[i].below) i++; return i; }
/* For the temp field of each refresh: what the sensor says less 2, so that the ink rather gets a little more. The sensor is read
 * again every 50 refreshes; that takes no time worth counting. */
static inline int panel_temp(void) {
    static int left;
    int c = 99;
    if (panel_force >= 0) return panel_force;
    if (left-- > 0) return panel_told;
    left = 50;
    FILE *f = fopen(PANEL_SENSOR, "r");
    if (f) { if (fscanf(f, "%d", &c) != 1) c = 99; fclose(f); }
    return panel_told = c >= 60 || c < -30 ? PANEL_OWN : c >= 28 ? 26 : c > 2 ? c - 2 : 0;
}
/* How long a refresh of the whole screen takes now: the fast one or the clean one; and DU. */
static inline int panel_ms(int black_and_white) { int i = panel_at(); return black_and_white ? (panel_range[i].a2 * 118 + 270) / 10 : (panel_range[i].gc * 118 + 210) / 10; }
static inline int panel_du_ms(void) { return (panel_range[panel_at()].du * 118 + 270) / 10; }

/* ---- finishing what the fast mode began ------------------------------------------------------------------------------
 *
 * The maker's table needs 21 pushes (at 24 degrees and more) to turn a dot fully black or white; A2 gives 9. That is why fast
 * pages look pale and old ones shine through. So, once the screen has been still for a moment, the dots that changed since they
 * last were fully black or white get the pushes they lack. No flash: every push goes the way the dot went already. The table
 * has no mode for it, but a way: A2 takes a dot to a dark grey without a single push (only the display's memory changes), and
 * from some greys DU pushes one way only. It does so for both black and white, with the same number of pushes, in three of its
 * ranges. Each refresh may name its own range, so these three steps serve every temperature: 15 pushes, 24 or 27, or two steps
 * after each other. A dot gets as many pushes to white as to black. That matters: a charge that adds up would wear the ink out. */
enum { PANEL_REST_MS = 600 };
static const struct { int told, frames, to_white, to_black; } panel_step[] = {{0, 0, 0, 0}, {26, 22, 0x20, 0x40}, {20, 31, 0x10, 0x50}, {17, 37, 0x10, 0x30}};
static struct {
    unsigned char *glass, *shown, *solid; /* the frame buffer; what the display was sent last; what each dot was when it last got all its pushes */
    int pitch, w, h, x0, y0, x1, y1;      /* the box of what A2 changed since */
    double last;                          /* when A2 was sent last (a picture that plays gets DU, and does not hold this up) */
    int off;                              /* no memory, or it is finishing just now */
} panel_it;

/* The screen is this program's from now on. What others left on it counts as finished. */
static inline void panel_start(unsigned char *glass, int pitch, int w, int h) {
    size_t n = (size_t)pitch * h;
    if (n != (size_t)panel_it.pitch * panel_it.h) free(panel_it.shown), free(panel_it.solid), panel_it.shown = panel_it.solid = 0;
    if (!panel_it.shown) panel_it.shown = malloc(n), panel_it.solid = malloc(n);
    panel_it.off = !panel_it.shown || !panel_it.solid;
    panel_it.glass = glass, panel_it.pitch = pitch, panel_it.w = w, panel_it.h = h, panel_it.x0 = panel_it.x1 = 0;
    if (!panel_it.off) memcpy(panel_it.shown, glass, n), memcpy(panel_it.solid, glass, n);
}
/* Told of every refresh, right after it was sent. fast: A2. full: every dot is pushed, also one that stays. */
static inline void panel_sent(int x, int y, int w, int h, int fast, int full, double now) {
    if (panel_it.off || !panel_it.glass) return;
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > panel_it.w) w = panel_it.w - x;
    if (y + h > panel_it.h) h = panel_it.h - y;
    if (w <= 0 || h <= 0) return;
    unsigned char row[4096]; /* the glass is slow to read dot by dot: 175 ms for the screen, in whole rows 10 */
    if (w > (int)sizeof row) return;
    for (int j = y; j < y + h; j++) {
        size_t at = (size_t)j * panel_it.pitch + x;
        unsigned char *was = panel_it.shown + at, *s = panel_it.solid + at;
        memcpy(row, panel_it.glass + at, w);
        if (full && !fast) memcpy(s, row, w);
        else if (!fast && memcmp(row, was, w)) for (int i = 0; i < w; i++) if (row[i] != was[i]) s[i] = row[i];
        memcpy(was, row, w);
    }
    if (!fast) return;
    panel_it.last = now;
    if (panel_it.x1 <= panel_it.x0) panel_it.x0 = x, panel_it.y0 = y, panel_it.x1 = x + w, panel_it.y1 = y + h;
    if (x < panel_it.x0) panel_it.x0 = x;
    if (y < panel_it.y0) panel_it.y0 = y;
    if (x + w > panel_it.x1) panel_it.x1 = x + w;
    if (y + h > panel_it.y1) panel_it.y1 = y + h;
}
/* Not yet: a finger is, or was just, on the glass, and what it asked for may still come. */
static inline void panel_hold(double now) { panel_it.last = now; }
/* In how many ms it is time to finish; 1e9: nothing to do. */
static inline double panel_due(double now) { return panel_it.off || panel_it.x1 <= panel_it.x0 || !panel_range[panel_at()].step[0] ? 1e9 : panel_it.last + PANEL_REST_MS - now; }
/* send(x, y, w, h, a2): a refresh of this box of the glass, with A2 or with DU; it must come back only when the driver has taken the
 * dots in. Returns for how many ms the display is busy with it, 0 if there was nothing to finish. */
static inline int panel_finish(void (*send)(int, int, int, int, int)) {
    int x = panel_it.x0, y = panel_it.y0, w = panel_it.x1 - x, h = panel_it.y1 - y, many = 0, frames = 0;
    const int *step = panel_range[panel_at()].step;
    panel_it.x0 = panel_it.x1 = 0;
    unsigned char *keep = w > 0 ? malloc((size_t)w * h) : 0;
    if (!keep) return 0;
    for (int j = 0; j < h; j++) memcpy(keep + (size_t)j * w, panel_it.glass + (size_t)(y + j) * panel_it.pitch + x, w);
    panel_it.off = 1;
    for (int k = 0; k < 2 && step[k]; k++) {
        many = 0;
        for (int j = 0; j < h; j++) {
            size_t row = (size_t)(y + j) * panel_it.pitch + x;
            unsigned char *g = panel_it.glass + row, *c = panel_it.shown + row, *s = panel_it.solid + row;
            for (int i = 0; i < w; i++) {
                int need = c[i] != s[i] && (c[i] == 0 || c[i] == 0xFF);
                g[i] = need ? c[i] ? panel_step[step[k]].to_white : panel_step[step[k]].to_black : c[i], many += need;
            }
        }
        if (many) panel_force = 26, send(x, y, w, h, 1);
        for (int j = 0; j < h; j++) memcpy(panel_it.glass + (size_t)(y + j) * panel_it.pitch + x, panel_it.shown + (size_t)(y + j) * panel_it.pitch + x, w);
        if (!many) break;
        panel_force = panel_step[step[k]].told, send(x, y, w, h, 0);
        frames += 10 + panel_step[step[k]].frames;
    }
    panel_force = -1, panel_it.off = 0;
    for (int j = 0; j < h; j++) {
        size_t row = (size_t)(y + j) * panel_it.pitch + x;
        memcpy(panel_it.solid + row, panel_it.shown + row, w), memcpy(panel_it.glass + row, keep + (size_t)j * w, w);
    }
    free(keep);
    return frames * 118 / 10;
}
#endif
