/* glass_film_test: a film on the pretend display, among other things that happen. glass_film_test TABLE [quiet | dark]
 * Built with the small display (test.sh). */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "glass_inside.h"
#include "glass_sim.h"
enum { W = GLASS_W, H = GLASS_H };
static int checks, failed, quiet, night;
#define OK(good, ...) do { checks++; if (!(good) && failed++ < 12 && !quiet) printf("FAIL line %d: ", __LINE__), printf(__VA_ARGS__), puts(""); } while (0)
static glass g;
static glass_sim s;
static glass_out out;
static uint8_t page[H][W], bits[W * H / 8], dot[H][W];
static unsigned seed = 1;
static int rnd(int n) { return seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5, (int)(seed % (unsigned)n); }
static const box ALL = {0, 0, W, H}, PLACE = {16, 8, 64, 32};
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
static double worst_rate = 1e9, worst_wait;
static struct { int k, ready; double due, again; } next_one;        /* the next picture of the film: its field, whether it is made, when it is due, when to ask again */
static int worst_at;

static void turns(double end) {
    for (int i = 0; glass_next(&g) <= end && i < 3000; i++) sim_until(&s, glass_next(&g)), glass_turn(&g);
    sim_until(&s, end);
}
static void start(int degrees, unsigned sd) {
    memset(&next_one, 0, sizeof next_one);
    sim_reset(&s, sd), seed = sd * 7919 + 1;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) page[y][x] = (uint8_t)(rnd(4) ? 255 : rnd(256));
    glass_open(&g, &out, 0), glass_warm(&g, degrees), glass_dark(&g, night), s.told = &g.told;
    glass_show(&g, page[0], W, ALL, sd % 2 ? LOOK_TEXT : LOOK_PICTURE, 0);
    turns(s.clock + 3000);
}
/* One field of a picture, a tenth of its dots new. */
static void picture(box b, int fields, int k, int all_new) {
    const int step = fields == 4 ? 2 : 1;
    memset(bits, 0, sizeof bits);
    int i = 0;
    for (int y = fields == 4 ? FY[k] : 0; y < b.h; y += step) for (int x = fields == 4 ? FX[k] : 0; x < b.w; x += step, i++) {
        uint8_t *d = &dot[b.y + y][b.x + x];
        if (all_new ? rnd(2) : !rnd(10)) *d ^= 1;
        bits[i / 8] |= (uint8_t)(*d << (7 - i % 8));
    }
}
/* Plays for so long, as Ink does: a picture that is too soon comes again. The next call plays on where this one stopped, until
 * stop(). Returns pictures a second. */
static double play(box b, int fields, double ms) {
    const double end = s.clock + ms, step = fmax(1000 / 24., glass_film_ms(&g, b) / 4);
    double first = 0, last = 0;
    int n = 0, stuck = 0;
    if (next_one.due < s.clock - 1000) next_one.due = s.clock;
    while (fmax(next_one.due, next_one.again) < end) {
        if (!next_one.ready) picture(b, fields, next_one.k, 0), next_one.ready = 1;
        turns(fmax(next_one.due, next_one.again));
        const double again = glass_film(&g, b, fields, next_one.k, bits);
        OK(again >= 0, "refused");
        if (again > 0) {
            if (n && again - s.clock > worst_wait) worst_wait = again - s.clock;
            OK(++stuck < 400, "it never gets its turn");
            if (stuck >= 400) return 0;
            next_one.again = again;
            continue;
        }
        if (!n) first = s.clock;
        last = s.clock, stuck = 0, n++;
        next_one.ready = 0, next_one.again = 0, next_one.k = (next_one.k + 1) % fields, next_one.due = fmax(next_one.due + step, s.clock - 2 * step);
        if (!rnd(12)) next_one.again = s.clock + rnd(150);    /* the line stutters: then two or three come at once */
    }
    turns(end);
    return n > 1 ? (n - 1) * 1000 / (last - first) : 0;
}
/* The picture that is under way still gets there, and that was the last one. */
static void stop(box b, int fields) {
    for (double again; next_one.ready && (again = glass_film(&g, b, fields, next_one.k, bits)) > 0;) turns(again);
    memset(&next_one, 0, sizeof next_one);
}
static void still(box b, const char *when) {
    int wrong = 0, loose = 0, lost = 0;
    sim_until(&s, s.clock + 900);
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) {
        wrong += (s.belief[y][x] == 0) != dot[y][x] || s.belief[y][x] % 30;
        loose += s.name[y][x] >= SIM_LOOSE && (s.run[y][x] < 0) != dot[y][x];        /* its last pushes went the wrong way */
        lost += g.state[y][x] != s.belief[y][x];
    }
    OK(!wrong, "%s: %d dots are not those of the film", when, wrong);
    OK(!loose, "%s: %d dots look like the other side", when, loose);
    OK(!lost, "%s: glass is wrong about %d dots", when, lost);
}
static void rules(const char *when) {
    for (int i = 0; i < SIM_BAD; i++) OK(!s.bad[i], "%s: %s, %d times", when, s.what[i], s.bad[i]);
}
static void clean(const char *when) {
    turns(s.clock + 4000);
    int wrong = 0;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) wrong += s.name[y][x] >= SIM_LOOSE;
    OK(!wrong, "%s: %d dots never became whole", when, wrong);
}

