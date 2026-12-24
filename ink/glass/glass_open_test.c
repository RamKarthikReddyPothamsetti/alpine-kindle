/* glass_open_test: he opens an app, at any moment. glass_open_test TABLE CASES [quiet]
 *
 * His film of 24 December 2026 as a chance test: Home comes, a clip plays in one of its rooms (there and back), he presses a room,
 * which turns dark, and lifts his finger; the page of the app comes. What may never be seen: something of the last page on the new
 * one, a new page that waits for what belongs to the last one, a room that does not turn dark. Built with the small display
 * (test.sh). */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glass_inside.h"
#include "glass_sim.h"
enum { W = GLASS_W, H = GLASS_H };
static int checks, failed, quiet;
#define OK(good, ...) do { checks++; if (!(good) && failed++ < 12 && !quiet) printf("FAIL line %d: ", __LINE__), printf(__VA_ARGS__), puts(""); } while (0)
static glass g;
static glass_sim s;
static glass_out out;
static uint8_t home[H][W], page[H][W];
static unsigned seed = 1;
static int rnd(int n) { return seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5, (int)(seed % (unsigned)n); }
static const box ALL = {0, 0, W, H};

/* When the first refresh went out since `asked` was set. */
static double asked, went;
static unsigned (*really)(void *, box, int, int, int);
static unsigned sends(void *me, box b, int mode, int full, int told) {
    if (went < asked) went = s.clock;
    return really(me, b, mode, full, told);
}
static void wait_ms(double ms) {
    const double end = s.clock + ms;
    while (glass_next(&g) <= end) sim_until(&s, glass_next(&g)), glass_turn(&g);
    sim_until(&s, end);
}
static int comes_to_rest(double ms) {                         /* and how long that takes; not longer than this */
    const double from = s.clock;
    while ((glass_next(&g) < 1e17 || !sim_idle(&s)) && s.clock < from + ms) wait_ms(5);
    return (int)(s.clock - from);
}
static int night, own;                                        /* dark pages; our own waveform is loaded and has so many pushes */
/* Lines, letters with soft edges, now and then a dark place; on squared paper or without. */
static void draw(uint8_t to[H][W]) {
    const int squared = rnd(2);
    for (int y = 0; y < H; y++)
        for (int x = 0, run = 0, v = 255; x < W; x++) {
            if (run-- <= 0) run = 1 + rnd(5), v = rnd(3) ? 255 : rnd(4) ? 0 : 60 + rnd(130);
            to[y][x] = (uint8_t)((night ? 255 : 0) ^ (squared && v == 255 && (x % 12 == 0 || y % 12 == 0) ? 170 : v));
        }
}
static box room(void) {
    const int w = 16 + rnd(W / 2), h = 12 + rnd(H / 2);
    return (box){rnd(W - w + 1), rnd(H - h + 1), w, h};
}
static long loose(box b) {
    long n = 0;
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) n += s.name[y][x] >= SIM_LOOSE;
    return n;
}
/* Dots that show the other side of what the page wants, and that nobody has begun to turn. */
static long missing(box b) {
    long n = 0;
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) {
        const int run = s.run[y][x], light = s.name[y][x] < SIM_LOOSE ? s.name[y][x] >= 16 && s.name[y][x] != SIM_G10 : run > 0;
        n += light != (page[y][x] >= 128);
    }
    return n;
}

typedef struct { double sum, worst; int n, at; } times;
static times first, dark, whole, clean;
static void note(times *t, double ms, int nr) {
    t->sum += ms, t->n++;
    if (ms > t->worst) t->worst = ms, t->at = nr;
}

