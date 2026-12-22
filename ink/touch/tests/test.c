/* Strokes with tremble, as this panel reports them (every 22.5 ms, nothing while a finger rests), against the rules of touch.h. */
#include "../touch_dev.h"
#include "data.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { N = 200 };
static const char *const name[] = {"", "DOWN", "TAP", "DOUBLE", "HOLD", "DRAG_BEGIN", "DRAG", "DRAG_END", "BACK", "FORWARD", "HOME", "SWITCHER", "APP_BEFORE", "APP_AFTER", "PANEL", "GLANCE", "TOP",
                                   "SEND", "SHOT", "CLEAN", "PINCH_BEGIN", "PINCH", "PINCH_END", "CANCEL"};
static int checks, failed;
static void ok(int good, const char *what) { checks++; if (!good) failed++, printf("FAILED %s\n", what); }

static unsigned long long seed = 20261222;
static double rnd(double a, double b) { seed ^= seed << 13, seed ^= seed >> 7, seed ^= seed << 17; return a + (b - a) * (double)(seed % 1000003) / 1000002; }
static int coin(void) { return rnd(0, 1) < .5; }

/* ---- one run: feeds the raw changes in order, wakes when touch_next says so, and watches that everything that begins also ends ---- */
static touch T;
static touch_rules R;
static struct { int count[32], open, drag, pinch, held, wrong, keys, order[64], n; double when[32]; gesture last[32]; touch_raw key[4096]; } S;
typedef struct { double t; int slot, down; double u, v; } ev;
static ev E[4096], L[4096];
static int En, Ln;
static double clock0;

static void see(const gesture *g, int n) {
    if (n > 8) S.wrong++;
    for (int i = 0; i < n; i++) {
        int w = g[i].what, was = S.wrong;
        S.count[w]++, S.when[w] = g[i].ms, S.last[w] = g[i];
        if (S.n < 64 && w != DRAG && w != PINCH) S.order[S.n++] = w;
        if (w == DOWN) S.wrong += S.open, S.open = 1;
        else if (w == TAP) S.wrong += !S.open || S.drag, S.open = 0;
        else if (w == DOUBLE) S.wrong += S.drag, S.open = 0;
        else if (w == HOLD) S.wrong += !S.open || S.drag || S.held, S.held = 1;
        else if (w == DRAG_BEGIN) S.wrong += S.drag || (!S.open && !R.follow), S.drag = 1;
        else if (w == DRAG) S.wrong += !S.drag;
        else if (w == DRAG_END) S.wrong += !S.drag, S.drag = S.open = S.held = 0;
        else if (w == PINCH_BEGIN) S.wrong += S.pinch || S.open || S.drag, S.pinch = 1;
        else if (w == PINCH) S.wrong += !S.pinch;
        else if (w == PINCH_END) S.wrong += !S.pinch, S.pinch = 0;
        else if (w == CANCEL) S.wrong += !S.open && !S.pinch, S.open = S.drag = S.pinch = S.held = 0;
        else S.wrong += S.open || S.pinch;
        if (S.wrong > was && getenv("TOUCH_SHOW")) { printf("out of order:"); for (int k = S.n > 9 ? S.n - 9 : 0; k < S.n; k++) printf(" %s", name[S.order[k]]); printf("\n"); } /* the system acts only after the app has let go */
    }
}
static void keys_too(void) {
    touch_raw k[8];
    int n = touch_keys(&T, k);
    for (int i = 0; i < n && S.keys < 4096; i++) S.key[S.keys++] = k[i];
}
static void until(double t) {
    gesture g[8];
    for (int i = 0; i < 50 && touch_next(&T) <= t; i++) { double at = touch_next(&T); see(g, touch_time(&T, at, g)), keys_too(); }
}
static void begin(void) { memset(&S, 0, sizeof S), touch_open(&T, &R), clock0 = 1000, En = 0; }
static void feed(touch_raw r) { gesture g[8]; until(r.ms), see(g, touch_feed(&T, r, g)), keys_too(); }
static touch_raw glass(ev e) { int u = (int)lround(e.u), v = (int)lround(e.v); return (touch_raw){e.t, e.slot, e.down, R.side ? R.w - 1 - v : u, R.side ? u : v}; }
static int by_time(const void *a, const void *b) { const ev *p = a, *q = b; return p->t < q->t ? -1 : p->t > q->t ? 1 : p->slot - q->slot; }
static int loose(void) { /* is anything left hanging? */
    int n = S.open + S.drag + S.pinch + S.wrong + (T.lead >= 0) + T.pair.on + T.hop.on + T.tap.on + T.missed + (touch_next(&T) < 1e17);
    for (int i = 0; i < TOUCH_SLOTS; i++) n += T.f[i].down;
    return n;
}
static int shown;
static void show(void) { /* the first wrong strokes, with TOUCH_SHOW=1 */
    printf("    side %d:", R.side);
    for (int i = 0; i < S.n; i++) printf(" %s", name[S.order[i]]);
    for (int i = 0; i < Ln; i++) printf(" | %g s%d %s%.0f,%.0f", L[i].t - L[0].t, L[i].slot, L[i].down ? "" : "up ", L[i].u, L[i].v);
    printf("\n");
}
static int run(void) {
    memcpy(L, E, sizeof E), Ln = En, qsort(L, (size_t)Ln, sizeof *L, by_time);
    qsort(E, (size_t)En, sizeof *E, by_time);
    for (int i = 0; i < En; i++) feed(glass(E[i]));
    double end = En ? E[En - 1].t : clock0;
    until(end + 3000), clock0 = end + 3000, En = 0;
    return loose();
}
static void add(double t, int slot, int down, double u, double v) { if (En < 4096) E[En++] = (ev){t, slot, down, u, v}; }

