/* touch.c: see touch.h. Rules with a number were measured with his fingers on this panel (18 to 21 Dec 2026) unless "chosen" stands beside them. */
#include "touch.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { FREE, WAIT, HELD, DRAGS, EDGE, PAIR, AGAIN, KEYS, DEAD };  /* whose finger it is. WAIT: the app's, unless the system takes it. DEAD: nobody's until it lifts */
enum { E_NONE, E_TOP, E_LEFT, E_RIGHT, E_BOTTOM };
enum { A_FREE, A_TALL, A_ACROSS }; /* any way, up and down, sideways */

/* The panel joins two quick taps into one touch without a lift: the place jumps 51 dots and more within one report, after a rest of at least 68 ms;
 * his swipes set out after 49 ms at most. After the jump a second tap rests (1 to 8 dots, once 46 % of the jump), a swipe goes on (65 % and more). */
enum { HOP = 48, HOP_FILM = 24, HOP_STILL = 10, HOP_REST = 60, CALM = 16, HOP_GOES = 24, HOP_GOES_PC = 55 };
/* The speed: the last 90 ms; he slows down before he lifts (0.02 to 0.2 dots per ms), the screen is 160 ms behind the finger, so the greatest
 * speed of the last 150 ms counts, unless he turned round. */
enum { SPEED_MS = 90, SPEED_BACK = 150 };
enum { PAIR_LATE = 150 };  /* chosen: a finger already dragging for longer is not joined by a second one (a palm), except for a pinch */
enum { EDGE_SLACK = 72 };  /* chosen: so far a slanting start at the left or right edge may still become Back */
enum { ARC = 140 };        /* chosen: so far sideways may a thumb go at the top edge before it turns down */
enum { AXIS = 48, AXIS_GIVE_UP = 160 }; /* chosen: from the bottom, up or sideways is told apart after 4 mm; slanting for 14 mm is neither */
enum { PINCH_NEAR = 120, PINCH_REST = 24 };

touch_rules touch_usual(void) {
    touch_rules r = {.w = 1072, .h = 1448, .drags = DRAG_UP_DOWN};
    r.on = TOUCH_ON(HOLD) | TOUCH_ON(BACK) | TOUCH_ON(HOME) | TOUCH_ON(SWITCHER) | TOUCH_ON(APP_BEFORE) | TOUCH_ON(APP_AFTER) | TOUCH_ON(PANEL) | TOUCH_ON(GLANCE)
         | TOUCH_ON(SEND) | TOUCH_ON(SHOT) | TOUCH_ON(CLEAN);
    r.dead = 24;        /* 2 mm: moved less = a tap */
    r.edge = 120;       /* Back and Forward begin this near to their edge (his pick, 10 mm) */
    r.top = 120;        /* the sheets are pulled from here ... */
    r.pull = 60;        /* ... by so much, whatever the slant: a thumb pulls in an arc. It was 100 and 120, which felt slow */
    r.tip = 40;         /* a tap this near to the top edge is TOP, if that is on (chosen: the rows of the old bar) */
    r.bottom = 68;      /* without a keyboard: the last rows, for Home, open apps, last app */
    r.low = 10;         /* so far below the keys a finger is still the keyboard's: the last gap. His lowest thumb: 33 below the middle of a key, a key has 42 */
    r.nav = 180;        /* a sideways swipe, at least twice as wide as high */
    r.home = 120;       /* Home: so far up */
    r.switcher = 160;   /* chosen: open apps need a little more, a short Home that hesitates stays a Home */
    r.two = 60;         /* two fingers up or down: each so far (of his three real swipes one finger came only 94) */
    r.two_side = 100;   /* two fingers sideways */
    r.pinch = 40;       /* both move, against each other: the distance changed by so much */
    r.pinch_one = 110;  /* one rests or both go the same way: by so much, and more than they went together */
    r.press = 45;       /* DOWN waits so long, so that a swipe or a pair does not press what it begins on */
    r.together = 80;    /* the second finger of a pair landed up to 75 ms later: nothing that moves acts before */
    r.again = 320;      /* from a lift to the second tap */
    r.joined = 200;     /* two joined taps on one place: 226 to 295 ms long, single ones 68 to 172 */
    r.hold = 450;
    r.rest = 350;       /* chosen: up, and still for so long = open apps */
    r.settle = 100;     /* the panel shows two of his three fingers: the third lands when one has gone */
    r.lost = 5000;      /* chosen: a finger without a report for so long, when another one lands, is a lift that got lost */
    return r;
}

