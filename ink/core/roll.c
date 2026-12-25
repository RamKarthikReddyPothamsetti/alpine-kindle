#include "roll.h"
#include "../app/wire.h" /* wire_ring() */
#include <stdlib.h>

enum { RUN_T = 900, STAYS_MS = 400 }; /* roll_run() slows down as a coast does, but takes longer: three screens' worth of steps he can follow. So long a finger can hold a paper with two ends half way */
enum { HOLD_MS = 15 }; /* so often it looks whether the rows it waits for are there */
static int least(int a, int b) { return a < b ? a : b; }
static int most(int a, int b) { return a > b ? a : b; }
static double inside(double v, double lo, double hi) { return v < lo ? lo : v > hi ? hi : v; }
static int ring(const roll *r) { return wire_ring(wire_lies(r->window)); }
static int last_top(const roll *r) { return most(r->rows - r->window.h, 0); }
static int bottom(const roll *r, int top) { return least(top + r->window.h, r->rows); } /* a short paper ends inside the window */
static int target(const roll *r) { return (int)lround(inside(r->at, 0, last_top(r))); }
/* Rows of it that he would see are missing, and the app does not have them either. */
static int dry(const roll *r, int top) { return (r->dry_down && bottom(r, top) > r->hi) || (r->dry_up && top < r->lo); }
static int have(const roll *r, int top) { return r->lo <= top && r->hi >= bottom(r, top); }
/* Rows of this window that look different now, and are not painted yet. */
static int old(const roll *r, int top) { return most(most(r->old_lo, r->lo), top) < least(least(r->old_hi, r->hi), bottom(r, top)); }
/* The app is painting over rows he sees: they must not be looked at now. */
static int blocked(const roll *r, int top) { return r->ask_id && r->ask_lo < r->hi && r->ask_hi > r->lo && r->ask_lo < bottom(r, top) && r->ask_hi > top; }

/* A finger that holds the paper keeps it, whatever the app says meanwhile: it goes on from the new place. */
void roll_paper(roll *r, box window, int rows, int place, int all_new) {
    const double finger = r->anchor - r->at; /* where it is on the glass */
    if (window.h != r->window.h || window.y != r->window.y) all_new = 1;
    if (wire_lies(window) != wire_lies(r->window)) all_new = 1, coast_stop(&r->run), r->finger = r->hand = 0, r->carry = 0; /* the page was turned: what moved the old one means nothing here */
    r->window = window, r->rows = most(rows, 0);
    if (all_new) r->lo = r->hi = r->old_lo = r->old_hi = r->ask_id = r->seen = 0, r->dry_up = r->dry_down = 0, r->none = 0, r->stuck = 0;
    r->hi = least(r->hi, r->rows), r->lo = least(r->lo, r->hi);
    if (place >= 0) r->at = place, coast_stop(&r->run);
    r->at = inside(r->at, 0, last_top(r));
    if (place >= 0) r->anchor = r->at + finger;
    if (!r->seen) r->top = target(r);
    if (r->run.on) coast_limit(&r->run, r->next, r->run.v > 0 ? last_top(r) : 0);
}
/* Rows he sees are painted anew where they are. Of the others the ring just lets go: they come again when they are needed. */
void roll_stale(roll *r, int from, int to) {
    r->none = 0;
    int t = target(r), lo = most(least(r->top, t), r->lo), hi = least(most(bottom(r, r->top), bottom(r, t)), r->hi);
    if (to > r->hi) r->dry_down = 0; /* they may have come */
    if (from < r->lo) r->dry_up = 0;
    from = most(from, r->lo), to = least(to, r->hi);
    if (from >= to) return;
    if (from >= hi) { r->hi = from, r->dry_down = 0; return; }
    if (to <= lo) { r->lo = to, r->dry_up = 0; return; }
    if (to > hi) to = r->hi = hi, r->dry_down = 0;
    if (from < lo) from = r->lo = lo, r->dry_up = 0;
    if (r->old_lo >= r->old_hi) r->old_lo = from, r->old_hi = to;
    else r->old_lo = least(r->old_lo, from), r->old_hi = most(r->old_hi, to);
}