/* A finger: lands, goes by (du, dv) at `speed` dots per ms with a soft start and end, rests, lifts. Returns when it has lifted. */
typedef struct { double u, v, t; int slot; double shake; } hand;
static hand put_down(int slot, double u, double v, double t) { add(t, slot, 1, u, v); return (hand){u, v, t, slot, 2}; }
static void go(hand *h, double du, double dv, double speed) {
    double far = hypot(du, dv), ms = far / speed, u = h->u, v = h->v, t0 = h->t;
    if (ms < 23) ms = 23;
    for (double t = 22.5;; t += 22.5) {
        double p = t >= ms ? 1 : t / ms;
        p = p * .7 + .3 * p * p * (3 - 2 * p);
        h->u = u + du * p, h->v = v + dv * p, h->t = t0 + t;
        add(h->t, h->slot, 1, h->u + rnd(-h->shake, h->shake), h->v + rnd(-h->shake, h->shake));
        if (p >= 1) return;
    }
}
static void stay(hand *h, double ms) {
    for (double end = h->t + ms; h->t + 22.5 < end;) { h->t += 22.5; if (rnd(0, 1) < .3) add(h->t, h->slot, 1, h->u + rnd(-h->shake, h->shake), h->v + rnd(-h->shake, h->shake)); }
}
static double up(hand *h) { h->t += rnd(5, 22), add(h->t, h->slot, 0, h->u, h->v); return h->t; }
static void both_up(hand *a, hand *b) { double t = fmax(a->t, b->t); a->t = t + rnd(0, 20), b->t = t + rnd(0, 20), up(a), up(b); } /* they lift together */
static double turn_u(double du, double dv, double deg) { double a = deg * M_PI / 180; return du * cos(a) - dv * sin(a); }
static double turn_v(double du, double dv, double deg) { double a = deg * M_PI / 180; return du * sin(a) + dv * cos(a); }
static double tap(double u, double v, double t) { hand h = put_down(0, u, v, t); stay(&h, rnd(60, 170)); return up(&h); }
static void swipe(double u, double v, double du, double dv, double deg) { hand h = put_down(0, u, v, clock0); go(&h, turn_u(du, dv, deg), turn_v(du, dv, deg), rnd(.4, 6)); up(&h); }

/* ---- the table: 200 of each, upright and sideways ---- */
static double W, H;
static int total_missed, total_false, total;
/* The gestures that must come (each once), and no other one that acts. */
static void expect(const char *title, void (*make)(void), int want) {
    int missed = 0, wrong = 0, hangs = 0;
    touch_rules keep = R;
    for (int i = 0; i < 2 * N; i++) {
        R = keep, R.side = i >= N, W = R.side ? R.h : R.w, H = R.side ? R.w : R.h;
        begin(), make();
        hangs += run() != 0;
        int acts = 0;
        for (int w = TAP; w < CANCEL; w++) if (w != want && w != HOLD && w != DRAG && w != DRAG_BEGIN && w != PINCH && w != PINCH_BEGIN) acts += S.count[w];
        if (want == HOLD) acts -= S.count[DRAG_END];
        else acts += S.count[HOLD];
        if (want && S.count[want] != 1) missed++;
        wrong += acts > 0;
        if (getenv("TOUCH_SHOW") && shown < 40 && (acts || (want && S.count[want] != 1))) { static const char *last; if (last != title) last = title, shown = 0, printf("%s\n", title); if (shown++ < 3) show(); }
    }
    total += 2 * N, total_missed += missed, total_false += wrong;
    printf("  %-58s %-10s missed %3d  false %3d  hanging %3d  of %d\n", title, want ? name[want] : "nothing", missed, wrong, hangs, 2 * N);
    char s[160];
    snprintf(s, sizeof s, "%s: missed %d, false %d, hanging %d", title, missed, wrong, hangs);
    ok(!missed && !wrong && !hangs, s);
    R = keep;
}
static void usual(void) { R = touch_usual(); }
static double deg(void) { return rnd(-22, 22); }