/* ---- small tools ---- */
static int most(int a, int b) { return a > b ? a : b; }
static int on(const touch *t, int what) { return (t->r.on & TOUCH_ON(what)) != 0; }
static int wide(const touch *t) { return t->r.side ? t->r.h : t->r.w; }
static int high(const touch *t) { return t->r.side ? t->r.w : t->r.h; }
static int strip(const touch *t) { return t->r.keys.y + t->r.keys.h + t->r.low; } /* the first free row under the keys */
static touch_finger *lead(touch *t) { return t->lead < 0 ? 0 : &t->f[t->lead]; }
static int sheet_of(const touch *t, const touch_finger *f) { return f->x0 * 3 >= 2 * wide(t) || !on(t, GLANCE) ? PANEL : GLANCE; } /* without a Glance the whole top edge is the panel's */
static int box_at(const touch *t, int x, int y) { return box_has(t->r.twice[0], x, y) ? 1 : box_has(t->r.twice[1], x, y) ? 2 : 0; }

static int is_mouse(const touch *t, const touch_finger *f) { return f == &t->f[TOUCH_MOUSE]; }

static void put(touch *t, gesture g) {
    if (t->no < 8) t->out[t->no++] = g;
    else t->missed++;
}
static double speed_to(const touch *t, int i, double end, int across) {
    int last = i;
    while (i > 0 && t->way[i].t > end - SPEED_MS) i--;
    double from = t->way[i].t > end - SPEED_MS ? t->way[i].t : end - SPEED_MS;
    return end - from < 10 ? 0 : (across ? t->way[last].x - t->way[i].x : t->way[last].y - t->way[i].y) / (end - from);
}
static double speed_at(const touch *t, double end, int across) {
    if (!t->ways) return 0;
    double now = speed_to(t, t->ways - 1, end, across), best = now;
    for (int i = t->ways - 1; i > 0 && t->way[i].t >= end - SPEED_BACK; i--) {
        double v = speed_to(t, i, t->way[i].t, across);
        if (fabs(v) > fabs(best) && v * now >= 0) best = v;
    }
    return best;
}
static void say(touch *t, const touch_finger *f, int what, double ms) {
    gesture g = {what, ms, f->x0, f->y0, f->x, f->y, 0, 0, 1};
    int moves = what >= DRAG_BEGIN && what <= GLANCE;
    if (moves && t->ways) {
        g.vx = (float)(what == DRAG_END ? speed_at(t, ms, 1) : speed_to(t, t->ways - 1, ms, 1));
        g.vy = (float)(what == DRAG_END ? speed_at(t, ms, 0) : speed_to(t, t->ways - 1, ms, 0));
    }
    if (f->mode == DRAGS && f->axis == A_TALL) g.x = g.x0, g.vx = 0;
    if (f->mode == DRAGS && f->axis == A_ACROSS) g.y = g.y0, g.vy = 0;
    put(t, g);
}
static void tell(touch *t, touch_finger *f, double ms) { if (!f->told) f->told = 1, say(t, f, DOWN, ms); }
/* The app has heard of this finger and shall forget it. */
static void take(touch *t, touch_finger *f, double ms) { if (f->told) say(t, f, CANCEL, ms); f->told = 0; }
static void let(touch *t, touch_finger *f) { f->mode = DEAD; if (lead(t) == f) t->lead = -1, t->hop.on = 0; }
static void to_keys(touch *t, touch_raw r) { if (t->nk < 8) t->k[t->nk++] = r; else t->missed++; }
static void flush_tap(touch *t) { if (t->tap.on && !t->tap.counted) put(t, t->tap.g); t->tap.on = 0; }

