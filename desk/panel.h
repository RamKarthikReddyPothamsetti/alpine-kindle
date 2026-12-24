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
 * after each other. There and back with A2 does not bring the ink home (seen on film, 24 Dec 2026; NOTES.md): such a dot looks right and stays pale for minutes.
 * So every dot that A2 has moved gets the rest of its pushes, also one that is again what it was. A few more than it takes only press it against the wall. */
enum { PANEL_REST_MS = 600, PANEL_LATEST_MS = 4000, PANEL_PALE = 0x80 }; /* LATEST: small places that keep changing here and there put it off no longer than this */
static const struct { int told, frames, to_white, to_black; } panel_step[] = {{0, 0, 0, 0}, {26, 22, 0x20, 0x40}, {20, 31, 0x10, 0x50}, {17, 37, 0x10, 0x30}};
static struct {
    unsigned char *glass, *shown, *solid; /* the frame buffer; what the display was sent last; what each dot was when it last got all its pushes, PANEL_PALE: A2 has moved it since */
    unsigned char *turned;                /* 0xFF: the display shows this dot turned (dark mode), 0: as it is */
    int known;                            /* `turned` is: the first refresh says how what others left here lies */
    int pitch, w, h, x0, y0, x1, y1;      /* the box of what A2 changed since */
    double last;                          /* when A2 was sent last, except for a picture that plays */
    double since;                         /* from here on something waited to be finished, and neither a finger, a film nor most of the page moved */
    int off;                              /* no memory, or it is finishing just now */
} panel_it;
/* A picture in the page that plays: one small place that changes again and again. The page around it rests, and is finished meanwhile; its own place when it stops. */
static struct { int x, y, w, h, n, on; double last; } panel_play;
enum { PANEL_PLAYS = 3 }; /* so many changes, each within PANEL_REST_MS after the one before */
static inline void panel_plays(int x, int y, int w, int h, double now) {
    int again = panel_play.n && now - panel_play.last < PANEL_REST_MS && x < panel_play.x + panel_play.w && panel_play.x < x + w && y < panel_play.y + panel_play.h && panel_play.y < y + h;
    if (again) {
        int r = x + w > panel_play.x + panel_play.w ? x + w : panel_play.x + panel_play.w, b = y + h > panel_play.y + panel_play.h ? y + h : panel_play.y + panel_play.h;
        if (panel_play.x < x) x = panel_play.x;
        if (panel_play.y < y) y = panel_play.y;
        w = r - x, h = b - y;
    }
    panel_play.n = (long)w * h * 4 > (long)panel_it.w * panel_it.h ? 0 : again ? panel_play.n + 1 : 1; /* so large a place is the page that moves */
    panel_play.x = x, panel_play.y = y, panel_play.w = w, panel_play.h = h, panel_play.last = now;
}

static inline int panel_alone(void) { return panel_play.n >= PANEL_PLAYS && panel_it.x0 >= panel_play.x && panel_it.y0 >= panel_play.y && panel_it.x1 <= panel_play.x + panel_play.w && panel_it.y1 <= panel_play.y + panel_play.h; } /* nothing else waits */
/* The display turns what is sent now (dark mode). Said before each panel_sent(), and before panel_finish(), whose greys tell the display which way to push: they are turned beforehand. */
static int panel_dark;