static int asking(roll *r, int from, int to, int upward, int *a, int *b) {
    const int lo = r->lo, hi = r->hi, all = ring(r);
    if (upward) from = most(from, (to - 1) / all * all); /* a strip never goes round the ring's end */
    else to = least(to, (from / all + 1) * all);
    if (to > r->hi) r->lo = most(r->lo, to - all), r->hi = most(r->hi, r->lo); /* these rows of the ring are given up now, before the app paints there */
    if (from < r->lo) r->hi = least(r->hi, from + all), r->lo = least(r->lo, r->hi);
    r->dry_up &= r->lo == lo, r->dry_down &= r->hi == hi;
    *a = r->ask_lo = from, *b = r->ask_hi = to;
    return r->ask_id = ++r->ids;
}
int roll_ask(roll *r, int *a, int *b) {
    int t = target(r), end = bottom(r, t), h = r->window.h;
    if (r->ask_id || !r->rows || h <= 0 || (r->none && r->lo >= r->hi && r->lo != t)) return 0;
    if ((r->lo >= r->hi && r->lo != t) || t > r->hi || end < r->lo) r->lo = r->hi = t, r->old_lo = r->old_hi = r->dry_up = r->dry_down = 0; /* a leap: nothing of what is there helps */
    if (r->hi < end && !r->dry_down) return asking(r, r->hi, end, 0, a, b);
    if (r->lo > t && !r->dry_up) return asking(r, t, r->lo, 1, a, b);
    r->old_lo = most(r->old_lo, r->lo), r->old_hi = least(r->old_hi, r->hi);
    if (r->old_lo < r->old_hi) {
        int id = asking(r, r->old_lo, r->old_hi, 0, a, b);
        r->old_lo = *b;
        return id;
    }
    int down = least(t + h + (r->way >= 0 ? h * 5 / 4 : h / 2), r->rows), up = most(t - (r->way < 0 ? h * 5 / 4 : h / 2), 0);
    for (int i = 0; i < 2; i++) {
        if ((r->way < 0) == i && r->hi < down && !r->dry_down) return asking(r, r->hi, least(r->hi + ROLL_STRIP, down), 0, a, b);
        if ((r->way < 0) != i && r->lo > up && !r->dry_up) return asking(r, most(r->lo - ROLL_STRIP, up), r->lo, 1, a, b);
    }
    return 0;
}
int roll_filled(roll *r, int id) {
    if (!id || id != r->ask_id) return 0; /* a strip of a paper that is no more */
    int from = r->ask_lo, to = least(r->ask_hi, r->rows);
    r->ask_id = 0;
    if (to <= from) return 1;
    if (from == r->hi) r->hi = to;
    else if (to == r->lo) r->lo = from;
    if (from < r->lo || to > r->hi) return 1;
    if (r->new_lo >= r->new_hi) r->new_lo = from, r->new_hi = to;
    else r->new_lo = least(r->new_lo, from), r->new_hi = most(r->new_hi, to);
    return 1;
}
void roll_part(roll *r, int id, int from, int to) {
    if (!id || id != r->ask_id) return;
    const int lo = r->ask_lo, hi = r->ask_hi, again = lo < r->hi && hi > r->lo;
    from = most(from, lo), to = least(to, hi);
    if (to <= from) from = to = hi;
    r->none = r->lo >= r->hi && from >= to;
    const int first = r->lo >= r->hi && lo == r->hi && from < to; /* the first rows of a window: not those above it while there are none in it */
    if (from == lo && to == hi) { roll_filled(r, id); return; }
    if (again) { /* he had them, and the app has painted over them: what is left ends at the first one that is missing */
        const int gone = from > lo ? lo : to;
        if (gone > r->top) r->hi = least(r->hi, gone), r->dry_down = 1;
        else r->lo = least(from > lo ? from : hi, r->hi), r->dry_up = 1;
    }
    else if (first) r->lo = r->hi = from, r->dry_up = from > lo, r->dry_down = to < hi;
    else if (lo == r->hi) r->dry_down = 1;
    else r->dry_up = 1;
    r->ask_lo = from, r->ask_hi = to, roll_filled(r, id);
}
int roll_has(const roll *r, int row) { return row >= r->lo && row < r->hi && !(r->ask_id && row >= r->ask_lo && row < r->ask_hi); }
int roll_ready(const roll *r) { return !r->rows || (have(r, target(r)) && !blocked(r, target(r))); }