/* ---- two fingers ---- */
static void pair_say(touch *t, int what, double ms, double scale) {
    touch_finger *a = &t->f[t->pair.a], *b = &t->f[t->pair.b];
    put(t, (gesture){what, ms, (t->pair.ax + t->pair.bx) / 2, (t->pair.ay + t->pair.by) / 2, (a->x + b->x) / 2, (a->y + b->y) / 2, 0, 0, (float)scale});
}
/* Still down, and not another finger that has landed in the same slot since. */
static int in_pair(const touch *t, int slot) { return t->f[slot].down && t->f[slot].mode == PAIR; }
static double pair_far(const touch *t) {
    const touch_finger *a = &t->f[t->pair.a], *b = &t->f[t->pair.b];
    return hypot(a->x - b->x, a->y - b->y);
}
static double pair_scale(const touch *t) { return fmax(pair_far(t), PINCH_NEAR) / t->pair.far0; }
static void pair_begin(touch *t, int a, int b, double ms) {
    int two[2] = {a, b};
    for (int i = 0; i < 2; i++) {
        touch_finger *f = &t->f[two[i]];
        if (ms - f->land > PAIR_LATE) f->x0 = f->x, f->y0 = f->y; /* what it did alone before does not count */
        f->mode = PAIR, f->told = 0;
    }
    memset(&t->pair, 0, sizeof t->pair);
    t->pair.on = 1, t->pair.a = a, t->pair.b = b, t->pair.t = ms;
    t->pair.ax = t->f[a].x0, t->pair.ay = t->f[a].y0, t->pair.bx = t->f[b].x0, t->pair.by = t->f[b].y0;
    t->pair.far0 = hypot(t->pair.ax - t->pair.bx, t->pair.ay - t->pair.by);
    t->lead = -1, t->hop.on = 0;
}
static int same_way(int a, int b, int least) { return a >= least && b >= least ? 1 : a <= -least && b <= -least ? -1 : 0; }
static void pair_move(touch *t, double ms) {
    touch_finger *a = &t->f[t->pair.a], *b = &t->f[t->pair.b];
    if (t->pair.done) return;
    if (t->pair.pinch) { pair_say(t, PINCH, ms, pair_scale(t)); return; }
    if (t->pair.up && ms - t->pair.up > PAIR_LATE) return; /* one has lifted long ago */
    double mx = a->x - t->pair.ax, my = a->y - t->pair.ay, nx = b->x - t->pair.bx, ny = b->y - t->pair.by, change = fabs(pair_far(t) - t->pair.far0);
    int both = hypot(mx, my) >= PINCH_REST && hypot(nx, ny) >= PINCH_REST, pinch = 0, what = 0;
    if (on(t, PINCH) && in_pair(t, t->pair.a) && in_pair(t, t->pair.b)) {
        pinch = both && mx * nx + my * ny <= 0 && change >= t->r.pinch;
        /* The other finger of a swipe can be some reports behind: one finger alone needs longer and must go farther. */
        if (!pinch) pinch = change >= t->r.pinch_one && change > 1.2 * hypot(mx + nx, my + ny) / 2 && ms - t->pair.t >= t->r.together;
    }
    int ax = (int)mx, ay = (int)my, bx = (int)nx, by = (int)ny;
    /* Sideways first, because it may droop. */
    if (same_way(ax, bx, t->r.two_side) && abs(ax) >= 2 * abs(ay) && abs(bx) >= 2 * abs(by)) what = CLEAN;
    else if (same_way(ay, by, t->r.two)) what = ay < 0 ? SEND : SHOT;
    if (what && both) pinch = 0;
    if (pinch) {
        t->pair.pinch = 1, t->pair.far0 = fmax(t->pair.far0, PINCH_NEAR); /* two fingers side by side would make every dot count too much */
        pair_say(t, PINCH_BEGIN, ms, pair_scale(t));
    } else if (what) {
        t->pair.done = 1;
        if (on(t, what)) pair_say(t, what, ms, 1);
    }
}
static void pair_lift(touch *t, touch_finger *f, double ms, int lost) {
    if (t->pair.pinch) pair_say(t, lost ? CANCEL : PINCH_END, ms, pair_scale(t)), t->pair.pinch = 0, f->late = !in_pair(t, t->pair.a) && !in_pair(t, t->pair.b);
    if (t->pair.done) f->late = 1;
    if (in_pair(t, t->pair.a) || in_pair(t, t->pair.b)) t->pair.up = ms; /* what it did still counts for a moment */
    else t->pair.on = 0;
}

