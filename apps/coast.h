/* coast.h: a page or a list that keeps moving after the finger has let go, slower and slower, as on a phone (SPEC.md section 0, no. 43).
 * One curve for every app. The speed falls evenly: speed(t) = v * exp(-t / T). It begins with the finger's own speed, so nothing jumps at the lift,
 * and it ends where one refresh would move it by less than COAST_STEP. Only numbers here: no clock, no drawing. Times in ms, places in px. */
#ifndef COAST_H
#define COAST_H
#include <math.h>

#define COAST_T 300.0    /* how long it goes on: a lift at v px/ms goes about v * COAST_T px. An iPhone has 500; at 6 pictures a second that is "too floaty" (his, 21 Dec 2026, twice) */
#define COAST_LEAST 0.3  /* px/ms: slower than this at the lift, and it stays where it is */
#define COAST_STEP 12    /* px: a place nearer than this is reached */
#define COAST_END 45     /* px: the last step of a run; smaller ones look like creeping */
#define COAST_PAGE COAST_T /* whole pages (Web, Sonnet). His flicks go 3 to 5 px/ms: 4 px/ms runs 1100 px in 0.8 s. Before: 550 and 28, 1500 px and more in 1.5 s, "still too floaty" */
#define COAST_SCREENS 4  /* screens a second at most, also after several quick flicks */

typedef struct { int on; double t0, from, v, T, slow, end; } coast; /* slow: the speed at which it ends */

/* The finger has lifted at `now`, the page stands at `from` and went with v px/ms. refresh: ms one refresh takes; screen: px. 0: too slow, it stays. */
static int coast_start(coast *c, double now, double from, double v, double refresh, int screen) {
    double most = COAST_SCREENS * screen / 1000.0, slow = COAST_END / refresh;
    v = v > most ? most : v < -most ? -most : v;
    c->on = fabs(v) >= COAST_LEAST && fabs(v) > slow;
    c->t0 = now, c->from = from, c->v = c->on ? v : 0, c->T = COAST_T, c->slow = slow;
    c->end = c->on ? from + (v - copysign(slow, v)) * COAST_T : from;
    return c->on;
}
static double coast_speed(const coast *c, double t) { return c->on ? c->v * exp(-(t > c->t0 ? t - c->t0 : 0) / c->T) : 0; }
/* Where it is at t. From the end on: the end. */
static double coast_at(const coast *c, double t) {
    if (!c->on || fabs(coast_speed(c, t)) <= c->slow) return c->end;
    return c->from + (c->v - coast_speed(c, t)) * c->T;
}
static void coast_stop(coast *c) { c->on = 0; }
/* It can't go past this place (the page's top or end): it slows down sooner and comes to rest there. */
static void coast_limit(coast *c, double now, double place) {
    if (!c->on || (c->v > 0 ? c->end <= place : c->end >= place)) return;
    double at = coast_at(c, now), v = coast_speed(c, now), way = c->v > 0 ? place - at : at - place;
    c->t0 = now, c->from = at, c->v = v, c->end = place;
    if (way < 1 || fabs(v) <= c->slow * 1.01) { c->end = way < 0 ? at : place, c->v = 0, c->slow = 1; return; } /* already there */
    c->T = way / (fabs(v) - c->slow);
}
/* It could only be shown at `place` (the rest is not here yet): it goes on from there with the speed it had there, and does not leap later. */
static void coast_hold(coast *c, double now, double place) {
    if (!c->on || !c->v) return;
    double share = (place - c->from) / (c->v * c->T);
    if (share < 0) share = 0;
    if (share > 0.999) share = 0.999;
    c->t0 = now + c->T * log(1 - share);
}
#endif