int roll_landed(roll *r, double now) {
    int went = r->run.on;
    r->carry = went ? coast_speed(&r->run, now) : 0, r->landed = now;
    coast_stop(&r->run);
    r->at = went ? r->top : r->at;
    return went;
}
void roll_drag(roll *r, int y, int begins) {
    if (begins) coast_stop(&r->run), r->anchor = r->at + y, r->finger = r->hand = 1;
    if (!r->finger) return;
    double at = inside(r->anchor - y, 0, last_top(r));
    if (at != r->at) r->way = at > r->at ? 1 : -1;
    r->at = at;
}
void roll_run(roll *r, double now, int place, double v) {
    const double to = inside(place, 0, last_top(r)), way = to - r->at, far = fabs(way), slow = (double)COAST_END / ROLL_MS;
    coast_stop(&r->run), r->finger = 0;
    if (far < 1) { r->at = to; return; }
    double fast = way * v > 0 ? fmin(fabs(v), COAST_SCREENS * r->window.h / 1000.) : 0, T = RUN_T;
    if (fast > far / T + slow) T = far / (fast - slow); /* his finger was quicker */
    else fast = far / T + slow;
    r->run = (coast){1, now, r->at, copysign(fast, way), T, slow, to}, r->way = way > 0 ? 1 : -1, r->hand = 1;
}
static int between(const roll *r) { return r->ends && r->at > 0 && r->at < last_top(r); }
static void to_an_end(roll *r, double now, double v) { roll_run(r, now, (fabs(v) > COAST_LEAST ? v > 0 : r->at > last_top(r) / 2.) ? last_top(r) : 0, v); }
void roll_lift(roll *r, double now, double v) {
    if (!r->finger) return;
    r->finger = 0;
    if (r->ends) { to_an_end(r, now, v); return; }
    if (r->carry * v > 0 && now - r->landed < ROLL_CARRY) v += r->carry;
    if (!coast_start(&r->run, now, r->at, v, ROLL_MS, r->window.h)) return;
    r->way = v > 0 ? 1 : -1;
    coast_limit(&r->run, now, v > 0 ? last_top(r) : 0);
}
void roll_by(roll *r, int dots) { coast_stop(&r->run), r->anchor = r->at, r->finger = r->hand = 1, roll_drag(r, -dots, 0); }
void roll_to(roll *r, int place) { coast_stop(&r->run), r->finger = r->hand = 0, r->at = inside(place, 0, last_top(r)); }

