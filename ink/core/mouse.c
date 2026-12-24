#include <math.h>
#include <string.h>
#include "ink.h"
#define DOTS 1.6        /* dots for one point of the computer. Its own speeding up is in the points already */
enum {
    STAYS = 3000,       /* ms: so long after the last sign of the mouse the arrow is seen */
    SILENT = 5000,      /* the button is down and says nothing any more (it speaks 20 times a second): somebody there has died */
    REST = 200,         /* the wheel has come to rest (it speaks 50 times a second) */
    LOST_CLOCK = 10000, /* no message is so late: it is another clock */
    STEPS = 32,         /* so many steps of a drag an app may hear at once: a page that hears hundreds would be ended (apps_give) */
};

/* ---- where it is ---- */

static box arrow_at(const ink *k, double gx, double gy) { /* on the page as he holds it; gx, gy: dots of the glass */
    int x = k->turned ? (int)gy : (int)gx, y = k->turned ? WIRE_W - 1 - (int)gx : (int)gy;
    return box_cut((box){x - KIT_ARROW_TIP, y - KIT_ARROW_TIP, KIT_ARROW_W, KIT_ARROW_H}, wire_page(k->turned));
}
static void tip(const ink *k, double gx, double gy, int *x, int *y) { *x = k->turned ? (int)gy : (int)gx, *y = k->turned ? WIRE_W - 1 - (int)gx : (int)gy; }
static box is_at(const ink *k) { return k->mouse.shown ? arrow_at(k, k->mouse.sx, k->mouse.sy) : (box){0, 0, 0, 0}; }
static box shall_be_at(const ink *k) { return k->mouse.on ? arrow_at(k, k->mouse.x, k->mouse.y) : (box){0, 0, 0, 0}; }
static int differs(const ink *k) { const mouse *m = &k->mouse; return m->on != m->shown || (m->on && ((int)m->x != m->sx || (int)m->y != m->sy)); }
static int covers(box b, box in) { in = box_cut(in, WHOLE); box c = box_cut(b, in); return c.w == in.w && c.h == in.h; }
static void now_there(ink *k) { mouse *m = &k->mouse; m->shown = m->on, m->sx = (int)m->x, m->sy = (int)m->y; }
int mouse_seen(const ink *k, int *x, int *y) { tip(k, k->mouse.sx, k->mouse.sy, x, y); return k->mouse.shown; }

static void moves(ink *k, double dx, double dy) {
    mouse *m = &k->mouse;
    if (!m->been) m->been = 1, m->x = WIRE_W / 2, m->y = WIRE_H / 2;
    m->x = fmin(fmax(m->x + DOTS * (k->turned ? -dy : dx), 0), WIRE_W - 1);
    m->y = fmin(fmax(m->y + DOTS * (k->turned ? dx : dy), 0), WIRE_H - 1);
}

/* ---- the finger ---- */

int mouse_holds(const ink *k) { return k->touch.f[TOUCH_MOUSE].down; }
double mouse_clock(const ink *k, double now) { return mouse_holds(k) ? fmin(now, k->mouse.heard) : now; }
static void feel(ink *k, int down) { ink_finger(k, &(touch_raw){k->mouse.heard, TOUCH_MOUSE, down, (int)k->mouse.x, (int)k->mouse.y}, 0); }
static int real_finger(const ink *k) { for (int i = 0; i < TOUCH_MOUSE; i++) if (k->touch.f[i].down) return 1; return 0; }

int mouse_waits(ink *k, const gesture *g) {
    mouse *m = &k->mouse;
    if (!mouse_holds(k) || ++m->steps <= STEPS) return 0;
    m->step = *g;
    return m->waits = 1;
}
static void steps_end(ink *k) {
    mouse *m = &k->mouse;
    m->steps = 0;
    if (m->waits) m->waits = 0, ink_gesture(k, &m->step);
}

/* ---- the wheel ---- */

static void wheel_ends(ink *k) {
    mouse *m = &k->mouse;
    roll *r = m->wheel.paper;
    int drags = m->wheel.drags;
    m->wheel.paper = 0, m->wheel.drags = m->waits = 0, m->wheel.part = 0;
    if (r) roll_lift(r, ink_now(k), 0);
    if (drags) m->wheel.at.what = DRAG_END, ink_gesture(k, &m->wheel.at);
}
/* It moves what a finger would move there: the paper of the sheet or of the page. What scrolls itself hears a drag; but where a finger draws, up and down is no scrolling. */
static void wheel(ink *k, int points, double now) {
    mouse *m = &k->mouse;
    app *a = k->front >= 0 && k->apps[k->front].state == OPEN ? &k->apps[k->front] : 0;
    roll *paper = 0;
    int x, y, drags = 0, dots;
    tip(k, m->x, m->y, &x, &y);
    if (k->sheet) paper = k->sheet->rolls && box_has(k->sheet_at, x - view_aside(k), y) ? k->sheet->rolls(k->sheet->me) : 0;
    else if (a && !k->cards && !(typing_there(k) && y >= wire_keys_top(k->turned))) {
        if (ink_rolls(a, x, y)) paper = &a->paper;
        else drags = !(a->can & WIRE_PEN);
    }
    if (paper != m->wheel.paper || drags != m->wheel.drags) {
        wheel_ends(k), m->wheel.paper = paper, m->wheel.drags = drags;
        if (paper) roll_landed(paper, now);
        if (paper && !k->sheet) apps_settle(k, k->front);
        m->wheel.at = (gesture){.what = DRAG_BEGIN, .x0 = x, .y0 = y, .x = x, .y = y, .scale = 1};
    }
    m->wheel.part += points * DOTS, dots = (int)m->wheel.part, m->wheel.part -= dots, m->wheel.until = now + REST;
    if (paper) roll_by(paper, dots);
    if (!drags || !dots) return;
    m->wheel.at.y -= dots, m->wheel.at.ms = now;
    if (m->wheel.at.what == DRAG) { m->step = m->wheel.at, m->waits = 1; return; } /* told once in a turn */
    ink_gesture(k, &m->wheel.at), m->wheel.at.what = DRAG;
}

