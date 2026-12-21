/* list.h: a part of the page that scrolls with the finger (SPEC.md section 0, no. 11). Include it after ui.h and gest.h and set
 * want_moves = 1. The app fills in the first lines of `list`, draws the page with list_draw(), and waits with list_wait() in
 * place of input_wait(). A drag is list_wait()'s own business: the app sees the EV_MOVE that starts it (so that it lets go of
 * what it had pressed or armed), and at the lift a tap on nothing (-1000), as after a screenshot. */
#ifndef LIST_H
#define LIST_H
#include <time.h>
#include "coast.h"

#ifndef LIST_INPUT
#define LIST_INPUT input_wait  /* an app with a wait of its own names it before the include */
#endif
#define LIST_A2_MS panel_ms(1) /* one fast refresh takes this long: no sense in asking for more */
#define LIST_PAD 24        /* px below the last row */

typedef struct {
    int top, bottom;                           /* the rows of the screen it has: top..bottom - 1 */
    int n, row_h;                              /* how many rows, and the height of each */
    void (*draw)(void *what, int i, int y);    /* draws row i, its upper edge at y */
    void *what;
    int off;                                   /* px of it that are above its upper edge */
    /* the finger */
    int on, dragging, x0, y0, off0, pending;   /* it landed in here / it scrolls / from where / asked for, not yet shown */
    int y_was; double t_was, t_down, speed;    /* the last place, when it landed, and px per ms */
    double next;                               /* when the next refresh may start */
    coast run; int stopped; double carry;      /* after the lift it goes on by itself; this finger has stopped it, at this speed */
} list;

static double list_now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}
static int list_max(const list *l) {
    int max = l->n * l->row_h + LIST_PAD - (l->bottom - l->top);
    return l->n * l->row_h <= l->bottom - l->top || max < 0 ? 0 : max;
}
static void list_to(list *l, int off) {
    int max = list_max(l);
    l->off = off < 0 ? 0 : off > max ? max : off;
}
/* The row at this height, -1 if there is none. And where a row is. */
static int list_at(const list *l, int y) {
    if (y < l->top || y >= l->bottom) return -1;
    int i = (y - l->top + l->off) / l->row_h;
    return i < l->n ? i : -1;
}
static int list_row(const list *l, int i) { return l->top + i * l->row_h - l->off; }

/* The part of r that its area shows: for the inverted look of a control in a row that is cut off. */
static rect list_clip(const list *l, rect r) {
    int b = r.y + r.h;
    if (r.y < l->top) r.y = l->top;
    r.h = (b > l->bottom ? l->bottom : b) - r.y;
    return r;
}

/* Draws its part of the page, without a refresh. Rows that stick out above or below are cut off there. */
static void list_draw(list *l) {
    list_to(l, l->off); /* there may be fewer rows than before */
    int h = l->bottom - l->top, over = l->row_h < l->top ? l->row_h : l->top, under = H - l->bottom < l->row_h ? H - l->bottom : l->row_h;
    snapshot above = snap(0, l->top - over, W, over), below = {0};
    if (under > 0) below = snap(0, l->bottom, W, under);
    fill(0, l->top, W, h, WHITE);
    for (int i = l->off / l->row_h; i < l->n && list_row(l, i) < l->bottom; i++) l->draw(l->what, i, list_row(l, i));
    if (list_max(l)) { /* where he is */
        int all = l->n * l->row_h + LIST_PAD, bar = (int)((long long)h * h / all);
        if (bar < 60) bar = 60;
        fill(W - 18, l->top + (int)((long long)(h - bar) * l->off / list_max(l)), 6, bar, BLACK);
    }
    unsnap(&above);
    if (below.px) unsnap(&below);
}
static void list_show(list *l, int wf) {
    l->pending = 0;
    list_draw(l);
    refresh(0, l->top, W, l->bottom - l->top, wf, 0, 0);
    l->next = list_now() + LIST_A2_MS;
}

/* The Mac's wheel (apps/SPEC-mackeys.md 3.3): the dots wait here until list_wait() takes them. */
static list *list_wheel_l;
static int list_wheel_dy;
static void list_wheel_in(int dy, int x, int y) {
    (void)x;
    if (list_wheel_l && y >= list_wheel_l->top && y < list_wheel_l->bottom) list_wheel_dy += dy, ink_push(EV_MOVE, -99999, -99999, -99999, -99999); /* wakes input_wait() */
}