/* The place nearest to where it should stand that can be shown with the rows there are; -1: none. */
static int reach(const roll *r) {
    int can = (int)inside(target(r), r->lo, most(r->hi - r->window.h, r->lo));
    return have(r, can) ? can : -1;
}
static double patience(const roll *r) { return r->finger ? ROLL_PAINTS : ROLL_WAITS; }
/* Where it goes now. Rows are missing there: as far as there are some, never back; and when it has waited long enough, there all the same. */
static int goes(roll *r, double now) {
    int to = target(r), can = reach(r);
    if (can == to || (!r->seen && can >= 0)) { r->stuck = 0; return can; }
    if (!r->seen && !r->stuck && !dry(r, to)) return -1; /* a new page that the app is painting: he sees the old one until it is there */
    if (r->seen && to == r->top) return to;
    if (!r->stuck) r->stuck = now;
    if (now - r->stuck >= patience(r) || (r->finger && !r->ask_id && dry(r, to))) return to;
    if (!r->seen) return -1; /* its rows come from elsewhere, and late: no longer than this, since his fingers mean the new page already */
    return can >= 0 && (to > r->top ? can > r->top : can < r->top) ? can : r->top;
}
/* It must not go there yet. A place it was sent to is shown when it is as it shall be; a finger never waits for that. */
static int waits(const roll *r, int can) { return can < 0 || blocked(r, can) || (can != r->top && !r->finger && !r->run.on && old(r, can)); }
int roll_step(roll *r, double now, int *from, int *to) {
    if (between(r) && r->seen && !r->run.on && !r->finger && now >= r->landed + STAYS_MS) roll_run(r, now, r->way > 0 ? last_top(r) : 0, 0); /* on, the way it went */
    if (r->run.on) {
        double at = coast_at(&r->run, now);
        if (at == r->run.end) coast_stop(&r->run);
        r->at = inside(at, 0, last_top(r));
    }
    int can = goes(r, now);
    if (r->run.on && can >= 0 && can != target(r)) coast_hold(&r->run, now, can), r->at = can; /* it waits here for rows, and goes on with the speed it has now */
    if (r->run.on && can == r->top) r->next = fmax(r->next, now + HOLD_MS); /* nothing new to show yet: it need not look all the time */
    if (r->run.on && r->ends && r->seen && can >= 0) { /* he shall see the whole way: no step is longer than a sixth of the window, however late it comes, and the first one waits until there are rows for it */
        const int step = r->window.h / 6, far = can - r->top;
        const int first = r->top == 0 || r->top == last_top(r);
        if ((abs(far) < step && can != target(r) && r->ask_id) || (first && abs(far) < step / 2)) { r->next = fmax(r->next, now + HOLD_MS); return ROLL_STILL; }
        if (abs(far) > step) can = r->top + (far > 0 ? step : -step), coast_hold(&r->run, now, can), r->at = can;
    }
    if (waits(r, can)) return ROLL_STILL;
    if (!r->seen || (can != r->top && now >= r->next)) {
        r->next = now + (r->ends && !r->seen ? 0 : ROLL_MS); /* he sees these rows already, on the page under it: it may move at once */
        r->top = can, r->seen = 1, r->new_lo = r->new_hi = r->none = 0;
        return ROLL_MOVED;
    }
    if (blocked(r, r->top) || (r->new_lo < r->new_hi && now < r->next)) return ROLL_STILL; /* rows that come between two steps go with the next one: a refresh of their own would keep it waiting */
    *from = most(most(r->new_lo, r->lo), r->top), *to = least(least(r->new_hi, r->hi), bottom(r, r->top));
    r->new_lo = r->new_hi = 0;
    return *from < *to ? ROLL_ROWS : ROLL_STILL;
}
int roll_end(const roll *r) { return r->run.on ? (int)lround(inside(r->run.end, 0, last_top(r))) : target(r); }
int roll_rests(const roll *r) { return !between(r) && !r->run.on && !r->finger && r->top == target(r); }
double roll_next(const roll *r) {
    if (!r->window.h) return 1e18;
    int to = target(r), can = reach(r);
    if (between(r) && r->seen && !r->run.on && !r->finger) return fmax(r->next, r->landed + STAYS_MS);
    if (r->seen && r->new_lo < r->new_hi && !waits(r, can) && !blocked(r, r->top)) return r->next;
    if (r->run.on || (!waits(r, can) && (!r->seen || (can != r->top && can == to)))) return r->next;
    return can != to && (r->seen ? to != r->top : r->stuck > 0) ? fmax(r->next, r->stuck ? r->stuck + patience(r) : 0) : 1e18;
}