static void m_tap(void) { tap(rnd(0, W), rnd(0, H), clock0); }
static void m_hold(void) { hand h = put_down(0, rnd(0, W), rnd(130, H), clock0); stay(&h, rnd(500, 1500)); up(&h); }
static void m_top(void) { tap(rnd(0, W), rnd(0, 39), clock0); }
static void m_back(void) { swipe(rnd(0, 119), rnd(0, H - 69), rnd(210, 700), 0, deg()); }
static void m_back_low(void) { swipe(rnd(0, 119), rnd(130, H - 69), rnd(210, 700), 0, deg()); }
static void m_forward(void) { swipe(W - 1 - rnd(0, 118), rnd(130, H - 69), -rnd(210, 700), 0, deg()); }
static void m_home(void) { swipe(rnd(W * .1, W * .9), rnd(H - 68, H - 1), 0, -rnd(140, H * .6), deg()); }
static void m_home_flick(void) { hand h = put_down(0, rnd(200, W - 200), rnd(H - 60, H - 1), clock0); go(&h, rnd(-20, 20), -rnd(135, 250), rnd(1, 7)); up(&h); }
static void m_home_lazy(void) { hand h = put_down(0, rnd(300, W - 300), rnd(H - 68, H - 1), clock0); go(&h, rnd(-40, 40), -rnd(200, H * .6), rnd(.8, 5)); stay(&h, rnd(100, 260)); up(&h); }
static void m_home_slow(void) { hand h = put_down(0, rnd(300, W - 300), rnd(H - 68, H - 1), clock0); h.shake = 1; go(&h, 0, -rnd(200, 400), rnd(.15, .4)); up(&h); }
static void m_switch(void) { hand h = put_down(0, rnd(300, W - 300), rnd(H - 68, H - 1), clock0); go(&h, rnd(-60, 60), -rnd(200, H * .6), rnd(.4, 5)); h.shake = 3; stay(&h, rnd(480, 1500)); up(&h); }
static void m_switch_slides(void) { hand h = put_down(0, rnd(300, W - 300), rnd(H - 68, H - 1), clock0); go(&h, 0, -rnd(200, H * .6), rnd(.4, 5)); stay(&h, 500); go(&h, rnd(-200, 200), rnd(-100, 100), 1); up(&h); }
static void m_before(void) { swipe(rnd(0, W - 500), rnd(H - 40, H - 1), rnd(210, 480), 0, rnd(-20, 5)); }
static void m_after(void) { swipe(rnd(500, W - 1), rnd(H - 40, H - 1), -rnd(210, 480), 0, rnd(-5, 20)); }
static void m_panel(void) { swipe(rnd(W * 2 / 3 + 1, W - 1), rnd(0, 119), 0, rnd(150, 700), deg()); }
static void m_arc(void) { hand h = put_down(0, rnd(W * 2 / 3 + 1, W - 1), rnd(0, 119), clock0); go(&h, -rnd(26, 66), rnd(0, 12), rnd(.4, 2.5)); go(&h, -rnd(0, 200), rnd(120, 500), rnd(.4, 6)); up(&h); } /* a thumb: first sideways, then down */
static void m_glance(void) { swipe(rnd(0, W * 2 / 3 - 1), rnd(0, 119), 0, rnd(150, 700), deg()); }
static void m_scroll(void) { swipe(rnd(0, W), rnd(H * .4, H * .6), 0, (coin() ? 1 : -1) * rnd(60, H * .35), rnd(-40, 40)); }
static void m_row(void) { int left = coin(); swipe(left ? rnd(W * .4, W - 125) : rnd(125, W * .6), rnd(130, H - 75), left ? -rnd(60, 400) : rnd(60, 400), 0, deg()); }
static void two(double du, double dv, double lean) {
    double u = rnd(300, W - 300), v = dv > 0 ? rnd(125, H * .4) : dv < 0 ? rnd(H * .6, H - 5) : rnd(H * .3, H * .7), far = rnd(120, 260), late = rnd(0, 75), s = rnd(.5, 3), d = rnd(-lean, lean);
    if (du > 0) u = rnd(100, W * .4); else if (du < 0) u = rnd(W * .6, W - 100);
    hand a = put_down(0, u - far / 2, v + rnd(-40, 40), clock0), b = put_down(1, u + far / 2, v + rnd(-40, 40), clock0 + late);
    double k = rnd(.75, 1.25);
    go(&a, turn_u(du, dv, d), turn_v(du, dv, d), s), go(&b, turn_u(du * k, dv * k, d), turn_v(du * k, dv * k, d), s);
    both_up(&a, &b);
}
static void m_send(void) { two(0, -rnd(160, H * .5), 20); }
static void m_shot(void) { two(0, rnd(160, H * .5), 20); }
static void m_clean(void) { two((coin() ? 1 : -1) * rnd(160, W * .4), 0, 18); }
static void pinch(double from, double to, int one) {
    double a = rnd(0, M_PI), u = W / 2, v = H / 2, c = cos(a), s = sin(a), k = rnd(.4, one ? 2 : 3);
    hand p = put_down(0, u - c * from / 2, v - s * from / 2, clock0), q = put_down(1, u + c * from / 2, v + s * from / 2, clock0 + rnd(0, 75));
    double d = (to - from) / (one ? 1 : 2);
    if (one) stay(&p, fabs(d) / k + 50); else go(&p, -c * d, -s * d, k);
    go(&q, c * d, s * d, k), both_up(&p, &q);
}
static void m_apart(void) { pinch(rnd(130, 250), rnd(400, 700), 0); }
static void m_together(void) { pinch(rnd(400, 700), rnd(130, 250), 0); }
static void m_one(void) { double t = rnd(150, 250); if (coin()) pinch(t, t + rnd(230, 400), 1); else pinch(t + rnd(230, 400), t, 1); }
static void m_double(void) { double u = rnd(0, 420), v = rnd(200, 600), t = tap(u, v, clock0); tap(fmin(428, fmax(0, u + rnd(-40, 40))), v + rnd(-40, 40), t + rnd(60, 280)); }
static void m_double_joined(void) { hand h = put_down(0, rnd(0, 420), rnd(200, 600), clock0); stay(&h, rnd(226, 280)); up(&h); }
static void m_double_hop(void) {
    double u = rnd(60, 360), v = rnd(260, 540);
    hand h = put_down(0, u, v, clock0);
    stay(&h, rnd(70, 150)), h.t += 22.5, h.u += (coin() ? 1 : -1) * rnd(30, 60), add(h.t, 0, 1, h.u, h.v), stay(&h, rnd(60, 100)), up(&h);
}
static void m_single(void) { tap(rnd(0, 420), rnd(200, 600), clock0); }
static void m_middle(void) { tap(rnd(440, 630), rnd(200, 600), clock0); }
static void film(void) { usual(), R.twice[0] = (box){0, 96, 429, 604}, R.twice[1] = (box){643, 96, 429, 604}; }
/* Near misses. */
static void n_back_short(void) { swipe(rnd(0, 119), rnd(130, H - 80), rnd(60, 170), 0, rnd(-10, 10)); }
static void n_back_inside(void) { swipe(rnd(124, W * .5), rnd(130, H - 80), rnd(210, 500), 0, deg()); }
static void n_back_slant(void) { swipe(rnd(0, 119), rnd(300, H - 400), rnd(210, 420), 0, (coin() ? 1 : -1) * rnd(32, 60)); }
static void n_right(void) { swipe(W - 1 - rnd(0, 118), rnd(130, H - 80), -rnd(210, 500), 0, deg()); }
static void n_home_short(void) { swipe(rnd(W * .2, W * .8), rnd(H - 68, H - 1), 0, -rnd(30, 110), rnd(-10, 10)); }
static void n_home_above(void) { swipe(rnd(W * .2, W * .8), rnd(H - 300, H - 72), 0, -rnd(140, H * .5), deg()); }
static void n_home_back(void) { hand h = put_down(0, rnd(200, W - 200), rnd(H - 50, H - 1), clock0); double d = rnd(150, 500); go(&h, 0, -d, rnd(1, 4)), go(&h, 0, d - rnd(0, 80), rnd(1, 4)); up(&h); }
static void n_home_slant(void) { swipe(rnd(W * .4, W * .6), rnd(H - 50, H - 1), 0, -rnd(200, 400), (coin() ? 1 : -1) * rnd(34, 55)); }
static void n_side_short(void) { swipe(rnd(200, W - 200), rnd(H - 40, H - 1), (coin() ? 1 : -1) * rnd(60, 165), 0, rnd(-3, 3)); }
static void n_top_short(void) { swipe(rnd(0, W), rnd(0, 119), 0, rnd(31, 46), rnd(-10, 10)); }
static void n_top_below(void) { swipe(rnd(0, W), rnd(124, 300), 0, rnd(150, H * .5), deg()); }
static void n_two_short(void) { int d = coin() ? 1 : -1; hand a = put_down(0, W / 2 - 90, H / 2, clock0), b = put_down(1, W / 2 + 90, H / 2, clock0 + rnd(0, 75)); go(&a, 0, d * rnd(10, 54), 1), go(&b, 0, d * rnd(100, 300), 1), both_up(&a, &b); }
static void n_two_rest(void) { hand a = put_down(0, rnd(200, 500), H / 2, clock0), b = put_down(1, rnd(600, 900), H / 2, clock0 + rnd(0, 75)); stay(&a, rnd(80, 900)), stay(&b, rnd(80, 900)), both_up(&a, &b); }
static void n_two_against(void) { hand a = put_down(0, W / 2 - 100, H / 2, clock0), b = put_down(1, W / 2 + 100, H / 2, clock0 + rnd(0, 75)); go(&a, 0, rnd(150, 300), 1), go(&b, 0, -rnd(150, 300), 1), both_up(&a, &b); }
static void n_pinch_small(void) { hand a = put_down(0, W / 2 - 150, H / 2, clock0), b = put_down(1, W / 2 + 150, H / 2, clock0 + rnd(0, 75)); int d = coin() ? 1 : -1; if (coin()) stay(&a, 300), go(&b, d * rnd(35, 95), 0, .4); else go(&a, -d * rnd(5, 16), 0, .1), go(&b, d * rnd(5, 16), 0, .1); both_up(&a, &b); }
static void n_palm(void) { hand a = put_down(0, W / 2, H * .7, clock0); go(&a, 0, -H * .4, rnd(.4, .8)); hand b = put_down(1, rnd(0, W), rnd(130, H - 80), clock0 + rnd(200, 400)); stay(&b, rnd(50, 200)), up(&b), up(&a); }
static void n_strip_tap(void) { tap(rnd(0, W), rnd(H - 129, H - 1), clock0); }
static void n_strip_hold(void) { hand h = put_down(0, rnd(0, W), rnd(H - 129, H - 1), clock0); stay(&h, 1000); up(&h); }
static void keyboard(void) { usual(), R.keys = (box){0, 850, 1072, 458}; }