/* As input_wait(timeout), and scrolls. */
static event list_wait_in(list *l, int timeout) {
    double end = list_now() + timeout;
    list_wheel_l = l, ink_wheel = list_wheel_in;
    for (;;) {
        double now = list_now();
        if (list_wheel_dy && !l->on) {
            int was = l->off;
            coast_stop(&l->run), list_to(l, l->off + list_wheel_dy), list_wheel_dy = 0;
            if (l->off != was) l->pending = 1;
        }
        if (l->run.on && now >= l->next) {
            int was = l->off, last = coast_at(&l->run, now) == l->run.end;
            list_to(l, (int)lround(coast_at(&l->run, now)));
            if (last) { coast_stop(&l->run), list_show(l, WF_GL16); return (event){EV_TAP, -1000, -1000, -1000, -1000}; }
            if (l->off != was) l->pending = 1;
            else l->next = now + 15;
        }
        if (l->pending && now >= l->next) list_show(l, WF_A2), now = list_now();
        int ms = timeout < 0 ? -1 : end > now ? (int)(end - now) + 1 : 0;
        if ((l->pending || l->run.on) && (ms < 0 || l->next - now < ms)) ms = l->next > now ? (int)(l->next - now) + 1 : 0;
        event e = LIST_INPUT(ms);
        if (e.type == EV_MOVE && e.x == -99999) e.type = EV_NONE; /* the wheel's wake-up */
        now = list_now();
        if (e.type == EV_NONE) {
            if (timeout >= 0 && now >= end) return e;
            continue;
        }
        if (e.type == EV_DOWN) {
            l->on = e.y >= l->top && e.y < l->bottom && list_max(l) > 0, l->dragging = 0;
            l->x0 = e.x, l->y0 = l->y_was = e.y, l->off0 = l->off, l->t_was = l->t_down = now, l->speed = 0;
            l->stopped = l->run.on, l->carry = coast_speed(&l->run, now), coast_stop(&l->run); /* a touch stops it, and presses nothing */
            if (l->stopped && !l->on) list_show(l, WF_GL16), l->stopped = 0;
            if (l->stopped) continue;
            return e;
        }
        if (e.type == EV_MOVE && l->on) {
            int dy = e.y - l->y0, starts = !l->dragging && abs(dy) >= GEST_DEAD && abs(dy) > abs(e.x - l->x0);
            if (starts) l->dragging = 1, press_forget(); /* the rows are all drawn again */
            if (now > l->t_was + 5) l->speed = 0.5 * l->speed + 0.5 * (e.y - l->y_was) / (now - l->t_was), l->y_was = e.y, l->t_was = now;
            if (l->dragging) {
                int was = l->off;
                list_to(l, l->off0 - dy);
                if (l->off != was) l->pending = 1;
            }
            if ((starts || !l->dragging) && !l->stopped) return e;
            continue;
        }
        if (e.type == EV_TAP && l->on && !l->dragging && e.ux != -1000 && abs(e.uy - e.y) >= GEST_DEAD && abs(e.uy - e.y) > abs(e.ux - e.x)) {
            l->dragging = 1, press_forget(); /* so quick that its way is seen only now */
            if (now > l->t_was) l->speed = (e.uy - e.y) / (now - l->t_was), l->t_was = now;
        }
        if (e.type == EV_TAP && (l->dragging || l->stopped)) {
            int went = l->dragging;
            l->on = l->dragging = l->stopped = 0;
            if (went && e.ux != -1000) { /* else a screenshot began, or it only stopped: it stays where it is */
#ifdef INK_SWING_BACK
                double v = -ink_swing; /* the shell measures it: his finger has nearly stopped when it lifts (inkshell.h) */
#else
                double v = now - l->t_was < 100 ? -l->speed : 0;
#endif
                if (l->carry * v > 0 && now - l->t_down < 300) v += l->carry; /* quick swipes one after the other go faster */
                list_to(l, l->off0 - (e.uy - l->y0));
                if (coast_start(&l->run, now, l->off, v, LIST_A2_MS, l->bottom - l->top)) {
                    coast_limit(&l->run, now, v > 0 ? list_max(l) : 0);
                    l->pending = 1;
                    continue;
                }
            }
            list_show(l, WF_GL16); /* the greys, and a cleaner picture */
            return (event){EV_TAP, -1000, -1000, -1000, -1000};
        }
        if (e.type != EV_MOVE) l->on = l->dragging = 0, coast_stop(&l->run); /* a tap, or the power button */
        return e;
    }
}

static event list_wait(list *l, int timeout) {
    list_wheel_l = l, ink_wheel = list_wheel_in;
    event e = list_wait_in(l, timeout);
    list_wheel_l = 0, ink_wheel = 0, list_wheel_dy = 0;
    return e;
}
#endif
