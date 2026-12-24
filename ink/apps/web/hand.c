/* hand.c: his fingers on what Ink does not move for us: a page of another shape (web.h), and a list, a map or a wide table in the page (GRABS). */
#include "web.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

/* hand.is. The page: x, y is where it should stand now, x0, y0 where it stood when he began. A part of it: x, y is how far his finger has come, x0, y0 how much of that the computer knows */
enum { NOTHING, PAGE_MOVES, PART_MOVES };
enum { PART_MS = 100, SPEED_MS = 90, SPEED_BACK = 150, QUICK = 250, WAY = sizeof ((web *)0)->hand.way / sizeof *((web *)0)->hand.way };

/* ---- what moves ---- */

static int right(const web *w) { return within(w->s.wide - page_glass(w).w, 0, WIDEST); } /* the largest x */
static void page_to(web *w, int x, int y, int end) { w->x = x, page_moves(w, y, end), ink_change(w->a, ink_all(w->a)), w->hand.at = now_ms(); }
static void comes_to_rest(web *w) { w->hand.runs = w->hand.is = 0, page_rests(w), ink_change(w->a, ink_all(w->a)); }
static void part_told(web *w, int goes_on) {
    tell(w, SAY_GRAB, "%u %d %d %d %d %d", w->s.edition, w->hand.from.b.x, w->hand.from.b.y, w->hand.x - w->hand.x0, w->hand.y - w->hand.y0, goes_on);
    w->hand.x0 = w->hand.x, w->hand.y0 = w->hand.y, w->hand.at = now_ms();
}
int hand_stops(web *w) {
    w->hand.caught = w->hand.runs, w->hand.landed = now_ms();
    if (w->hand.runs) comes_to_rest(w);
    return w->hand.caught;
}
double hand_next(const web *w) { /* when hand_step() is due: the page runs, or his finger has gone on since the last picture. 0: not */
    if (w->hand.is == PART_MOVES) return w->hand.x != w->hand.x0 || w->hand.y != w->hand.y0 ? w->hand.at + PART_MS : 0;
    return w->hand.runs || (w->hand.is && (w->hand.x != w->x || w->hand.y != w->y)) ? w->hand.at + STEP : 0;
}
void hand_step(web *w, double now) {
    const double due = hand_next(w);
    if (!due || now < due) return;
    if (w->hand.is == PART_MOVES) { part_told(w, 1); return; }
    if (!w->hand.runs) { page_to(w, w->hand.x, w->hand.y, w->hand.y); return; }
    const int x = (int)coast_at(&w->hand.cx, now), y = (int)coast_at(&w->hand.cy, now), end = (int)w->hand.cy.end;
    page_to(w, x, y, end);
    if (y == end && x == (int)w->hand.cx.end) comes_to_rest(w);
}

/* The speed at the lift, dots per ms, as touch/touch.c reckons it for Ink's own paper: he slows down before he lifts, so the greatest one of the last moment counts, unless he turned round. */
static double speed_to(const web *w, int i, int across) {
    const double end = w->hand.way[i].t;
    const int last = across ? w->hand.way[i].x : w->hand.way[i].y;
    while (i > 0 && w->hand.way[i].t > end - SPEED_MS) i--;
    const double since = fmin(end - w->hand.way[i].t, SPEED_MS);
    return since < 10 ? 0 : (last - (across ? w->hand.way[i].x : w->hand.way[i].y)) / since;
}
static double speed(const web *w, double now, int across, int way) {
    if (w->hand.axis == (across ? 1 : 2) || !w->hand.n) return 0;
    double last = speed_to(w, w->hand.n - 1, across), best = last;
    if (now - w->hand.landed < QUICK) { double v = way / (now - w->hand.landed + 1); if (fabs(v) > fabs(best)) best = v; } /* Ink does not say when a finger was where, and while we paint its news wait for us and come all at once */
    for (int i = w->hand.n - 1; i > 0 && w->hand.way[i].t >= now - SPEED_BACK; i--) { double v = speed_to(w, i, across); if (fabs(v) > fabs(best) && v * last >= 0) best = v; }
    return best;
}

/* ---- a page that goes from screen to screen ---- */