/* ---- one finger from an edge ---- */
/* Which gesture this finger has made, if it may act now. */
static int edge_what(const touch *t, const touch_finger *f, int lifts) {
    int dx = f->x - f->x0, dy = f->y - f->y0, side = abs(dx) >= t->r.nav && abs(dx) >= 2 * abs(dy);
    if (f->edge == E_TOP) return f->reach - f->y0 >= (t->r.follow ? t->r.dead : t->r.pull) ? sheet_of(t, f) : 0;
    if (f->edge == E_LEFT) return side && dx > 0 ? BACK : 0;
    if (f->edge == E_RIGHT) return side && dx < 0 ? FORWARD : 0;
    if (f->axis == A_ACROSS) { int what = dx > 0 ? APP_BEFORE : APP_AFTER; return side && on(t, what) ? what : 0; }
    /* Home comes with the lift: only then is it sure that he does not stop to see the open apps. His swipes last 20 to 159 ms, so nothing is lost. */
    if (f->axis == A_TALL && on(t, HOME) && (lifts || !on(t, SWITCHER))) return -dy >= t->r.home && -dy >= abs(dx) ? HOME : 0;
    return 0;
}
static int edge_may_rest(const touch *t, const touch_finger *f) {
    return f->mode == EDGE && f->edge == E_BOTTOM && f->axis == A_TALL && on(t, SWITCHER) && f->y0 - f->y >= t->r.switcher && f->y0 - f->y >= abs(f->x - f->x0);
}
static void edge_go(touch *t, touch_finger *f, double ms, int lifts) {
    int dx = abs(f->x - f->x0), dy = f->y - f->y0;
    if (f->edge == E_BOTTOM && f->axis == A_FREE && most(dx, abs(dy)) >= AXIS) {
        if (-dy >= 2 * dx) f->axis = A_TALL;
        else if (dx >= 2 * abs(dy)) f->axis = A_ACROSS;
        else if (most(dx, abs(dy)) >= AXIS_GIVE_UP) { let(t, f); return; }
    }
    int what = edge_what(t, f, lifts);
    if (!what || (!lifts && ms < f->land + t->r.together)) return;
    say(t, f, what, ms);
    if (t->r.follow && f->edge == E_TOP && !lifts) { f->mode = DRAGS, f->axis = A_FREE, f->begun = f->told = 1; say(t, f, DRAG_BEGIN, ms); }
    else let(t, f);
}
static void claim(touch *t, touch_finger *f, int edge, double ms) {
    take(t, f, ms);
    f->mode = EDGE, f->edge = edge, f->axis = A_FREE;
    edge_go(t, f, ms, 0);
}

