/* glass_film_test: a film on the pretend display, among other things that happen. glass_film_test TABLE [quiet]
 * Built with the small display (test.sh). */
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
static uint8_t page[H][W], bits[W * H / 8], dot[H][W];
static unsigned seed = 1;
static int rnd(int n) { return seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5, (int)(seed % (unsigned)n); }
static const box ALL = {0, 0, W, H}, PLACE = {16, 8, 64, 32};
static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
static double worst_rate = 1e9, worst_wait;
static int worst_at;

static void turns(double end) {
    for (int i = 0; glass_next(&g) <= end && i < 3000; i++) sim_until(&s, glass_next(&g)), glass_turn(&g);
    sim_until(&s, end);
}
static void start(int degrees, unsigned sd) {
    sim_reset(&s, sd), seed = sd * 7919 + 1, s.walls = 1;
    for (int y = 0; y < H; y++) for (int x = 0; x < W; x++) page[y][x] = (uint8_t)(rnd(4) ? 255 : rnd(256));
    glass_open(&g, &out, 0), glass_warm(&g, degrees), s.told = &g.told;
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
/* Plays for so long, as Ink does: a picture that is too soon comes again. Returns pictures a second. */
static double play(box b, int fields, double ms) {
    const double a = s.clock, step = fmax(1000 / 24., glass_film_ms(&g, b) / 4);
    double due = a, first = 0, last = 0;
    int k = 0, n = 0, ready = 0, stuck = 0;
    while (s.clock < a + ms) {
        if (!ready) picture(b, fields, k, 0), ready = 1;
        turns(due);
        const double again = glass_film(&g, b, fields, k, bits);
        OK(again >= 0, "refused");
        if (again > 0) {
            if (n && again - s.clock > worst_wait) worst_wait = again - s.clock;
            OK(++stuck < 400, "it never gets its turn");
            if (stuck >= 400) return 0;
            due = again;
            continue;
        }
        if (!n) first = s.clock;
        last = s.clock, stuck = 0, n++, ready = 0, k = (k + 1) % fields, due = fmax(due + step, s.clock);
    }
    for (double again; ready && (again = glass_film(&g, b, fields, k, bits)) > 0;) turns(again);
    return n > 1 ? (n - 1) * 1000 / (last - first) : 0;
}
static void still(box b, const char *when) {
    int wrong = 0, loose = 0, lost = 0;
    sim_until(&s, s.clock + 900);
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) {
        wrong += (s.belief[y][x] == 0) != dot[y][x] || s.belief[y][x] % 30;
        loose += s.name[y][x] == SIM_WRONG;
        lost += g.state[y][x] != s.belief[y][x];
    }
    OK(!wrong, "%s: %d dots are not those of the film", when, wrong);
    OK(!loose, "%s: %d dots got pushes that do not fit", when, loose);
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

int main(int c, char **v) {
    quiet = c > 2;
    if (c < 2 || sim_open(&s, v[1], 0, 1, &out)) return 2;
    static const int warmth[] = {40, 32, 30, 28, 26, 24, 21, 18, 14, 10, 5, 0};
    if (!quiet) puts("  degrees  frames of the ink  pictures a second: four fields, whole");
    for (unsigned i = 0; i < sizeof warmth / sizeof *warmth; i++) {
        start(warmth[i], i + 1);
        memset(dot, 0, sizeof dot);
        const double due = fmin(24, 4000 / glass_film_ms(&g, PLACE)), four = play(PLACE, 4, 5000);
        still(PLACE, "four fields"), rules("four fields");
        start(warmth[i], i + 50);
        const double whole = play(PLACE, 1, 5000);
        for (int n = 0; n < 6; n++) sim_until(&s, s.clock + 300), glass_film(&g, PLACE, 1, 0, bits);
        OK(!glass_film_owes(&g), "dots are owed for ever");
        still(PLACE, "whole pictures"), rules("whole pictures");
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
            if (what == 6) b = rnd(2) ? (box){0, 0, 48, 40} : (box){32, 10, 64, 24}, memset(dot, 0, sizeof dot);
            if (what == 7) fields = 5 - fields;
        }
        play(b, fields, 2500);
        for (int n = 0; n < 6; n++) turns(s.clock + 300), glass_film(&g, b, fields, fields == 4 ? 0 : 0, bits), fields == 4 ? n = 6 : 0;
        if (fields == 1) still(b, "among other things");
        rules("among other things");
        glass_film_end(&g), clean("in the end");
    }
    {   /* the same picture again: nothing is sent; nonsense is refused; a refresh that fails is made good */
        start(26, 9), memset(dot, 0, sizeof dot), play(PLACE, 4, 1000), sim_until(&s, s.clock + 500);
        picture(PLACE, 4, 0, 1);
        while (glass_film(&g, PLACE, 4, 0, bits) > 0) turns(s.clock + 20);
        const long n = s.sends;
        sim_until(&s, s.clock + 500);
        for (int i = 0; i < 9; i++) OK(!glass_film(&g, PLACE, 4, 0, bits), "a still takes its time");
        OK(s.sends == n, "a still is sent again and again");
        OK(glass_film(&g, (box){0, 0, 60, 32}, 4, 0, bits) < 0 && glass_film(&g, (box){64, 0, 64, 32}, 4, 0, bits) < 0 && glass_film(&g, PLACE, 4, 4, bits) < 0, "a box that is none");
        picture(PLACE, 4, 1, 1), s.fail_next = 1, glass_film(&g, PLACE, 4, 1, bits);
        play(PLACE, 4, 5000), still(PLACE, "after a failure");
    }
    printf("%d checks, %d failed%s", checks, failed, quiet ? "" : ". ");
    if (!quiet) printf("Worst: %.0f %% of the pictures at %d degrees; a picture waited %.0f ms at most", worst_rate * 100, worst_at, worst_wait);
    return puts(""), failed > 0;
}