/* A trail of gestures, for the rules about order. */
static int order_is(const char *want) {
    char s[1024] = "";
    for (int i = 0; i < S.n; i++) snprintf(s + strlen(s), sizeof s - strlen(s), "%s%s", i ? " " : "", name[S.order[i]]);
    if (strcmp(s, want)) { printf("  got  %s\n  want %s\n", s, want); return 0; }
    return 1;
}

static void recorded(const char *what, box keys, double from, double scale, double to) {
    int sys = 0, same = 1, hang = 0, raws = 0, touches = 0;
    const point *p = 0;
    for (int set = 0; set < 2; set++) {
        int runs = (int)(set ? sizeof slides_n / sizeof *slides_n : sizeof typing_n / sizeof *typing_n);
        p = set ? slides : typing;
        for (int r = 0; r < runs; r++) {
            int n = set ? slides_n[r] : typing_n[r], fed = 0;
            usual(), R.keys = keys, R.on |= TOUCH_ON(PINCH) | TOUCH_ON(FORWARD) | TOUCH_ON(TOP), begin();
            for (int i = 0; i < n; i++, p++) {
                touch_raw q = {clock0 + p->t, 0, p->x >= 0, p->x < 0 ? 0 : p->x, p->x < 0 ? 0 : (int)lround(to + (p->y - from) * scale)};
                feed(q), raws++, touches += !q.down;
                if (S.keys != ++fed || memcmp(&S.key[fed - 1].slot, &q.slot, 4 * sizeof(int)) || S.key[fed - 1].ms != q.ms) same = 0;
            }
            until(1e9);
            for (int w = DOWN; w <= CANCEL; w++) sys += S.count[w];
            hang += loose() != 0;
        }
    }
    printf("  %s: %d touches, %d reports, %d gestures\n", what, touches, raws, sys);
    char s[160];
    snprintf(s, sizeof s, "%s: his touches on the keyboard make no gesture, reach the keyboard unchanged and end", what);
    ok(!sys && same && !hang, s);
}