/* ---- one finger on the page ---- */
static void drag_say(touch *t, touch_finger *f, double ms) {
    if (f->begun) { say(t, f, DRAG, ms); return; }
    if (ms < f->land + t->r.together) return;
    tell(t, f, ms), f->begun = 1, say(t, f, DRAG_BEGIN, ms);
}
/* The finger has moved for sure: whose is it, and what? */
static void decide(touch *t, touch_finger *f, double ms) {
    int dx = f->x - f->x0, dy = f->y - f->y0, ax = abs(dx), ay = abs(dy), across = ax >= 2 * ay;
    int keys = !box_empty(t->r.keys), below = keys ? f->y0 >= strip(t) : f->y0 >= high(t) - t->r.bottom;
    int right = f->x0 >= wide(t) - t->r.edge, glass = !is_mouse(t, f);
    if (glass && below && (on(t, HOME) || on(t, SWITCHER) || on(t, APP_BEFORE) || on(t, APP_AFTER)) && !(dy > 0 && ay >= ax)) { claim(t, f, E_BOTTOM, ms); return; }
    if (glass && f->y0 < t->r.top && dy > -CALM && on(t, sheet_of(t, f))) {
        if (!across && dy > 0) { claim(t, f, E_TOP, ms); return; }
        if (ax < ARC) return; /* it may still turn down */
    }
    if (f->quiet) { let(t, f); return; }
    int edge = !glass ? E_NONE : f->x0 < t->r.edge && dx > 0 && on(t, BACK) ? E_LEFT : right && dx < 0 && on(t, FORWARD) ? E_RIGHT : E_NONE;
    if (edge && across) { claim(t, f, edge, ms); return; }
    if (edge && ax > ay && most(ax, ay) < EDGE_SLACK) return; /* slanting: a little farther will tell */
    int fits = t->r.drags & DRAG_FREE ? 1 : across ? (t->r.drags & DRAG_SIDEWAYS) != 0 /* a row may be swiped from the right edge, where a thumb lies; Forward, if it is on, has taken its swipe above */
             : (t->r.drags & DRAG_UP_DOWN) != 0;
    if (!fits && ms < f->land + t->r.together) return; /* it may be the first of two */
    if (!fits) { take(t, f, ms), let(t, f); return; }
    f->mode = DRAGS, f->axis = t->r.drags & DRAG_FREE ? A_FREE : across ? A_ACROSS : A_TALL;
    drag_say(t, f, ms);
}
static void track(touch *t, touch_finger *f, int x, int y, double ms) {
    f->x = x, f->y = y;
    f->far = most(f->far, most(abs(x - f->x0), abs(y - f->y0))), f->reach = most(f->reach, y);
    if (t->ways == TOUCH_WAY) memmove(t->way, t->way + 1, (TOUCH_WAY - 1) * sizeof *t->way), t->ways--;
    t->way[t->ways].t = ms, t->way[t->ways].x = x, t->way[t->ways++].y = y;
    f->rest = ms; /* since when it has been near this place */
    for (int i = t->ways - 2; i >= 0 && most(abs(x - t->way[i].x), abs(y - t->way[i].y)) < CALM; i--) f->rest = t->way[i].t;
    if (f->mode == WAIT && f->far >= t->r.dead) decide(t, f, ms);
    else if (f->mode == HELD && most(abs(x - f->x0), abs(y - f->y0)) >= t->r.dead) f->mode = DRAGS, f->axis = A_FREE, drag_say(t, f, ms);
    else if (f->mode == DRAGS) drag_say(t, f, ms);
    else if (f->mode == EDGE) edge_go(t, f, ms, 0);
}
/* The lead finger has lifted. joined: the panel hid the lift, another tap follows at once. */
static void end(touch *t, touch_finger *f, double ms, int joined) {
    t->lead = -1;
    if (f->mode == EDGE) edge_go(t, f, ms, 1);
    else if (f->mode == DRAGS) {
        if (!f->begun) tell(t, f, ms), f->begun = 1, say(t, f, DRAG_BEGIN, ms);
        say(t, f, DRAG_END, ms);
    } else if (f->mode == AGAIN) t->tap.on = t->tap.counted = 1, t->tap.up = ms, t->tap.box = f->twice;
    else if (f->mode == HELD || f->far >= t->r.dead) take(t, f, ms);
    else if (is_mouse(t, f) && f->y0 < TOUCH_RIM && on(t, PANEL)) take(t, f, ms), say(t, f, PANEL, ms);
    else if (f->quiet) { if (f->quiet == E_TOP) say(t, f, TOP, ms); }
    else {
        tell(t, f, ms);
        if (!f->twice) say(t, f, TAP, ms);
        else {
            t->tap.on = 1, t->tap.up = ms, t->tap.box = f->twice, t->tap.counted = !joined && !is_mouse(t, f) && ms - f->land >= t->r.joined;
            t->tap.g = (gesture){TAP, ms, f->x0, f->y0, f->x, f->y, 0, 0, 1};
            if (t->tap.counted) say(t, f, DOUBLE, ms);
        }
    }
    f->told = 0;
}
static void hold_of(touch *t, touch_raw r, int *x, int *y) { *x = t->r.side ? r.y : r.x, *y = t->r.side ? t->r.w - 1 - r.x : r.y; }