int screen_from(const web *w, int y, int by) { return within((int)lround(w->screens.first + (lround((y - w->screens.first) / w->screens.step) + by) * w->screens.step), 0, page_last(w)); }
static void to_screen(web *w, double now, double v) { /* a swipe goes one further than where it began, a slow finger to the nearest one. On the way it slows down as any page does */
    const int swipes = fabs(v) >= COAST_LEAST, to = swipes ? screen_from(w, w->hand.y0, v < 0 ? 1 : -1) : screen_from(w, w->hand.y, 0);
    const double way = to - w->hand.y, slow = COAST_END / (double)STEP;
    w->hand.cx = (coast){.from = w->hand.x, .end = w->hand.x}, w->hand.cy = (coast){way != 0, now, w->hand.y, copysign(fabs(way) / COAST_T + slow, way), COAST_T, slow, to};
    w->hand.is = NOTHING, w->hand.runs = 1;
}

/* ---- the finger ---- */

int grab_at(const web *w, spot at, int ways) {
    for (int i = w->many_grabs; i-- > 0;) if (w->grabs[i].ways & ways && w->grabs[i].at.where == at.where && box_has(w->grabs[i].at.b, at.b.x, at.b.y)) return i;
    return -1;
}
static void begins(web *w, const wire *m) {
    const int wide = abs(m->at.w), high = abs(m->at.h), flat = w->flags & IS_FLAT && !right(w); /* flat: the page itself takes every finger */
    const spot from = spot_at(w, m->at.x - m->at.w, m->at.y - m->at.h);
    w->hand.is = NOTHING, w->hand.n = 0, w->hand.at = 0;
    if (w->shows != PAGE || w->waits || w->film.full || w->keys == KEYS_ADDRESS) return;
    if (!from.where && w->there && w->s.edition && (flat || grab_at(w, from, wide > high ? 2 : 1) >= 0)) w->hand.is = PART_MOVES, w->hand.from = from, w->hand.x0 = w->hand.y0 = 0;
    else if (!w->laid.h && !flat) w->hand.is = PAGE_MOVES, w->hand.x0 = w->x, w->hand.y0 = w->y, w->hand.axis = high >= 2 * wide ? 1 : wide >= 2 * high ? 2 : 0; /* 1: only up and down, so it does not sway while he reads */
}
void hand_drag(web *w, const wire *m) {
    const double now = now_ms();
    if (m->kind == WIRE_DRAG_BEGIN) begins(w, m);
    if (!w->hand.is) return;
    if (m->kind != WIRE_CANCEL) {                   /* that brings no place */
        if (w->hand.n == WAY) memmove(w->hand.way, w->hand.way + 1, (WAY - 1) * sizeof *w->hand.way), w->hand.n--;
        w->hand.way[w->hand.n].t = now, w->hand.way[w->hand.n].x = m->at.x, w->hand.way[w->hand.n++].y = m->at.y;
        if (w->hand.is == PART_MOVES) w->hand.x = m->at.w, w->hand.y = m->at.h;
        else w->hand.x = within(w->hand.x0 - (w->hand.axis == 1 ? 0 : m->at.w), 0, right(w)), w->hand.y = within(w->hand.y0 - (w->hand.axis == 2 ? 0 : m->at.h), 0, page_last(w));
    }
    hand_step(w, now);
    if (m->kind != WIRE_DRAG_END && m->kind != WIRE_CANCEL) return;
    if (w->hand.is == PART_MOVES) { part_told(w, 0), w->hand.is = NOTHING; return; }
    if (w->screens.step >= 1) { to_screen(w, now, speed(w, now, 0, m->at.h)); return; }
    const int high = ink_all(w->a).h, aside = coast_start(&w->hand.cx, now, w->hand.x, -speed(w, now, 1, m->at.w), STEP, high), along = coast_start(&w->hand.cy, now, w->hand.y, -speed(w, now, 0, m->at.h), STEP, high);
    if (!aside && !along) { page_to(w, w->hand.x, w->hand.y, w->hand.y), comes_to_rest(w); return; }
    coast_limit(&w->hand.cx, now, w->hand.cx.v > 0 ? right(w) : 0), coast_limit(&w->hand.cy, now, w->hand.cy.v > 0 ? page_last(w) : 0);
    w->hand.is = NOTHING, w->hand.runs = 1;
}

/* Two fingers have made the page larger or smaller. Ink shows the dots it has until the sharp ones are here, and those are the answer to this. */
void hand_pinch(web *w, const wire *m) {
    if (w->shows != PAGE || !w->there || !w->s.edition || w->keys || w->waits || w->film.full) { ink_change(w->a, ink_all(w->a)); return; }
    tell(w, SAY_LARGER, "%u %d %d %d %d", w->s.edition, within(m->at.x - m->at.w + w->x, 0, WIDEST), within(m->at.y - m->at.h + w->y, 0, ROW_MOST), within(m->more, 1, 99999), w->x);
    w->hand.runs = w->hand.is = NOTHING, w->pinched = 1, page_waits(w, PINCH);
}
