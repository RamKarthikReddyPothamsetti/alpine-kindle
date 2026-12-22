/* try: the first test of glass/ and touch/ on the real Kindle, for his eyes and his finger (22 Dec 2026).
 * Page 1: the same text twice, above resting in four greys, below in pure black and white; both move in the same refresh. Which half looks better at rest?
 * Page 2: each tap changes a picture into a text page and back, without a flash. Is anything of the picture left?
 * The answers go to /root/waves.log. Leave: swipe from the left edge, Home, or ten minutes without a touch. The pages are made on the Mac (build.sh). */
#include <math.h>
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "../glass/glass.h"
#include "../touch/touch.h"
#include "../core/coast.h"
#ifdef TRY_SIM
#include "try_sim.h"
#else
#include "../touch/touch_dev.h"
#define LOG "/root/waves.log"
typedef touch_dev source;
enum { SOURCE_RAW = TOUCH_DEV_RAW };
static int source_open(source *s, int w, int h) { return touch_dev_open(s, 0, w, h); }
static int source_next(source *s, touch_raw *r) { return touch_dev_next(s, r); }
static void source_close(source *s) { touch_dev_close(s); }
static void source_wait(source *s, int fd, double ms) { (void)s; struct pollfd p = {fd, POLLIN, 0}; poll(&p, 1, ms <= 0 ? 0 : ms > 60000 ? 60000 : (int)ceil(ms)); }
#endif
#define FILE_IN(name, path) __asm__(".section " PLACE "\n.balign 16\n.globl " SYM(name) "\n" SYM(name) ":\n.incbin \"" path "\"\n.text\n"); extern const uint8_t name[]
#ifdef __APPLE__
#define PLACE "__TEXT,__const"
#define SYM(n) "_" #n
#else
#define PLACE ".rodata"
#define SYM(n) #n
#endif
FILE_IN(frame1, "build/frame1.raw");
FILE_IN(frame2, "build/frame2.raw");
FILE_IN(tall, "build/tall.raw");
FILE_IN(picture, "build/picture.raw");
enum { W = GLASS_W, H = GLASS_H, HEAD = 122, HALF = 556, GAP = 12, FOOT = HEAD + 2 * HALF + GAP, KEYS_Y = FOOT + 40, KEYS_H = 110, LONG = 3400, STEP = 130, IDLE = 600000 };
static const box AREA = {0, HEAD, W, FOOT - HEAD};
static glass g;
static glass_out out;
static uint8_t page[H][W];
static double now(void) { return out.now(out.me); }

static void lay(int at) { /* the text from row `at` on in both halves */
    for (int y = 0; y < HALF; y++) {
        const uint8_t *s = tall + (long)(at + y) * W;
        memcpy(page[HEAD + y], s, W);
        for (int x = 0; x < W; x++) page[HEAD + HALF + GAP + y][x] = s[x] < 0x98 ? 0 : 255;
    }
}
static void note(int second, int a) {
    static const char *const said[2][3] = {{"four greys look BETTER", "SAME", "black and white look BETTER"}, {"ALL GONE", "A LITTLE LEFT", "CLEARLY LEFT"}};
    char when[32]; time_t t = time(0);
    FILE *f = fopen(LOG, "a");
    if (!f) return;
    strftime(when, sizeof when, "%m-%d %H:%M", gmtime(&t));
    fprintf(f, "%s UTC, try, told %d degrees, %s: %s\n", when, g.told, second ? "text after a picture" : "text at rest", said[second][a]), fclose(f);
}
static void begin(int second) {
    memcpy(page, second ? frame2 : frame1, sizeof page);
    if (!second) lay(0);
    glass_show(&g, page[0], W, (box){0, 0, W, H}, LOOK_TEXT, 0);
    if (second) glass_flash(&g); /* the very first page brings one by itself */
}

int main(void) {
    static touch t;
    touch_rules r = touch_usual();
    source in;
    glass_fb fb;
    if (glass_fb_open(&fb, &out)) return 1;
    int fd = source_open(&in, W, H);
    if (fd < 0) return 1;
    glass_open(&g, &out, 0), glass_warm(&g, glass_fb_degrees());
    r.on = TOUCH_ON(BACK) | TOUCH_ON(HOME), touch_open(&t, &r);
    int second = 0, at = 0, from = 0, shown = 0, still = 1, picture_on = 0, end = 0;
    double sent = 0, touched = now();
    coast c = {0};
    begin(0);
    while (!end) {
        gesture what[8];
        touch_raw raw;
        int n = 0, got;
        double time = now(), next = fmin(touch_next(&t), glass_next(&g));
        if (c.on || at != shown || !still) next = fmin(next, fmax(time + 4, sent + STEP));
        next = fmin(next, touched + IDLE);
        source_wait(&in, fd, next - time);
        while ((got = source_next(&in, &raw)) > 0 || n == 0) {
            if (got > 0 && got == SOURCE_RAW) n = touch_feed(&t, raw, what), touched = now();
            else if (got > 0) n = touch_drop(&t, 1, now(), what);
            else n = touch_time(&t, now(), what);
            for (int i = 0; i < n; i++) {
                gesture e = what[i];
                if (e.what == BACK || e.what == HOME) end = 1;
                if (e.what == DOWN) c.on = 0;
                if (e.what == DRAG_BEGIN) from = at + e.y - e.y0, still = 0; /* it does not jump by what the finger went before it counted */
                if ((e.what == DRAG || e.what == DRAG_BEGIN) && !second) at = from + e.y0 - e.y;
                if (e.what == CANCEL) still = 1;
                if (e.what == DRAG_END) {
                    if (!second && coast_start(&c, now(), at, -e.vy, STEP, HALF)) coast_limit(&c, now(), e.vy > 0 ? 0 : LONG - HALF);
                    still = 1;
                }
                at = at < 0 ? 0 : at > LONG - HALF ? LONG - HALF : at;
                if (e.what != TAP) continue;
                if (e.y0 >= KEYS_Y && e.y0 < KEYS_Y + KEYS_H) {
                    int a = e.x0 < 366 ? 0 : e.x0 < 706 ? 1 : 2;
                    note(second, a);
                    if (second) end = 1; else second = 1, c.on = 0, begin(1);
                } else if (second && box_has(AREA, e.x0, e.y0)) {
                    picture_on = !picture_on;
                    memcpy(page[HEAD], picture_on ? picture : frame2 + (long)HEAD * W, (size_t)(FOOT - HEAD) * W);
                    glass_show(&g, page[0], W, AREA, picture_on ? LOOK_PICTURE : LOOK_TEXT, 0);
                }
            }
            if (got < 0) end = 1; /* the panel is gone */
            if (got <= 0) break;
        }
        time = now();
        if (time > touched + IDLE) end = 1;
        if (c.on) { at = (int)coast_at(&c, time); if (at == (int)c.end) c.on = 0; }
        if (!second && at != shown && time >= sent + STEP) lay(at), glass_show(&g, page[0], W, AREA, LOOK_TEXT, 1), shown = at, sent = time;
        if (glass_next(&g) <= now()) glass_turn(&g);
    }
    for (double stop = now() + 3000; glass_next(&g) < 1e17 && now() < stop;) source_wait(&in, -1, fmax(1, glass_next(&g) - now())), glass_turn(&g);
    source_close(&in), glass_fb_close(&fb);
    return 0;
}
