/* glass_film_bench: how fast films are on the real display, and what they cost. It draws on the screen for about a minute, so no other program may draw meanwhile: end Ink before it.
 *   zig cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -I. glass.c glass_rules.c glass_send.c glass_dots.c glass_jobs.c glass_film.c glass_fb.c glass_film_bench.c -o film-bench
 *   ./film-bench          on the display          ./film-bench dry     only the processor's part, nothing is drawn: may run beside Ink
 * To look at: no stripes or lattice where it moves; after the flash at the end nothing of the film is left. */
#define _GNU_SOURCE
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "glass.h"
static glass g;
static uint8_t page[GLASS_H][GLASS_W], fb[GLASS_H][1088], field[8][4][GLASS_W * GLASS_H / 8];
static double ahead;
static double clock_ms(clockid_t c) { struct timespec t; clock_gettime(c, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static void row(void *me, int x, int y, int w, const uint8_t *c) { (void)me; memcpy(fb[y] + x, c, (size_t)w); }
static unsigned send(void *me, box b, int mode, int full, int told) { static unsigned m; (void)me, (void)b, (void)mode, (void)full, (void)told; return ++m; }
static void nothing(void *me, unsigned m) { (void)me, (void)m; }
static double dry_now(void *me) { (void)me; return ahead; }

/* Eight pictures of a soft pattern that moves: about a tenth of the dots turn from one to the next. */
static void paint(box b, int fields) {
    static const int FX[4] = {0, 1, 1, 0}, FY[4] = {0, 1, 0, 1};
    const int step = fields == 4 ? 2 : 1;
    memset(field, 0, sizeof field);
    for (int n = 0; n < 8; n++)
        for (int k = 0; k < fields; k++) {
            int i = 0;
            for (int y = step == 2 ? FY[k] : 0; y < b.h; y += step)
                for (int x = step == 2 ? FX[k] : 0; x < b.w; x += step, i++) {
                    unsigned r = (unsigned)(x * 7919 + y * 104729);
                    r ^= r >> 7, r *= 2654435761u, r >>= 24;
                    int v = (x + n * 24 + y / 2) % 384;
                    if ((unsigned)(v < 192 ? v : 384 - v) + 32 < r) field[n][k][i / 8] |= (uint8_t)(128 >> i % 8);
                }
        }
}
static void turn(int dry, const glass_out *o) { if (!dry && o->now(o->me) >= glass_next(&g)) glass_turn(&g); }

int main(int argc, char **argv) {
    const int dry = argc > 1 && !strcmp(argv[1], "dry"), degrees = glass_fb_degrees();
    glass_out o = {0, row, send, nothing, dry_now, nothing};
    glass_fb f;
    if (!dry && glass_fb_open(&f, &o)) return puts("this display is not known"), 1;
    static const struct { const char *what; box b; int fields; } kind[] = {
        {"16:9 upright, four fields", {16, 300, 1040, 584}, 4}, {"4:3 upright, four fields", {16, 236, 1040, 780}, 4}, {"16:9 turned, four fields", {256, 16, 800, 1416}, 4}, {"16:9 upright, whole pictures", {16, 300, 1040, 584}, 1}, {"16:9 turned, whole pictures", {256, 16, 800, 1416}, 1}};
    printf("the display says %d degrees\n", degrees);
    memset(page, 255, sizeof page);
    glass_open(&g, &o, 0), glass_warm(&g, degrees);
    glass_show(&g, page[0], GLASS_W, (box){0, 0, GLASS_W, GLASS_H}, LOOK_TEXT, 0);
    for (unsigned i = 0; i < sizeof kind / sizeof *kind; i++) {
        const box b = kind[i].b;
        const int fields = kind[i].fields;
        paint(b, fields);
        for (int w = 0; w < 300; w++) { ahead += 10; if (!dry) usleep(10000); if (o.now(o.me) >= glass_next(&g)) glass_turn(&g); }
        double least = 1e3 / (fields == 4 ? 24 : 16), begun = o.now(o.me), due = begun, first = 0, last = 0, cpu = 0, most = 0, late = 0;
        int n = 0;
        while (o.now(o.me) < begun + 10000) {
            if (o.now(o.me) < due) { if (dry) ahead = due; else usleep((useconds_t)((due - o.now(o.me)) * 1000) + 100); }
            const double c = clock_ms(CLOCK_THREAD_CPUTIME_ID), again = glass_film(&g, b, fields, n % fields, field[n / fields % 8][n % fields]), t = clock_ms(CLOCK_THREAD_CPUTIME_ID) - c, now = o.now(o.me);
            cpu += t;
            if (again > 0) { if (again - now > late) late = again - now; due = again; turn(dry, &o); continue; }
            if (t > most) most = t;
            if (!n++) first = now;
            last = now, due = due + least > now ? due + least : now;
        }
        printf("%-30s %5.1f pictures a second (one refresh: %.0f ms); processor %4.1f ms for each, at most %.1f; longest wait for the ink %.0f ms\n", kind[i].what, (n - 1) * 1e3 / (last - first), glass_film_ms(&g, b), cpu / n, most, late);
        fflush(stdout), glass_film_end(&g);
        glass_show(&g, page[0], GLASS_W, b, LOOK_TEXT, 0);
    }
    for (int w = 0; w < 300; w++) { ahead += 10; if (!dry) usleep(10000); if (o.now(o.me) >= glass_next(&g)) glass_turn(&g); }
    if (!dry) glass_fb_close(&f);
    return 0;
}