static void he_opens(int nr, int degrees) {
    sim_reset(&s, (unsigned)nr + 7), s.hiccups = 0, went = 0, seed = (unsigned)nr * 7919 + 1;
    glass_open(&g, &out, own), glass_warm(&g, degrees), glass_dark(&g, night), s.told = &g.told;
    draw(page), glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0), comes_to_rest(9000);
    for (int turn = 0; turn < 3; turn++) {
        draw(home), memcpy(page, home, sizeof page);
        glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0);
        const box plays = room();
        for (int k = rnd(3) * rnd(12); k > 0; k--) {          /* the clip: every other picture is the page as it was, and so is the last */
            for (int y = plays.y; y < plays.y + plays.h; y++) for (int x = plays.x; x < plays.x + plays.w; x++) page[y][x] = k % 2 || rnd(8) ? home[y][x] : (uint8_t)(255 * rnd(2));
            wait_ms(100), glass_show(&g, page[0], W, plays, LOOK_FILM, 0);
        }
        wait_ms(rnd(rnd(3) ? 1300 : 200));
        const box pressed = rnd(2) ? plays : room();
        for (int y = pressed.y; y < pressed.y + pressed.h; y++) for (int x = pressed.x; x < pressed.x + pressed.w; x++) page[y][x] ^= 255;
        const double down = s.clock;
        glass_hold(&g, pressed);
        glass_show(&g, page[0], W, pressed, LOOK_PRESS, 1);
        double turned = 0;
        for (const double up = down + 60 + rnd(340); s.clock < up; wait_ms(5)) {
            glass_hold(&g, pressed);
            if (!turned && !missing(pressed)) turned = s.clock;
        }
        if (turned) note(&dark, turned - down, nr);
        const long flashes = s.flashes;
        draw(page), asked = s.clock;
        glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0);
        const double shown = s.clock;
        while (went < asked) wait_ms(5);
        while (missing(ALL) && s.clock < shown + 5000) wait_ms(5);
        const double there = s.clock - shown;
        comes_to_rest(9000);
        const double rests = s.clock - shown;
        wait_ms(200 + rnd(1000));                             /* he looks at it, and goes back */
        OK(!loose(ALL), "case %d, %d degrees: %ld dots of the last page stay on the new one", nr, degrees, loose(ALL));
        if (s.flashes > flashes) continue;                    /* that one begins when all stands still, and takes its time */
        note(&first, went - shown, nr), note(&whole, there, nr), note(&clean, rests, nr);
        for (int i = 0; i < SIM_BAD; i++) OK(!s.bad[i], "case %d, %d degrees: %s", nr, degrees, s.what[i]);
    }
}

/* glass_open_test TABLE CASES [quiet | PUSHES FILE]: light pages and dark ones; with our own waveform only dark ones, for it is for those. */
int main(int c, char **v) {
    own = c > 4 ? atoi(v[3]) : 0;
    if (c < 3 || sim_open(&s, v[1], own ? v[4] : 0, 1, &out)) return 2;
    quiet = c == 4, really = out.send, out.send = sends;
    static const int warmth[] = {30, 22, 15, 3};
    const int many = atoi(v[2]);
    if (!quiet) puts("  degrees   ms at the mean (at worst): the new page begins, all of it moves, nothing is left to do; what he presses turns");
    for (int i = own ? 4 : 0; i < 8; i++) {
        night = i > 3;
        memset(&first, 0, sizeof first), memset(&dark, 0, sizeof dark), memset(&whole, 0, sizeof whole), memset(&clean, 0, sizeof clean);
        for (int k = 0; k < many; k++) he_opens(k, warmth[i % 4]);
        if (!quiet) printf("%s %3d  %6.0f (%4.0f) %8.0f (%4.0f) %8.0f (%4.0f) %8.0f (%4.0f)     cases %d %d %d %d, of %d\n", night ? "dark " : "light", warmth[i % 4], first.sum / first.n, first.worst, whole.sum / whole.n, whole.worst,
            clean.sum / clean.n, clean.worst, dark.sum / dark.n, dark.worst, first.at, whole.at, clean.at, dark.at, first.n);
    }
    printf("%d checks, %d failed\n", checks, failed);
    return failed > 0;
}