/* The same fingers with no keyboard there: joined taps must come apart, slides must not. */
static void recorded_page(void) {
    const point *p = typing;
    int taps = 0, letters = 0, cut = 0, drags = 0, all = (int)(sizeof slides_n / sizeof *slides_n), hang = 0;
    for (int r = 0; r < (int)(sizeof typing_n / sizeof *typing_n); r++) {
        usual(), R.on = 0, begin();
        for (int i = 0; i < typing_n[r]; i++, p++) feed((touch_raw){clock0 + p->t, 0, p->x >= 0, p->x, p->y});
        until(1e9), taps += S.count[TAP], letters += typing_letters[r], hang += loose() != 0;
    }
    p = slides;
    for (int r = 0; r < all; r++) {
        usual(), R.on = 0, R.drags = DRAG_FREE, begin();
        for (int i = 0; i < slides_n[r]; i++, p++) feed((touch_raw){clock0 + p->t, 0, p->x >= 0, p->x, p->y});
        until(1e9), cut += S.count[TAP] > 0 || S.count[DRAG_BEGIN] != 1, drags += S.count[DRAG_END], hang += loose() != 0;
    }
    int lifts = 0;
    for (size_t i = 0; i < sizeof typing / sizeof *typing; i++) lifts += typing[i].x < 0;
    printf("  his typing as taps on a page: %d touches of the panel, %d taps meant (a double letter as one), %d found; his %d slides: %d cut or lost\n", lifts, letters, taps, all, cut);
    ok(taps > lifts && taps >= letters * 85 / 100 && taps <= letters + 5, "joined taps come apart on a page too");
    ok(!cut && !hang, "a slide is never cut into taps");
}