/* Dots of these four boxes that the driver has not been given yet. */
static int missing(const box b[4]) {
    int left = 0;
    for (int n = 0; n < 4; n++) for (int y = b[n].y; y < b[n].y + b[n].h; y++) for (int x = b[n].x; x < b[n].x + b[n].w; x++) left += (is_told(g.state[y][x]) ? is_light(g.state[y][x]) : s.fb[y][x] >> 7) != page[y][x] >> 7;
    return left;
}

int main(int c, char **v) {
    quiet = c > 2 && *v[2] == 'q', night = c > 2 && *v[2] == 'd';
    if (c < 2 || sim_open(&s, v[1], 0, 1, &out)) return 2;
    static const int warmth[] = {40, 32, 30, 28, 26, 24, 21, 18, 14, 10, 5, 0};
    if (!quiet) puts("  degrees  frames of the ink  pictures a second: four fields, whole");
    for (unsigned i = 0; i < sizeof warmth / sizeof *warmth; i++) {
        start(warmth[i], i + 1);
        memset(dot, 0, sizeof dot);
        const double due = fmin(24, 4000 / glass_film_ms(&g, PLACE)), four = play(PLACE, 4, 5000);
        stop(PLACE, 4);
        still(PLACE, "four fields"), rules("four fields");
        OK(!s.held, "%ld of %ld fields had to wait for dots that still moved", s.held, s.sends);
        start(warmth[i], i + 50);
        const double whole = play(PLACE, 1, 5000);
        stop(PLACE, 1);
        for (int n = 0; n < 6; n++) sim_until(&s, s.clock + 300), glass_film(&g, PLACE, 1, 0, bits);
        OK(!glass_film_owes(&g), "dots are owed for ever");
        still(PLACE, "whole pictures"), rules("whole pictures");
        OK(!s.held, "%ld of %ld whole pictures had to wait for dots that still moved", s.held, s.sends);
        glass_film_end(&g), clean("after the film"), rules("after the film");
        if (!quiet) printf("  %5d  %8.0f  %24.1f %10.1f\n", warmth[i], (glass_film_ms(&g, PLACE) - 16) / 11.77, four, whole);
        OK(four > due * .8, "at %d degrees only %.1f pictures a second, not %.1f", warmth[i], four, due);
        if (four / due < worst_rate) worst_rate = four / due, worst_at = warmth[i];
    }
    /* Among other things: words beside it, a page over it, a flash, warmer, a failed refresh, another place. */
    for (int i = 0; i < 120; i++) {
        start(20 + i % 12, (unsigned)i + 100);
        memset(dot, 0, sizeof dot);
        box b = PLACE;
        int fields = i % 5 ? 4 : 1;
        if (i % 2) {                                          /* a page has just come in the fast mode where the film begins */
            for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) page[y][x] = (uint8_t)(rnd(2) ? 255 : 0);
            glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0), turns(s.clock + rnd(900));
            for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) dot[y][x] = page[y][x] < 128;
        }
        for (int n = 0; n < 6; n++) {
            play(b, fields, 300 + rnd(900));
            const int what = rnd(8);
            if (what == 0) for (int y = 44; y < 60; y++) for (int x = 0; x < W; x++) page[y][x] = (uint8_t)(rnd(3) ? 255 : 0);
            if (what == 0) glass_show(&g, page[0], W, (box){0, 44, W, 16}, LOOK_TEXT, 0);
            if (what == 1) glass_show(&g, page[0], W, ALL, LOOK_TEXT, 0);
            if (what == 2) glass_show(&g, page[0], W, (box){0, 0, 40, H}, LOOK_PRESS, 1);
            if (what == 3) glass_flash(&g);
            if (what == 4) glass_warm(&g, 15 + rnd(20));
            if (what == 5) turns(s.clock + rnd(3000));
            if (what > 5) stop(b, fields);
            if (what == 6) b = rnd(2) ? (box){0, 0, 48, 40} : (box){32, 10, 64, 24}, memset(dot, 0, sizeof dot);
            if (what == 7) fields = 5 - fields;
        }
        play(b, fields, 2500), stop(b, fields);
        for (int n = 0; n < 6; n++) turns(s.clock + 300), glass_film(&g, b, fields, fields == 4 ? 0 : 0, bits), fields == 4 ? n = 6 : 0;
        if (fields == 1) still(b, "among other things");
        rules("among other things");
        glass_film_end(&g), clean("in the end");
    }
    /* A page around a film that plays on: it comes at once, a thing under his finger too, and all of it is finished meanwhile. The
     * limits: a press just when both steps of finishing begin has to wait for them (0.4 and 0.3 s in a cool room). */
    double slowest = 0, next = 0, press = 0;
    for (int i = 0; i < 100; i++) {
        const box b = i % 5 < 1 ? (box){48, 24, 16, 8} : i % 5 < 2 ? (box){32, 24, 32, 16} : (box){16 + 16 * (i % 2), 8 + 8 * (i % 3), 48, 24};
        const box around[4] = {{0, 0, W, b.y}, {0, b.y + b.h, W, H - b.y - b.h}, {0, b.y, b.x, b.h}, {b.x + b.w, b.y, W - b.x - b.w, b.h}};
        const int fields = i % 3 ? 4 : 1;
        const enum look look = i % 7 > 4 ? LOOK_PICTURE : LOOK_TEXT;
        start(20 + i % 12, (unsigned)i + 500);
        memset(dot, 0, sizeof dot);
        play(b, fields, 700 + rnd(300));
        for (int y = 0; y < H; y += 4) for (int x = 0; x < W; x += 8) { const uint8_t v = look == LOOK_PICTURE ? (uint8_t)(rnd(16) * 17) : rnd(2) ? 255 : 0; for (int r = 0; r < 4; r++) memset(page[y + r] + x, v, 8); }
        double from = s.clock;
        for (int n = 0; n < 4; n++) glass_show(&g, page[0], W, around[n], look, 0);
        while (missing(around) && s.clock < from + 3000) play(b, fields, 20);
        slowest = fmax(slowest, s.clock - from);
        play(b, fields, 500 + rnd(600));
        if (i % 4 > 1) {                                      /* the next page, perhaps just while this one is being finished */
            for (int y = 0; y < H; y += 4) for (int x = 0; x < W; x += 8) { const uint8_t v = look == LOOK_PICTURE ? (uint8_t)(rnd(16) * 17) : rnd(2) ? 255 : 0; for (int r = 0; r < 4; r++) memset(page[y + r] + x, v, 8); }
            from = s.clock;
            for (int n = 0; n < 4; n++) glass_show(&g, page[0], W, around[n], look, 0);
            while (missing(around) && s.clock < from + 3000) play(b, fields, 20);
            next = fmax(next, s.clock - from);
            play(b, fields, 500 + rnd(600));
        }
        const box key = {4, b.y + b.h + rnd(2) * 6, 40, 8};   /* a button, or the line right below a film */
        for (int y = key.y; y < key.y + key.h; y++) for (int x = key.x; x < key.x + key.w; x++) page[y][x] ^= 255;
        from = s.clock;
        glass_show(&g, page[0], W, key, LOOK_PRESS, 1);
        while (missing(around) && s.clock < from + 3000) play(b, fields, 20);
        press = fmax(press, s.clock - from);
        for (int n = rnd(5); n > 0; n--) {                    /* tapped quickly: on, off, on */
            for (int y = key.y; y < key.y + key.h; y++) for (int x = key.x; x < key.x + key.w; x++) page[y][x] ^= 255;
            glass_show(&g, page[0], W, key, LOOK_PRESS, 1);
            play(b, fields, 30 + rnd(120));
        }
        play(b, fields, 4000), stop(b, fields);
        int left = 0;
        for (int n = 0; n < 4; n++) for (int y = around[n].y; y < around[n].y + around[n].h; y++) for (int x = around[n].x; x < around[n].x + around[n].w; x++) {
            const box cell = {x / GLASS_CELL_W * GLASS_CELL_W, y / GLASS_CELL_H * GLASS_CELL_H, GLASS_CELL_W, GLASS_CELL_H};
            left += g.state[y][x] != g.want[y][x] && !touching(cell, b);
        }
        OK(!left, "beside a film %d dots are never finished", left);
        for (int n = rnd(3); n >= 0; n--) {                   /* it pauses: perhaps he does something; it goes on, perhaps just while that is being finished */
            for (int y = key.y; y < key.y + key.h; y++) for (int x = key.x; x < key.x + key.w; x++) page[y][x] ^= 255;
            if (rnd(4)) glass_show(&g, page[0], W, key, LOOK_PRESS, 1);
            else for (int y = key.y; y < key.y + key.h; y++) for (int x = key.x; x < key.x + key.w; x++) page[y][x] ^= 255;
            turns(s.clock + 300 + rnd(2000)), play(b, fields, 300 + rnd(500)), stop(b, fields);
        }
        turns(s.clock + 3000), left = 0;
        for (int n = 0; n < 4; n++) for (int y = around[n].y; y < around[n].y + around[n].h; y++) for (int x = around[n].x; x < around[n].x + around[n].w; x++) left += g.state[y][x] != g.want[y][x];
        OK(!left, "beside a film that pauses %d dots are never finished", left);
        OK(g.film.on, "the film stopped");
        glass_film_end(&g), clean("a page around a film"), rules("a page around a film");
    }
    OK(slowest < 1100, "a page around a film comes only after %.0f ms", slowest);
    OK(next < 1500, "the next page around a film comes only after %.0f ms", next);
    OK(press < 1000, "what he presses beside a film is dark only after %.0f ms", press);
    if (!quiet) printf("Around a film that plays: a page is there after %.0f ms at most, the next one after %.0f, a pressed thing after %.0f\n", slowest, next, press);
    {   /* the same picture again: nothing is sent; nonsense is refused; a refresh that fails is made good */
        start(26, 9), memset(dot, 0, sizeof dot), play(PLACE, 4, 1000), stop(PLACE, 4), sim_until(&s, s.clock + 500);
        picture(PLACE, 4, 0, 1);
        while (glass_film(&g, PLACE, 4, 0, bits) > 0) turns(s.clock + 20);
        const long n = s.sends;
        sim_until(&s, s.clock + 500);
        for (int i = 0; i < 9; i++) OK(!glass_film(&g, PLACE, 4, 0, bits), "a still takes its time");
        OK(s.sends == n, "a still is sent again and again");
        OK(glass_film(&g, (box){0, 0, 60, 32}, 4, 0, bits) < 0 && glass_film(&g, (box){64, 0, 64, 32}, 4, 0, bits) < 0 && glass_film(&g, PLACE, 4, 4, bits) < 0, "a box that is none");
        picture(PLACE, 4, 1, 1), s.fail_next = 1, glass_film(&g, PLACE, 4, 1, bits);
        play(PLACE, 4, 5000), stop(PLACE, 4), still(PLACE, "after a failure");
    }
    printf("%d checks, %d failed%s", checks, failed, quiet ? "" : ". ");
    if (!quiet) printf("Worst: %.0f %% of the pictures at %d degrees; a picture waited %.0f ms at most", worst_rate * 100, worst_at, worst_wait);
    return puts(""), failed > 0;
}