static void lift(touch *t, touch_raw r, int lost);
/* This finger's lift will never come. */
static void lose(touch *t, int slot, double ms) {
    touch_finger *f = &t->f[slot];
    int pair = f->mode == PAIR && t->pair.on, x = t->r.side ? t->r.w - 1 - f->y : f->x, y = t->r.side ? f->x : f->y;
    lift(t, (touch_raw){ms, slot, 0, x, y}, 1);
    f->mode = DEAD;
    if (pair) t->f[t->pair.a].mode = t->f[t->pair.b].mode = DEAD, t->pair.on = 0;
}
static void land(touch *t, touch_raw r) {
    touch_finger *f = &t->f[r.slot];
    int x, y, held = 0;
    hold_of(t, r, &x, &y);
    for (int i = 0; i < TOUCH_SLOTS; i++) {
        touch_finger *o = &t->f[i];
        if (o == f || !o->down || o->ghost) continue;
        if (r.ms - o->seen >= t->r.lost) { lose(t, i, r.ms), o->down = o->ghost = 1; continue; }
        if (o->mode == DEAD && o->edge && r.ms - o->land <= PAIR_LATE) held = 1; /* the late second finger of a hand whose first one has already acted */
    }
    *f = (touch_finger){.down = 1, .mode = DEAD, .x0 = x, .y0 = y, .x = x, .y = y, .reach = y, .land = r.ms, .seen = r.ms, .still = r.ms, .rest = r.ms};
    if ((t->pair.on && t->pair.done) || r.ms - t->over <= t->r.settle) { f->late = 1; return; }
    if (held) return;
    if (!box_empty(t->r.keys)) {
        box k = t->r.keys;
        k.h += t->r.low;
        if (box_has(k, x, y)) { flush_tap(t), f->mode = KEYS, to_keys(t, r); return; }
    }
    touch_finger *o = lead(t);
    if (o || t->pair.on) {
        if (t->pair.on) { /* one finger of a pinch was lifted and comes back */
            int a = in_pair(t, t->pair.a), b = in_pair(t, t->pair.b);
            if (a != b) pair_begin(t, a ? t->pair.a : t->pair.b, r.slot, r.ms);
            return;
        }
        int joins = on(t, PINCH) || (o->mode != HELD && (o->mode != DRAGS || r.ms - o->land <= PAIR_LATE));
        if (!joins) return;
        flush_tap(t), take(t, o, r.ms), pair_begin(t, t->lead, r.slot, r.ms);
        return;
    }
    t->lead = r.slot, t->hop.on = 0, t->ways = 1, t->way[0].t = r.ms, t->way[0].x = x, t->way[0].y = y;
    f->mode = WAIT, f->twice = box_at(t, x, y);
    f->quiet = !box_empty(t->r.keys) && y >= strip(t) ? E_BOTTOM : on(t, TOP) && y < t->r.tip ? E_TOP : 0;
    if (f->quiet) f->twice = 0;
    if (t->tap.on) {
        int again = f->twice && f->twice == t->tap.box && r.ms - t->tap.up <= t->r.again;
        if (again) { t->tap.on = 0, f->mode = AGAIN, say(t, f, DOUBLE, r.ms); }
        else flush_tap(t);
    }
}