static void orders(void) {
    hand h, k;
    usual(), begin(), tap(500, 700, clock0), run(), ok(order_is("DOWN TAP"), "a tap");
    begin(), h = put_down(0, 500, 700, clock0), stay(&h, 600), up(&h), run(), ok(order_is("DOWN HOLD CANCEL"), "a hold, no tap after it");
    begin(), h = put_down(0, 500, 700, clock0), stay(&h, 600), go(&h, 200, 40, 1), up(&h), run(), ok(order_is("DOWN HOLD DRAG_BEGIN DRAG_END"), "hold and drag"), ok(abs(S.last[DRAG_END].x - 700) < 5 && abs(S.last[DRAG_END].y - 740) < 5, "it goes any way");
    begin(), swipe(500, 900, 10, -300, 0), run(), ok(order_is("DOWN DRAG_BEGIN DRAG_END") && S.last[DRAG_END].x == 500 && S.last[DRAG_END].vy < -.1f, "a scroll keeps its column and has a speed");
    begin(), h = put_down(0, 60, 700, clock0), stay(&h, 200), go(&h, 300, 0, 2), up(&h), run(), ok(order_is("DOWN CANCEL BACK"), "the app hears CANCEL before the system takes its finger");
    begin(), h = put_down(0, 60, 700, clock0), go(&h, 300, 0, 3), up(&h), run(), ok(order_is("BACK"), "a quick one never reaches the app");
    R.on = 0, begin(), h = put_down(0, 60, 700, clock0), go(&h, 300, 0, 3), up(&h), run(), ok(order_is(""), "Back off and no sideways drags: nothing");
    R.drags = DRAG_FREE, begin(), swipe(1000, 1440, -300, -300, 0), run(), ok(order_is("DOWN DRAG_BEGIN DRAG_END"), "all off: a drawing gets every finger");
    usual(), R.on &= ~TOUCH_ON(SWITCHER), begin(), h = put_down(0, 500, 1440, clock0), go(&h, 0, -400, 1), stay(&h, 900), up(&h), run(), ok(order_is("HOME") && S.when[HOME] < h.t - 700, "without open apps Home need not wait for the lift");
    usual(), R.follow = 1, begin(), h = put_down(0, 900, 20, clock0), go(&h, 0, 500, 3), up(&h), run(), ok(order_is("PANEL DRAG_BEGIN DRAG_END") && S.last[DRAG_END].y > 500, "a sheet that follows the finger");
    /* two fingers */
    usual(), begin(), h = put_down(0, 400, 700, clock0), stay(&h, 200), k = put_down(1, 600, 700, h.t), go(&h, 0, -300, 1), go(&k, 0, -300, 1), up(&h), up(&k), run(), ok(order_is("DOWN CANCEL SEND"), "the app's finger is taken back when the second one lands");
    R.on |= TOUCH_ON(PINCH), begin(), h = put_down(0, 400, 700, clock0), k = put_down(1, 600, 700, clock0), go(&h, -200, 0, 1), go(&k, 200, 0, 1), up(&k), stay(&h, 100), k = put_down(1, 620, 700, h.t), go(&k, -200, 0, 1), go(&h, 150, 0, 1), up(&h), up(&k), run();
    ok(order_is("PINCH_BEGIN PINCH_END PINCH_BEGIN PINCH_END"), "a pinch taken up again with one finger still down");
    begin(), h = put_down(0, 400, 700, clock0), k = put_down(1, 600, 700, clock0), go(&h, -200, 0, 1), go(&k, 200, 0, 1), up(&h), up(&k), run(), ok(S.last[PINCH_BEGIN].scale > 1 && S.last[PINCH_BEGIN].scale < 1.6 && fabs(S.last[PINCH_END].scale - 3) < .1, "from 200 to 600 dots is three times");
    usual(), begin(), h = put_down(0, 400, 300, clock0), k = put_down(1, 600, 300, clock0), go(&h, 0, 300, 2), go(&k, 0, 300, 2), up(&k), h.t += 1, k = put_down(1, 800, 600, h.t), stay(&k, 100), up(&k), stay(&h, 100), up(&h), k = put_down(1, 800, 600, h.t + 50), stay(&k, 80), up(&k), run(), ok(order_is("SHOT"), "his third finger lands late and is no tap");
    /* a second finger while the first is on the keyboard; two taps that the panel joined, from the page to the keys */
    keyboard(), begin(), h = put_down(0, 500, 1000, clock0), k = put_down(1, 500, 400, clock0 + 30), stay(&h, 300), stay(&k, 100), up(&h), up(&k), run(), ok(order_is("DOWN TAP") && S.keys >= 2 && !S.key[S.keys - 1].down, "keyboard and page at the same time");
    begin(), h = put_down(0, 500, 1000, clock0), k = put_down(1, 600, 1000, clock0 + 30), go(&h, 0, -300, 1), go(&k, 0, -300, 1), up(&h), up(&k), run(), ok(order_is(""), "two thumbs on the keys are no gesture");
    begin(), h = put_down(0, 500, 400, clock0), stay(&h, 120), h.t += 22.5, h.u = 540, h.v = 1000, add(h.t, 0, 1, h.u, h.v), stay(&h, 90), up(&h), run(), ok(order_is("DOWN TAP") && S.keys >= 2 && S.key[0].down && S.key[0].y == 1000 && !S.key[S.keys - 1].down, "a tap on the page, joined with one on the keys");
    begin(), swipe(500, 1400, 0, -400, 0), run(), ok(order_is("HOME") && !S.keys, "Home crosses the keys and they do not feel it");
    begin(), swipe(500, 1316, 0, -300, 0), run(), ok(order_is("") && S.keys, "a thumb that lands low, in the last gap, is the keyboard's");
    usual(), begin(), h = put_down(0, 300, 500, clock0), stay(&h, 120), h.t += 22.5, h.u = 800, add(h.t, 0, 1, h.u, h.v), stay(&h, 90), up(&h), run(), ok(order_is("DOWN TAP DOWN TAP") && abs(S.last[TAP].x0 - 800) < 3, "two joined taps on two places");
    begin(), h = put_down(0, 60, 500, clock0), stay(&h, 120), h.t += 22.5, h.u = 400, add(h.t, 0, 1, h.u, h.v), stay(&h, 90), up(&h), run(), ok(order_is("DOWN TAP DOWN TAP"), "... are not Back");
    begin(), h = put_down(0, 500, 1440, clock0), stay(&h, 120), h.t += 22.5, h.v = 1100, add(h.t, 0, 1, h.u, h.v), stay(&h, 90), up(&h), run(), ok(order_is("DOWN TAP DOWN TAP"), "... and not Home");
    film(), begin(); { double t = clock0; for (int i = 0; i < 3; i++) t = tap(200, 300, t) + 150; } run(), ok(order_is("DOWN DOUBLE DOUBLE"), "each further tap counts");
    begin(); { double t = tap(200, 300, clock0); tap(900, 300, t + 150); } run(), ok(order_is("DOWN TAP DOWN TAP"), "one tap on each side is no double tap");
    begin(), tap(500, 300, clock0), qsort(E, (size_t)En, sizeof *E, by_time);
    { double lifted = E[En - 1].t; run(), ok(S.when[TAP] == lifted, "outside the boxes a tap does not wait"); }
    begin(); { double t = tap(200, 300, clock0); (void)t; run(), ok(S.count[TAP] == 1, "a single tap comes"); }
}