/* ---- what comes ---- */

void mouse_yields(ink *k) {
    wheel_ends(k), k->mouse.waits = 0;
    if (mouse_holds(k)) k->mouse.heard = ink_now(k), feel(k, -1);
}
void mouse_gone(ink *k) { mouse_yields(k), k->mouse.on = 0, k->mouse.behind = 0; }
void mouse_hears(ink *k, const uint8_t *d, int n) {
    mouse *m = &k->mouse;
    double now = ink_now(k);
    if (n < MOUSE_BYTES || k->old || k->night) return;
    double sent = get32(d);
    int button = d[4], dx = (int16_t)get16(d + 5), dy = (int16_t)get16(d + 7), turns = (int16_t)get16(d + 9);
    if (button >= MOUSE_LEFT) { mouse_gone(k); return; }
    /* The way that took the least time is the true one: what comes later than that was held up. After a pause it is measured anew, for no two clocks go alike. */
    if (!m->behind || now - sent < m->behind || now - sent > m->behind + LOST_CLOCK || (now - m->last > STAYS && !mouse_holds(k))) m->behind = now - sent;
    m->heard = sent + m->behind + (mouse_holds(k) ? m->shift : 0), m->last = now;
    if (dx || dy) moves(k, dx, dy);
    if (dx || dy || button) moves(k, 0, 0), m->on = 1;
    if (mouse_holds(k)) {
        if (button == MOUSE_PRESS) mouse_yields(k), m->heard = sent + m->behind; /* its lift got lost */
        else if (dx || dy) feel(k, 1);
        else if (button == MOUSE_HOLDS) ink_finger(k, 0, m->heard);
        if (button == MOUSE_UP) feel(k, 0), m->waits = 0; /* the end of a drag says where it is */
    }
    if (button == MOUSE_PRESS && !real_finger(k)) wheel_ends(k), m->shift = fmax(k->touch.now - m->heard, 0), m->heard += m->shift, feel(k, 1);
    if (turns && !mouse_holds(k) && !real_finger(k)) moves(k, 0, 0), wheel(k, turns, now);
}

/* ---- the arrow ---- */

void mouse_lay(ink *k, box b) {
    mouse *m = &k->mouse;
    box is = is_at(k), shall = shall_be_at(k);
    if (!m->shown && !m->on) return;
    if (differs(k) && covers(b, is) && covers(b, shall)) now_there(k); /* this picture takes it along */
    if (!m->shown) return;
    paper p = ink_paper(k, k->screen);
    int x, y;
    is = is_at(k), mouse_seen(k, &x, &y);
    for (int i = 0; i < is.h; i++) memcpy(m->under + i * is.w, p.px + (long)(is.y + i) * p.stride + is.x, (size_t)is.w);
    kit_arrow(&p, x, y);
}
void mouse_take(ink *k) {
    paper p = ink_paper(k, k->screen);
    box is = is_at(k);
    for (int i = 0; i < is.h; i++) memcpy(p.px + (long)(is.y + i) * p.stride + is.x, k->mouse.under + i * is.w, (size_t)is.w);
}
/* One picture at a time: the next one when the last stands still, with the place where the mouse is then. So nothing waits in the display, whatever it can do. */
void mouse_turn(ink *k, double now) {
    mouse *m = &k->mouse;
    steps_end(k);
    if (mouse_holds(k) && now - m->last > SILENT) mouse_yields(k);
    if ((m->wheel.paper || m->wheel.drags) && now >= m->wheel.until) wheel_ends(k);
    if (m->on && !mouse_holds(k) && now - m->last >= STAYS) m->on = 0;
    if (!differs(k)) return;
    box is = is_at(k), shall = shall_be_at(k), both = box_join(is, shall);
    int one = !box_empty(box_cut(is, shall));
    if ((m->next = one ? view_stands(k, both) : fmax(view_stands(k, is), view_stands(k, shall))) > 0) return;
    now_there(k);
    if (one) view_again(k, both); else view_again(k, is), view_again(k, shall);
}
double mouse_next(const ink *k) {
    const mouse *m = &k->mouse;
    double t = differs(k) ? m->next : 1e18;
    if (m->on) t = fmin(t, m->last + (mouse_holds(k) ? SILENT + 1 : STAYS));
    if (m->wheel.paper || m->wheel.drags) t = fmin(t, m->wheel.until);
    return t;
}