static void move(touch *t, touch_raw r);
/* It was two taps: the first ends where it rested, the second landed with the jump. */
static void hop_split(touch *t) {
    touch_raw raw[3];
    int n = t->hop.n;
    memcpy(raw, t->hop.raw, sizeof raw);
    t->hop.on = 0;
    end(t, lead(t), raw[0].ms, 1);
    land(t, raw[0]);
    for (int i = 1; i < n; i++) move(t, raw[i]);
}
/* 1: the place is held back, or it has already been dealt with. */
static int hopped(touch *t, touch_finger *f, touch_raw r) {
    int x, y;
    hold_of(t, r, &x, &y);
    if (t->hop.on) {
        int px, py;
        hold_of(t, t->hop.raw[t->hop.n - 1], &px, &py);
        int d = most(abs(x - px), abs(y - py));
        if (r.ms - t->hop.t >= HOP_REST) { hop_split(t), move(t, r); return 1; }
        if (d >= HOP_GOES && d * 100 >= t->hop.jump * HOP_GOES_PC) {
            t->hop.on = 0, f->far = t->r.dead; /* a swipe: it is never cut again */
            for (int i = 0; i < t->hop.n && t->lead == r.slot; i++) {
                int qx, qy;
                hold_of(t, t->hop.raw[i], &qx, &qy);
                track(t, f, qx, qy, t->hop.raw[i].ms);
            }
            return 0;
        }
        t->hop.raw[t->hop.n++] = r;
        if (t->hop.n == 3) hop_split(t);
        return 1;
    }
    int d = most(abs(x - f->x), abs(y - f->y)), rested = r.ms - f->still >= HOP_REST;
    if (d >= CALM) f->still = r.ms;
    if (f->mode != WAIT || is_mouse(t, f) || f->far >= t->r.dead || !rested || d < (f->twice && f->far < HOP_STILL ? HOP_FILM : HOP)) return 0;
    t->hop.on = t->hop.n = 1, t->hop.jump = d, t->hop.t = r.ms, t->hop.raw[0] = r;
    return 1;
}
static void move(touch *t, touch_raw r) {
    touch_finger *f = &t->f[r.slot];
    int x, y;
    hold_of(t, r, &x, &y);
    f->seen = r.ms;
    if (f->mode == KEYS) to_keys(t, r);
    else if (f->mode == PAIR) { f->x = x, f->y = y; if (t->pair.on) pair_move(t, r.ms); }
    else if (t->lead == r.slot && !hopped(t, f, r) && t->lead == r.slot) track(t, f, x, y, r.ms);
}
static void lift(touch *t, touch_raw r, int lost) {
    touch_finger *f = &t->f[r.slot];
    if (t->lead == r.slot && t->hop.on && !lost) hop_split(t); /* f may be the keyboard's now */
    f->down = f->ghost = 0;
    if (f->mode == KEYS) to_keys(t, r);
    else if (f->mode == PAIR) { if (t->pair.on) pair_lift(t, f, r.ms, lost); }
    else if (t->lead == r.slot) { if (lost) take(t, f, r.ms), t->lead = -1, t->hop.on = 0; else end(t, f, r.ms, 0); }
    if (f->late) t->over = r.ms;
    f->mode = FREE;
}

