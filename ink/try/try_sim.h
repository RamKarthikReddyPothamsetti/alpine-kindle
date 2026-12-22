/* The pretend Kindle for try.c on the Mac: the display of glass_sim, a finger from a list, and a look at the ink whenever the list says so. */
#include <stdlib.h>
#include "../glass/glass_sim.h"
#define LOG "build/try.log"
#define glass_fb_open sim_fb_open
#define glass_fb_close(f) (void)(f)
#define glass_fb_degrees() 28
enum { SOURCE_RAW = 1 };
typedef struct { int at; } source;
static glass_sim sim;
static struct { double t; int kind, x, y; } list[4000]; /* kind: 0 lift, 1 down or move, 2 look at the ink */
static int listed, wrong, looks;
static double when;
static void add_(double wait, int kind, int x, int y) { when += wait, list[listed].t = when, list[listed].kind = kind, list[listed].x = x, list[listed++].y = y; }
static void swipe_(int x0, int y0, int x1, int y1, int ms) { for (int i = 0, n = ms / 12; i <= n; i++) add_(12, 1, x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n); add_(8, 0, x1, y1); }
static void tap_(int x, int y) { add_(100, 1, x, y), add_(70, 0, x, y); }
static glass g;
static int sim_fb_open(glass_fb *f, glass_out *o) { (void)f; if (sim_open(&sim, getenv("MAKER"), 0, 7, o)) return -1; sim_reset(&sim, 7), sim.told = &g.told; return 0; }
static int source_open(source *s, int w, int h) {
    (void)w, (void)h, s->at = 0;
    add_(3000, 2, 0, 0);
    swipe_(500, 1100, 500, 600, 900), add_(3500, 2, 1, 0);              /* slowly, and it rests */
    swipe_(500, 1100, 500, 500, 130), add_(4500, 2, 1, 0);              /* a flick */
    for (int i = 0; i < 6; i++) swipe_(500, 700, 500, i & 1 ? 1000 : 400, 200), add_(150, 0, 0, 0);
    add_(4000, 2, 1, 0), tap_(190, 1340), add_(3000, 2, 0, 0);          /* page 2 */
    for (int i = 0; i < 5; i++) tap_(500, 700), add_(2500, 2, !(i & 1) ? 3 : 2, 0);
    for (int i = 0; i < 9; i++) tap_(500, 700), add_(120, 0, 0, 0);     /* faster than it can follow */
    add_(4000, 2, 0, 0), swipe_(5, 700, 500, 700, 200), add_(500, 0, 0, 0);
    return 1;
}
static uint8_t page[GLASS_H][GLASS_W];
static void look_(int kind) {
    static uint8_t before[GLASS_H][GLASS_W];
    int off = 0, most = 0, moved = memcmp(before, page, sizeof page) != 0;
    for (int y = 0; y < GLASS_H; y++) for (int x = 0; x < GLASS_W; x++) {
        int n = sim.name[y][x], d = abs(n / 2 * 17 - page[y][x]);
        if (n > 30 || d > 48 || sim.pos[y][x] != sim_number(&sim, n)) off++;
        if (d > most) most = d;
    }
    for (int i = 0; i < SIM_BAD; i++) if (sim.bad[i]) printf("  the driver: %s, %d times\n", sim.what[i], sim.bad[i]), off++;
    if (kind && !moved) printf("  the page has not changed\n"), off++;
    printf("look %d at %.1f s: %s%d dots wrong, farthest shade %d, %ld refreshes, %ld flashes\n", ++looks, sim.clock / 1000, off ? "FAIL " : "", off, most, sim.sends, sim.flashes);
    wrong += !!off, memcpy(before, page, sizeof page);
}
static void source_wait(source *s, int fd, double ms) {
    double t = sim.clock + (ms < 0 ? 0 : ms);
    (void)fd;
    if (s->at < listed && list[s->at].t < t) t = list[s->at].t;
    sim_until(&sim, t > sim.clock ? t : sim.clock + .01);
    if (s->at >= listed && sim.clock > when + 700000) printf("FAIL it did not end\n"), exit(1);
}
static int source_next(source *s, touch_raw *r) {
    while (s->at < listed && list[s->at].t <= sim.clock) {
        int i = s->at++;
        if (list[i].kind == 2) { look_(list[i].x); continue; }
        if (list[i].kind == 0 && !list[i].x) continue;
        *r = (touch_raw){list[i].t, 0, list[i].kind, list[i].x, list[i].y};
        return SOURCE_RAW;
    }
    return 0;
}
static void source_close(source *s) { (void)s; printf("%d looks, %d failed\n", looks, wrong); if (wrong) exit(1); }