/* The screen is this program's from now on. What others left on it counts as finished. */
static inline void panel_start(unsigned char *glass, int pitch, int w, int h) {
    size_t n = (size_t)pitch * h;
    if (n != (size_t)panel_it.pitch * panel_it.h) free(panel_it.shown), free(panel_it.solid), free(panel_it.turned), panel_it.shown = panel_it.solid = panel_it.turned = 0;
    if (!panel_it.shown) panel_it.shown = malloc(n), panel_it.solid = malloc(n), panel_it.turned = malloc(n);
    panel_it.off = !panel_it.shown || !panel_it.solid || !panel_it.turned;
    panel_play.n = panel_play.on = panel_it.known = 0;
    panel_it.glass = glass, panel_it.pitch = pitch, panel_it.w = w, panel_it.h = h, panel_it.x0 = panel_it.x1 = 0;
    if (!panel_it.off) memcpy(panel_it.shown, glass, n), memcpy(panel_it.solid, glass, n);
}
/* Told of every refresh, right after it was sent. fast: A2. full: every dot is pushed, also one that stays. */
static inline void panel_paled(unsigned char *restrict s, const unsigned char *restrict new, const unsigned char *restrict was, int w) { /* so written that 16 dots go at once */
    for (int i = 0; i < w; i++) s[i] = new[i] != was[i] ? PANEL_PALE : s[i];
}
/* Dark mode was switched for these dots since: what they were, said as it would be now. So one that stays the same in the frame buffer has changed. */
static inline void panel_turn(unsigned char *restrict was, unsigned char *restrict s, unsigned char *restrict turned, unsigned char turn, int w) {
    for (int i = 0; i < w; i++) was[i] ^= turned[i] ^ turn, s[i] ^= turned[i] ^ turn, turned[i] = turn;
}
static inline void panel_sent(int x, int y, int w, int h, int fast, int full, double now) {
    if (panel_it.off || !panel_it.glass) return;
    if (x < 0) w += x, x = 0;
    if (y < 0) h += y, y = 0;
    if (x + w > panel_it.w) w = panel_it.w - x;
    if (y + h > panel_it.h) h = panel_it.h - y;
    if (w <= 0 || h <= 0) return;
    unsigned char row[4096]; /* the glass is slow to read dot by dot: 175 ms for the screen, in whole rows 10 */
    if (w > (int)sizeof row) return;
    int changed = 0, turn = panel_dark ? 0xFF : 0;
    if (!panel_it.known) memset(panel_it.turned, turn, (size_t)panel_it.pitch * panel_it.h), panel_it.known = 1;
    for (int j = y; j < y + h; j++) {
        size_t at = (size_t)j * panel_it.pitch + x;
        unsigned char *was = panel_it.shown + at, *s = panel_it.solid + at;
        memcpy(row, panel_it.glass + at, w);
        if (memchr(panel_it.turned + at, turn ^ 0xFF, w)) panel_turn(was, s, panel_it.turned + at, turn, w);
        if (fast) { if (memcmp(row, was, w)) panel_paled(s, row, was, w), changed = 1; }
        else if (full) memcpy(s, row, w);
        else if (memcmp(row, was, w)) for (int i = 0; i < w; i++) if (row[i] != was[i]) s[i] = row[i];
        memcpy(was, row, w);
    }
    if (!fast) return;
    if (panel_it.x1 <= panel_it.x0 || panel_alone() || (long)w * h * 4 > (long)panel_it.w * panel_it.h) panel_it.since = now;
    if (changed) panel_plays(x, y, w, h, now);
    if (panel_play.n < PANEL_PLAYS) panel_it.last = now;
    if (panel_it.x1 <= panel_it.x0) panel_it.x0 = x, panel_it.y0 = y, panel_it.x1 = x + w, panel_it.y1 = y + h;
    if (x < panel_it.x0) panel_it.x0 = x;
    if (y < panel_it.y0) panel_it.y0 = y;
    if (x + w > panel_it.x1) panel_it.x1 = x + w;
    if (y + h > panel_it.y1) panel_it.y1 = y + h;
}
/* Not yet: a finger is, or was just, on the glass, and what it asked for may still come; or a film plays, which must not pause. */
static inline void panel_hold(double now) { panel_it.last = panel_it.since = now; }
/* Whatever still changes: it is time now. */
static inline void panel_hurry(void) { panel_it.last = panel_play.last = -1e9; }
/* In how many ms it is time to finish; 1e9: nothing to do. */
static inline double panel_due(double now) {
    if (panel_it.off || panel_it.x1 <= panel_it.x0 || !panel_range[panel_at()].step[0]) return 1e9;
    panel_play.on = panel_play.n >= PANEL_PLAYS && now - panel_play.last < PANEL_REST_MS;
    if (panel_play.on && panel_alone()) return panel_play.last + PANEL_REST_MS - now;
    double rest = panel_it.last + PANEL_REST_MS, latest = panel_it.since + PANEL_LATEST_MS;
    return (rest < latest ? rest : latest) - now;
}
/* Boxes of the glass that are to be left alone, as x, y, w, h: in dark mode a picture lies there in its true tones, and what is sent goes with the display's dark bit. */
static int panel_hole[4][4], panel_holes; /* the last one is for what plays (panel_finish) */
static inline void panel_around(void (*send)(int, int, int, int, int), int k, int x, int y, int w, int h, int a2) {
    if (w <= 0 || h <= 0) return;
    for (; k < panel_holes; k++) {
        const int *o = panel_hole[k];
        int x0 = o[0] > x ? o[0] : x, y0 = o[1] > y ? o[1] : y, x1 = o[0] + o[2] < x + w ? o[0] + o[2] : x + w, y1 = o[1] + o[3] < y + h ? o[1] + o[3] : y + h;
        if (x0 >= x1 || y0 >= y1) continue;
        panel_around(send, k + 1, x, y, w, y0 - y, a2), panel_around(send, k + 1, x, y1, w, y + h - y1, a2);
        panel_around(send, k + 1, x, y0, x0 - x, y1 - y0, a2), panel_around(send, k + 1, x1, y0, x + w - x1, y1 - y0, a2);
        return;
    }
    send(x, y, w, h, a2);
}
static inline int panel_spared(int x, int y) { /* the first dot of the row behind the hole that x lies in, or 0 */
    for (int k = 0; k < panel_holes; k++) { const int *o = panel_hole[k]; if (y >= o[1] && y < o[1] + o[3] && x >= o[0] && x < o[0] + o[2]) return o[0] + o[2]; }
    return 0;
}
/* send(x, y, w, h, a2): a refresh of this box of the glass, with A2 or with DU; it must come back only when the driver has taken the
 * dots in. Returns for how many ms the display is busy with it, 0 if there was nothing to finish. */