static void lost(void) {
    gesture g[8];
    usual(), begin(), feed((touch_raw){1000, 0, 1, 500, 700}), until(1100), see(g, touch_drop(&T, 1, 1100, g));
    ok(order_is("DOWN CANCEL") && !loose(), "the device lost track: the app is told, no finger is down");
    feed((touch_raw){1120, 0, 1, 500, 700}), feed((touch_raw){1200, 0, 0, 500, 700}), ok(order_is("DOWN CANCEL DOWN TAP"), "and the next tap works");
    begin(), feed((touch_raw){1000, 0, 1, 500, 700}), until(1100), see(g, touch_drop(&T, 0, 1100, g)), feed((touch_raw){1120, 0, 1, 500, 300}), feed((touch_raw){1200, 0, 0, 500, 300});
    ok(order_is("DOWN CANCEL") && !loose(), "another app came to the front: this finger means nothing to it");
    begin(), feed((touch_raw){1000, 0, 1, 500, 700}), until(9000), feed((touch_raw){9000, 1, 1, 300, 300}), feed((touch_raw){9080, 1, 0, 300, 300});
    ok(order_is("DOWN HOLD CANCEL DOWN TAP"), "a lift that never came does not turn every tap into two fingers");
    feed((touch_raw){9200, 0, 0, 0, 0}), feed((touch_raw){9300, 0, 1, 500, 700}), feed((touch_raw){9380, 0, 0, 0, 0}), until(1e9), ok(S.count[TAP] == 2 && !loose(), "and its slot works again");
    usual(), R.on |= TOUCH_ON(PINCH), begin(), feed((touch_raw){1000, 0, 1, 400, 700}), feed((touch_raw){1000, 1, 1, 600, 700}), feed((touch_raw){1050, 0, 1, 300, 700}), feed((touch_raw){1050, 1, 1, 700, 700});
    see(g, touch_drop(&T, 1, 1100, g)), ok(order_is("PINCH_BEGIN CANCEL") && !loose(), "a pinch ends when the device loses track");
    feed((touch_raw){1100, 99, 1, 5, 5}), feed((touch_raw){1100, -1, 1, 5, 5}), feed((touch_raw){500, 0, 0, 5, 5}), ok(!loose(), "nonsense from the device does nothing");
    /* Anything at all, for a long time: nothing may hang or be out of order. */
    int bad = 0;
    for (int r = 0; r < 3000; r++) {
        usual(), R.side = coin(), R.on = r % 3 ? 0xffffff : (unsigned)rnd(0, 1 << 24), R.drags = (int)rnd(0, 7.9), R.follow = 0;
        if (coin()) R.keys = R.side ? (box){0, 474, 1448, 458} : (box){0, 850, 1072, 458};
        if (coin()) R.twice[0] = (box){0, 0, 500, 700}, R.twice[1] = (box){600, 0, 400, 700};
        begin();
        double t = 1000;
        int down[3] = {0};
        for (int i = 0; i < 150; i++) {
            int s = (int)rnd(0, 2.99);
            t += coin() ? 0 : rnd(0, rnd(0, 1) < .1 ? 700 : 60);
            if (rnd(0, 1) < .01) { int gone = coin(); see(g, touch_drop(&T, gone, t, g)), keys_too(); if (gone) memset(down, 0, sizeof down); continue; }
            if (down[s] && rnd(0, 1) < .25) down[s] = 0;
            else down[s] = 1;
            touch_raw q = {t, s, down[s], (int)rnd(0, 1071), (int)rnd(0, 1447)};
            if (rnd(0, 1) < .7 && T.f[s].down) q.x = (R.side ? 1071 - T.f[s].y : T.f[s].x) + (int)rnd(-60, 60), q.y = (R.side ? T.f[s].x : T.f[s].y) + (int)rnd(-60, 60);
            feed(q);
        }
        for (int s = 0; s < 3; s++) if (down[s]) feed((touch_raw){t + 30, s, 0, 0, 0});
        until(t + 5000);
        bad += loose() != 0;
    }
    printf("  3000 runs of 150 random changes with random rules: %d with something hanging or out of order\n", bad);
    ok(!bad, "random fingers");
}

static void device(void) {
    enum { SYN = 0, ABS = 3, SLOT = 0x2f, X = 0x35, Y = 0x36, ID = 0x39 };
    touch_dev d;
    touch_raw r[16];
    int n = 0;
#define ALL() for (n = 0; n < 16 && touch_dev_next(&d, &r[n]) == TOUCH_DEV_RAW; n++) {}
#define REC(...) do { int a[][3] = {__VA_ARGS__}; for (size_t i = 0; i < sizeof a / sizeof *a; i++) touch_dev_take(&d, a[i][0], a[i][1], a[i][2], 5); } while (0)
    touch_dev_start(&d, 1072, 1448, 0, 2143, 0, 2895);
    REC({ABS, X, 7}, {SYN, 0, 0}, {ABS, ID, -1}, {SYN, 0, 0});
    ALL(); ok(n == 0, "a finger that was down before we came does not count");
    REC({ABS, ID, 5}, {ABS, X, 1000}, {ABS, Y, 2000});
    ALL(); ok(n == 0, "nothing before the report is whole");
    REC({SYN, 0, 0}, {ABS, ID, -1}, {SYN, 0, 0});
    ALL(); ok(n == 2 && r[0].down && r[0].x == 499 && r[0].y == 999 && !r[1].down, "a tap, in dots of the glass");
    REC({ABS, ID, 6}, {SYN, 0, 0}, {ABS, ID, -1}, {SYN, 0, 0});
    ALL(); ok(n == 2 && r[0].down && r[0].x == 499 && r[0].y == 999, "a tap exactly where the last one lifted sends no place, and counts");
    REC({ABS, ID, 7}, {ABS, X, 100}, {SYN, 0, 0}, {ABS, ID, 8}, {ABS, X, 300}, {SYN, 0, 0});
    ALL(); ok(n == 3 && r[0].down && !r[1].down && r[2].down && r[2].x == 149, "a new number without a lift: the old finger lifts first");
    REC({ABS, X, 400}, {ABS, ID, -1}, {SYN, 0, 0});
    ALL(); ok(n == 2 && r[0].x == 199 && !r[1].down, "the last place comes before the lift");
    REC({ABS, ID, 9}, {ABS, SLOT, 1}, {ABS, ID, 10}, {ABS, X, 500}, {ABS, Y, 500}, {SYN, 0, 0});
    ALL(); ok(n == 2 && r[0].slot == 0 && r[1].slot == 1, "two fingers in one report");
    REC({SYN, 3, 0}, {ABS, X, 600}, {SYN, 0, 0}, {ABS, X, 700}, {SYN, 0, 0});
    ok(touch_dev_next(&d, r) == TOUCH_DEV_LOST, "the kernel dropped something: said once");
    ALL(); ok(n == 0, "and fingers from before are gone");
    REC({ABS, ID, -1}, {ABS, ID, 11}, {SYN, 0, 0}, {ABS, SLOT, 77}, {ABS, ID, 3}, {ABS, X, 1}, {SYN, 0, 0});
    ALL(); ok(n == 1 && r[0].slot == 1 && r[0].down && r[0].x == 349, "the next landing counts, at the newest place; a slot too high does nothing");
}