/* ---- the clock ---- */
double touch_next(const touch *t) {
    double at = 1e18;
    if (t->tap.on) at = t->tap.up + t->r.again + 1;
    if (t->lead < 0) return at;
    const touch_finger *f = &t->f[t->lead];
    if (t->hop.on) return fmin(at, t->hop.t + HOP_REST);
    if (f->mode == WAIT && !f->quiet) {
        if (!f->told && f->far < t->r.dead) at = fmin(at, f->land + (f->far ? t->r.together : t->r.press));
        if (on(t, HOLD) && f->far < t->r.dead) at = fmin(at, f->land + t->r.hold);
    }
    if (f->mode == DRAGS && !f->begun) at = fmin(at, f->land + t->r.together);
    if (f->mode == EDGE && edge_what(t, f, 0)) at = fmin(at, f->land + t->r.together);
    if (edge_may_rest(t, f)) at = fmin(at, f->rest + t->r.rest);
    return at;
}
static void turn(touch *t, double ms) {
    touch_finger *f = lead(t);
    if (t->tap.on && ms >= t->tap.up + t->r.again + 1) { flush_tap(t); return; }
    if (!f) return;
    if (t->hop.on) hop_split(t);
    else if (f->mode == WAIT && !f->told && (!on(t, HOLD) || ms < f->land + t->r.hold)) tell(t, f, ms);
    else if (f->mode == WAIT) tell(t, f, ms), f->mode = HELD, say(t, f, HOLD, ms);
    else if (f->mode == DRAGS) drag_say(t, f, ms);
    else if (edge_what(t, f, 0)) edge_go(t, f, ms, 0);
    else if (f->mode == EDGE) say(t, f, SWITCHER, ms), let(t, f);
}
static void catch_up(touch *t, double now) {
    double at;
    for (int i = 0; i < 8 && (at = touch_next(t)) <= now; i++) turn(t, fmax(at, t->now));
    if (now > t->now) t->now = now;
}

/* ---- from outside ---- */
void touch_set(touch *t, const touch_rules *r) { t->r = *r; }
void touch_open(touch *t, const touch_rules *r) { memset(t, 0, sizeof *t), t->lead = -1, t->over = t->now = -1e18, touch_set(t, r); }
int touch_time(touch *t, double now, gesture out[8]) {
    t->out = out, t->no = t->nk = 0;
    catch_up(t, now);
    return t->no;
}
int touch_feed(touch *t, touch_raw r, gesture out[8]) {
    t->out = out, t->no = t->nk = 0;
    if (r.slot < 0 || r.slot >= TOUCH_SLOTS) return 0;
    if (r.ms < t->now) r.ms = t->now;
    catch_up(t, r.ms);
    if (r.down < 0) { if (t->f[r.slot].mode == KEYS) to_keys(t, r), t->f[r.slot].mode = FREE, t->f[r.slot].down = 0; else if (t->f[r.slot].down) lose(t, r.slot, r.ms); }
    else if (!r.down) { if (t->f[r.slot].down) lift(t, r, 0); }
    else if (t->f[r.slot].down) move(t, r);
    else land(t, r);
    return t->no;
}
int touch_keys(touch *t, touch_raw out[8]) {
    int n = t->nk;
    memcpy(out, t->k, (size_t)n * sizeof *out);
    t->nk = 0;
    return n;
}
int touch_drop(touch *t, int gone, double now, gesture out[8]) {
    t->out = out, t->no = t->nk = 0;
    if (now > t->now) t->now = now;
    if (t->tap.on && !t->tap.counted) { gesture g = t->tap.g; g.what = CANCEL, g.ms = t->now; put(t, g); }
    t->tap.on = 0;
    for (int i = 0; i < TOUCH_SLOTS; i++) {
        touch_finger *f = &t->f[i];
        if (!f->down || (!gone && f->mode == KEYS)) continue;
        lose(t, i, t->now), f->down = !gone;
    }
    if (gone) t->over = -1e18;
    return t->no;
}
