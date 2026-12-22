/* glass_trace: does another version of the code still do exactly the same? Many random sequences run on the pretend
 * display, and everything that leaves the code goes into one checksum: every refresh (box, mode, full, told, time),
 * every row of dots, every question to the driver, and when it wants its next turn. Two builds that print the same
 * lines behave the same: with and without NEON (test.sh), before and after a clean-up. It judges nothing, that is the
 * work of glass_test.c, and it needs no waveform table.
 *   glass_trace SEQUENCES */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glass_sim.h"

enum { W = GLASS_W, H = GLASS_H };
static glass g;
static glass_sim sim;
static glass_out to_sim;     /* the pretend display; the code under test talks to it through the functions below */
static uint8_t page[H][W];
static uint64_t sum = 14695981039346656037u;
static long sends, rows;
static unsigned seed;

static void note(const void *data, size_t n) {
    for (const uint8_t *p = data; n--; p++) sum = (sum ^ *p) * 1099511628211u;
}
static void note_number(double v) {
    note(&v, sizeof v);
}

/* Looking at the clock takes no time here, so a version may look more or less often. */
static double now(void *me) {
    (void)me;
    return sim.clock;
}
static void row(void *me, int x, int y, int w, const uint8_t *codes) {
    int where[3] = {x, y, w};
    note(where, sizeof where);
    note(codes, w);
    rows++;
    to_sim.row(me, x, y, w, codes);
}
static unsigned send(void *me, box b, int mode, int full, int told) {
    int what[7] = {b.x, b.y, b.w, b.h, mode, full, told};
    note(what, sizeof what);
    note_number(sim.clock);
    sends++;
    return to_sim.send(me, b, mode, full, told);
}
static void taken(void *me, unsigned marker) {
    note(&marker, sizeof marker);
    to_sim.taken(me, marker);
}
static void done(void *me, unsigned marker) {
    marker = ~marker;
    note(&marker, sizeof marker);
    to_sim.done(me, ~marker);
}

static int rnd(int n) {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    return seed % n;
}
static box somewhere(void) {
    int w = 1 + rnd(rnd(2) ? W : 40), h = 1 + rnd(rnd(3) ? H / 6 : H);
    return (box){rnd(W - w + 1), rnd(H - h + 1), w, h};
}
static void letters(box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x, run = 0, v = 255; x < b.x + b.w; x++) {
            if (run-- <= 0) {
                run = 1 + rnd(9);
                v = rnd(3) ? 255 : rnd(4) ? 0 : rnd(256);
            }
            page[y][x] = v;
        }
}
static void picture(box b) {
    int across = rnd(5), down = 1 + rnd(5), from = rnd(256);
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++)
            page[y][x] = from + across * x / 4 + down * y / 4 + rnd(20);
}
static void invert(box b) {
    for (int y = b.y; y < b.y + b.h; y++)
        for (int x = b.x; x < b.x + b.w; x++) page[y][x] ^= 255;
}
static void slide(box b) {
    int by = b.h > 4 ? 1 + rnd(4) : b.h;
    for (int y = b.y; y < b.y + b.h - by; y++) memcpy(page[y] + b.x, page[y + by] + b.x, b.w);
    letters((box){b.x, b.y + b.h - by, b.w, by});
}
static void show(box b, enum look look, int moving) {
    glass_show(&g, page[0], W, b, look, moving);
}
/* Time goes on; the code gets its turns, sometimes late. */
static void pass_time(double ms) {
    double end = sim.clock + ms;
    for (int i = 0; i < 3000 && glass_next(&g) <= end; i++) {
        note_number(glass_next(&g));
        sim_until(&sim, glass_next(&g) + (rnd(4) ? 0 : rnd(40)));
        glass_turn(&g);
    }
    sim_until(&sim, end);
    note_number(glass_next(&g));
}
static void step(void) {
    box b = somewhere(), c = somewhere();
    switch (rnd(14)) {
    case 0:
        letters(b);
        show(b, LOOK_TEXT, 0);
        break;
    case 1:
        picture(b);
        show(b, LOOK_PICTURE, 0);
        break;
    case 2: /* quick page turns */
        for (int k = rnd(5); k >= 0; k--) {
            letters(b);
            show(b, LOOK_TEXT, 0);
            pass_time(rnd(200));
        }
        break;
    case 3:
    case 4:
        for (int k = rnd(9); k >= 0; k--) {
            slide(b);
            show(b, rnd(9) ? LOOK_TEXT : LOOK_PICTURE, 1);
            pass_time(rnd(rnd(6) ? 60 : 700));
        }
        break;
    case 5: /* a tap, and what it brings */
        invert(b);
        show(b, LOOK_PRESS, 0);
        pass_time(rnd(150));
        letters(c);
        show(c, LOOK_TEXT, 0);
        break;
    case 6:
        glass_dark(&g, rnd(2));
        invert((box){0, 0, W, H});
        show((box){0, 0, W, H}, LOOK_TEXT, rnd(2));
        break;
    case 7: /* one over the other */
        picture(b);
        show(b, LOOK_FILM, 1);
        letters(c);
        show(c, LOOK_TEXT, 0);
        picture(b);
        show(b, LOOK_FILM, 1);
        break;
    case 8:
        glass_flash(&g);
        break;
    case 9:
        glass_warm(&g, rnd(5) ? rnd(40) - 3 : 99);
        break;
    case 10:
        sim.fail_next = 1 + rnd(2);
        break;
    case 11:
        pass_time(6000);
        break;
    case 12: /* over the edge; mostly nothing new */
        show((box){b.x - 20, b.y - 20, b.w, b.h}, rnd(4), rnd(2));
        break;
    case 13:
        for (int k = 0; k < 12; k++) {
            c = somewhere();
            c.w = (c.w + 8) / 9;
            c.h = (c.h + 8) / 9;
            invert(c);
            show(c, rnd(4), rnd(2));
        }
        break;
    }
    if (rnd(3)) pass_time(rnd(rnd(4) ? 120 : 1500));
}
int main(int argc, char **argv) {
    int many = argc > 1 ? atoi(argv[1]) : 100;
    if (sim_open(&sim, 0, 0, 1, &to_sim)) return 2;
    const glass_out out = {&sim, row, send, taken, now, done};
    for (int i = 0; i < many; i++) {
        seed = i * 6007 + 5;
        sim_reset(&sim, i + 100);
        memset(page, 255, sizeof page);
        glass_open(&g, &out, i % 3 ? 10 + i % 8 : 0);
        glass_warm(&g, i % 4 ? 20 + rnd(20) : rnd(34) - 3);
        glass_dark(&g, rnd(2));
        for (int n = 8 + rnd(24); n > 0; n--) step();
        pass_time(8000);
        if (i % 100 == 99 || i == many - 1) printf("%d sequences: %016llx\n", i + 1, (unsigned long long)sum);
    }
    printf("%ld refreshes, %ld rows\n", sends, rows);
    return 0;
}