int main(void) {
    if (getenv("TOUCH_SEED")) seed += strtoull(getenv("TOUCH_SEED"), 0, 10) * 7919; /* other strokes */
    printf("200 upright and 200 sideways of each:\n");
    usual(), expect("tap anywhere", m_tap, TAP), expect("rest", m_hold, HOLD);
    expect("scroll", m_scroll, DRAG_END);
    R.drags |= DRAG_SIDEWAYS, expect("row to the side", m_row, DRAG_END), usual();
    expect("Back from the left edge", m_back, BACK), expect("up from the bottom", m_home, HOME), expect("a short flick up", m_home_flick, HOME);
    expect("up, then 100 to 260 ms of rest, lift", m_home_lazy, HOME), expect("up very slowly", m_home_slow, HOME);
    expect("up and hold", m_switch, SWITCHER), expect("up and hold, then away", m_switch_slides, SWITCHER);
    expect("along the bottom to the right", m_before, APP_BEFORE), expect("along the bottom to the left", m_after, APP_AFTER);
    expect("down, right third", m_panel, PANEL), expect("down, left two thirds", m_glance, GLANCE), expect("down in an arc, right third", m_arc, PANEL);
    R.on &= ~TOUCH_ON(GLANCE), expect("down, left two thirds, no Glance there", m_glance, PANEL), usual();
    expect("two fingers up", m_send, SEND), expect("two fingers down", m_shot, SHOT), expect("two fingers sideways", m_clean, CLEAN);
    R.on |= TOUCH_ON(PINCH), expect("two fingers up, pinch on", m_send, SEND), expect("two fingers down, pinch on", m_shot, SHOT), expect("two fingers sideways, pinch on", m_clean, CLEAN);
    expect("pinch apart", m_apart, PINCH_END), expect("pinch together", m_together, PINCH_END), expect("pinch, one finger rests", m_one, PINCH_END), usual();
    R.on |= TOUCH_ON(FORWARD), expect("Forward from the right edge", m_forward, FORWARD), usual();
    R.on |= TOUCH_ON(TOP), expect("tap at the top edge", m_top, TOP), expect("down from the top, TOP on", m_panel, PANEL), usual();
    film(), expect("two taps", m_double, DOUBLE), expect("two taps the panel joined, one place", m_double_joined, DOUBLE), expect("two taps the panel joined, a hop", m_double_hop, DOUBLE);
    expect("one tap where two could be", m_single, TAP), expect("a tap in the middle of a film", m_middle, TAP);
    printf("near misses:\n"), usual(), R.drags = 0;
    expect("Back too short", n_back_short, 0), expect("Back from inside", n_back_inside, 0), expect("Back slanting", n_back_slant, 0), expect("from the right edge, Forward off", n_right, 0);
    expect("Home too short", n_home_short, 0), expect("Home from above the zone", n_home_above, 0), expect("up and back down", n_home_back, 0), expect("Home slanting", n_home_slant, 0);
    expect("along the bottom, too short", n_side_short, 0), expect("down from the top, too short", n_top_short, 0), expect("down from below the zone", n_top_below, 0);
    expect("two fingers, one hardly moves", n_two_short, 0), expect("two fingers rest", n_two_rest, 0), expect("two fingers, one up, one down", n_two_against, 0);
    R.on |= TOUCH_ON(PINCH), expect("a pinch too small, pinch on", n_pinch_small, 0), expect("two fingers rest, pinch on", n_two_rest, 0);
    usual(), expect("a palm while he scrolls", n_palm, DRAG_END);
    R.drags = DRAG_SIDEWAYS, expect("a row swiped from the right edge", n_right, DRAG_END);
    printf("with the keyboard open:\n");
    int sides = 0;
    for (int i = 0; i < 2 * N; i++) { /* upright only: the box of the keys lies otherwise when turned */
        keyboard(), W = 1072, H = 1448, begin();
        int what = i % 4 == 0 ? HOME : i % 4 == 1 ? SWITCHER : i % 4 == 2 ? APP_BEFORE : 0;
        if (what == HOME) swipe(rnd(150, 900), rnd(1320, 1447), 0, -rnd(140, 700), deg());
        else if (what == SWITCHER) { hand h = put_down(0, rnd(200, 800), rnd(1320, 1447), clock0); go(&h, 0, -rnd(200, 700), rnd(.5, 4)), stay(&h, 600), up(&h); }
        else if (what == APP_BEFORE) swipe(rnd(0, 500), rnd(1330, 1447), rnd(210, 480), 0, rnd(-15, 5));
        else if (i % 8 == 3) n_strip_tap(); else n_strip_hold();
        int bad = run(), n = 0;
        for (int w = DOWN; w <= CANCEL; w++) n += S.count[w];
        sides += bad || S.keys || n != (what != 0) || (what && S.count[what] != 1);
    }
    printf("  the free strip: Home, open apps, last app, taps that do nothing: %d wrong of %d\n", sides, 2 * N), ok(!sides, "the free strip under the keys");
    (void)m_back_low;
    recorded("today's keyboard", (box){0, 960, 1072, 454}, 0, 1, 0);
    recorded("the lifted keyboard", (box){0, 850, 1072, 458}, 1414, 94 / 104., 1308);
    recorded_page();
    printf("all together: %d strokes, %d missed, %d false\n", total, total_missed, total_false);
    orders(), lost(), device();
    printf("%d checks, %d failed\n", checks, failed);
    return failed != 0;
}