static inline int panel_finish(void (*send)(int, int, int, int, int)) {
    int x = panel_it.x0, y = panel_it.y0, w = panel_it.x1 - x, h = panel_it.y1 - y, many = 0, frames = 0;
    const int *step = panel_range[panel_at()].step, turn = panel_dark ? 0xFF : 0;
    panel_it.x0 = panel_it.x1 = 0;
    unsigned char *keep = w > 0 ? malloc((size_t)w * h) : 0;
    if (!keep) return 0;
    int plays = panel_play.on && panel_holes < 4;
    if (plays) panel_hole[panel_holes][0] = panel_play.x, panel_hole[panel_holes][1] = panel_play.y, panel_hole[panel_holes][2] = panel_play.w, panel_hole[panel_holes++][3] = panel_play.h;
    for (int j = 0; j < h; j++) memcpy(keep + (size_t)j * w, panel_it.glass + (size_t)(y + j) * panel_it.pitch + x, w);
    panel_it.off = 1;
    for (int k = 0; k < 2 && step[k]; k++) {
        many = 0;
        for (int j = 0; j < h; j++) {
            size_t row = (size_t)(y + j) * panel_it.pitch + x;
            unsigned char *g = panel_it.glass + row, *c = panel_it.shown + row, *s = panel_it.solid + row;
            for (int i = 0; i < w; i++) {
                int need = c[i] != s[i] && (c[i] == 0 || c[i] == 0xFF);
                if (need && panel_holes && panel_spared(x + i, y + j)) need = 0;
                g[i] = need ? turn ^ ((c[i] ^ turn) ? panel_step[step[k]].to_white : panel_step[step[k]].to_black) : c[i], many += need;
            }
        }
        if (many) panel_force = 26, panel_around(send, 0, x, y, w, h, 1);
        for (int j = 0; j < h; j++) memcpy(panel_it.glass + (size_t)(y + j) * panel_it.pitch + x, panel_it.shown + (size_t)(y + j) * panel_it.pitch + x, w);
        if (!many) break;
        panel_force = panel_step[step[k]].told, panel_around(send, 0, x, y, w, h, 0);
        frames += 10 + panel_step[step[k]].frames;
    }
    panel_force = -1, panel_it.off = 0;
    for (int j = 0; j < h; j++) {
        size_t row = (size_t)(y + j) * panel_it.pitch + x;
        for (int i = 0, to; i < w; i = to) { /* what lies in a hole still lacks its pushes */
            int behind = panel_holes ? panel_spared(x + i, y + j) : 0;
            to = w;
            if (behind) { to = behind - x < w ? behind - x : w; continue; }
            for (int k = 0; k < panel_holes; k++) { const int *o = panel_hole[k]; if (y + j >= o[1] && y + j < o[1] + o[3] && o[0] > x + i && o[0] - x < to) to = o[0] - x; }
            memcpy(panel_it.solid + row + i, panel_it.shown + row + i, to - i), memset(panel_it.turned + row + i, turn, to - i);
        }
        memcpy(panel_it.glass + row, keep + (size_t)j * w, w);
    }
    if (plays) panel_holes--, panel_it.x0 = panel_play.x, panel_it.y0 = panel_play.y, panel_it.x1 = panel_play.x + panel_play.w, panel_it.y1 = panel_play.y + panel_play.h; /* that is still to do */
    free(keep);
    return frames * 118 / 10;
}
#endif
