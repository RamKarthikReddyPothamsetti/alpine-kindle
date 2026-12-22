/* fingers.c: from raw changes to presses, slides, holds and moves of the cursor. All numbers without "chosen" were measured with his fingers on this
 * panel (20 Dec 2026, apps/tests/real-typing.json and real-slides.json). */
#include "keys.h"
#include <math.h>
#include <stdlib.h>
#include <string.h>

enum { PRESSED, SPENT, CURSOR };                 /* what the finger does; SPENT: its lift means nothing */
/* The panel never shows his two thumbs as two fingers when they are quick: the next tap comes as a jump of the same finger, 51 dots and more in one
 * report, after a rest of at least 68 ms (his swipes set out after 49 ms at most). A slide that slowed down on a letter looks the same at first: the
 * next reports tell (a tap rests, 1 to 8 dots, once 46 % of the jump; a slide goes on, 65 % and more). His slides made 131 dots in one report at most. */
enum { JUMP = 48, CALM = 16, REST = 60, JUMP_TAP = 160, GOES_ON = 24, GOES_ON_PC = 55, FAR_GONE = 60 };
/* Two taps on ONE key come as one long press: 226 to 295 ms, a single one takes 68 to 172. It counts twice only in quick typing. */
enum { TWICE = 210, TWICE_MOST = 400, STREAK = 250 };
enum { DEAD = 24, SLIDE_LEAST = 6, HELD = 500 };  /* chosen: HELD, longer than any double tap */
/* Held delete: letters first, then whole words (his: "once you start deleting by hold delete ... much faster"). chosen: from LETTERS on. */
enum { DELETE_FIRST = 400, DELETE_NEXT = 80, LETTERS = 10, DELETE_WORD = 160 };
/* The space bar: a letter every 24 dots as before, a line every 20 (it was 36), and a quick finger goes two or three lines. To change the direction the
 * finger must clearly mean it. chosen, from FOUNDATION.md 3b; he has no recorded slides of it. */
enum { STEP_X = 24, STEP_Y = 20, TURN = 36, MOVES_MOST = 64, ROLL = 30 };
static const float FAST = .55f, FASTER = 1.1f;   /* dots a ms: 2 and 3 lines a step */

static int most(int a, int b) { return a > b ? a : b; }
static int letter_at(const keys *k, int x, int y) { int i = layout_at(&k->map, &k->hand, x, y); return i >= 0 && key_letter(k->map.k[i].code); }

/* The panel says nothing while the finger rests, but a rest is what tells that a letter is meant: the gaps are filled with the place it stood on. */
static void path_add(key_finger *f, int x, int y, double ms) {
    if (!f->slides || f->n == SLIDE_MOST) return;
    int t = (int)(ms - f->land);
    for (int at = f->n ? f->ms[f->n - 1] + 15 : t; f->n && at < t - 8 && f->n < SLIDE_MOST - 1; at += 15, f->n++)
        f->path[f->n][0] = f->path[f->n - 1][0], f->path[f->n][1] = f->path[f->n - 1][1], f->ms[f->n] = at;
    f->path[f->n][0] = x, f->path[f->n][1] = y, f->ms[f->n++] = t;
}
static void land(keys *k, int slot, int x, int y, double ms) {
    key_finger *f = &k->f;
    f->slot = slot, f->mode = PRESSED, f->x0 = f->x = f->ax = x, f->y0 = f->y = f->ay = y, f->land = f->still = f->moved = ms;
    f->far = f->slid = f->hop.n = f->n = f->times = f->axis = f->wait = 0, f->due = 1e18;
    int i = layout_at(&k->map, &k->hand, x, y), c = f->code = i < 0 ? C_NONE : k->map.k[i].code;
    k->pressed = i < 0 ? (box){0, 0, 0, 0} : k->map.k[i].b;
    int words = k->kind == KEYS_PROSE || k->kind == KEYS_ADDRESS;
    f->slides = words && k->words.pool && key_letter(c);
    if (c == C_DELETE) f->due = ms + DELETE_FIRST;
    else if (layout_held(c)) f->due = ms + HELD;
    path_add(f, x, y, ms);
}
/* The finger is done, or another one has landed: the key it landed on counts, wherever it rolled. */
static void end(keys *k, double ms) {
    key_finger *f = &k->f;
    int c = f->code, x = f->x0, y = f->y0, mode = f->mode, cursor = c == ' ' && f->far >= DEAD;
    double held = ms - f->land;
    f->slot = -1, k->pressed.w = 0;
    if (mode != PRESSED || c == C_NONE || cursor) return;
    path_add(f, f->x, f->y, ms);
    if (f->slides && f->n >= SLIDE_LEAST && slide_is((const int (*)[2])f->path, f->n) && keys_slid(k)) { f->end = ms, f->one = 0; return; }
    int twice = held >= TWICE && held < TWICE_MOST && held >= 1.4 * f->one && f->land - f->end <= STREAK && f->far < JUMP
             && c > ' ' && !strchr("ahijkquvwxyAHIJKQUVWXY", c); /* letters that hardly ever come twice in a row are left out */
    keys_press(k, c, x, y, held >= TWICE - 30 && held < TWICE_MOST, 0);
    if (twice) keys_press(k, key_letter(c) && !k->shift ? c | 32 : c, x, y, 0, 1);
    f->one = twice ? held / 2 : held, f->end = ms;
}

/* ---- the space bar moves the cursor ---- */
/* dx, dy: from the anchor. The other direction's drift is forgotten at every step, so that a slanted hand does not jump through the lines. */
static void cursor_to(keys *k, int x, int y, double ms) {
    key_finger *f = &k->f;
    int dx = x - f->ax, dy = y - f->ay, ax = abs(dx), ay = abs(dy);
    int across = ax >= (f->axis == 2 ? TURN : STEP_X) && (f->axis == 2 ? 2 * ax > 3 * ay : f->axis == 1 || ax >= ay);
    int down = ay >= (f->axis == 1 ? TURN : STEP_Y) && (f->axis == 1 ? 2 * ay > 3 * ax : f->axis == 2 || ay > ax);
    if (across && f->axis == 1 && down) across = 0;
    if (!across && !down) return;
    int n = across ? dx / STEP_X : dy / STEP_Y;
    float speed = (float)ay / (float)fmax(1, ms - f->moved);
    if (across) f->ax += n * STEP_X, f->ay = y;
    else f->ay += n * STEP_Y, f->ax = x, n *= speed >= FASTER ? 3 : speed >= FAST ? 2 : 1;
    f->axis = across ? 1 : 2, f->mode = CURSOR, f->moved = ms;
    n = n > MOVES_MOST ? MOVES_MOST : n < -MOVES_MOST ? -MOVES_MOST : n;
    keys_moved(k, across ? n : 0, across ? 0 : n);
}
/* A finger rolls as it lifts: a place counts only when it is not the last one before the lift. */
static void cursor_wait(keys *k, int x, int y, double ms) {
    key_finger *f = &k->f;
    if (f->wait) cursor_to(k, f->wx, f->wy, f->wt);
    f->wait = 1, f->wx = x, f->wy = y, f->wt = ms;
}

static void track(keys *k, int x, int y, double ms) {
    key_finger *f = &k->f;
    int c = f->code;
    f->x = x, f->y = y, f->far = most(f->far, most(abs(x - f->x0), abs(y - f->y0)));
    path_add(f, x, y, ms);
    if (c == ' ') cursor_wait(k, x, y, ms);
    else if (c == C_DELETE) { box b = k->pressed; if (!box_has((box){b.x - DEAD, b.y - DEAD, b.w + 2 * DEAD, b.h + 2 * DEAD}, x, y)) f->due = 1e18; }
    else if (f->far >= DEAD) f->due = 1e18;
}
/* It was two taps: the first ended when the place jumped, the second landed there. */
static void split(keys *k) {
    key_finger *f = &k->f;
    int n = f->hop.n, slot = f->slot, x[4], y[4];
    double t[4];
    memcpy(x, f->hop.x, sizeof x), memcpy(y, f->hop.y, sizeof y), memcpy(t, f->hop.t, sizeof t);
    f->hop.n = 0;
    end(k, t[0]);
    land(k, slot, x[0], y[0], t[0]);
    for (int i = 1; i < n; i++) track(k, x[i], y[i], t[i]);
}
static void move(keys *k, int x, int y, double ms) {
    key_finger *f = &k->f;
    if (f->hop.n) {
        int i = f->hop.n - 1, d = most(abs(x - f->hop.x[i]), abs(y - f->hop.y[i]));
        if (ms - f->hop.t[0] >= REST) { split(k), move(k, x, y, ms); return; } /* it has rested there: this report is the second press's */
        if (d >= GOES_ON && d * 100 >= f->hop.jump * GOES_ON_PC) {
            int n = f->hop.n;
            f->hop.n = 0, f->slid = 1; /* never cut again */
            for (int j = 0; j < n; j++) track(k, f->hop.x[j], f->hop.y[j], f->hop.t[j]);
        } else {
            f->hop.x[i + 1] = x, f->hop.y[i + 1] = y, f->hop.t[i + 1] = ms;
            if (++f->hop.n == 3) split(k);
            return;
        }
        track(k, x, y, ms), f->still = ms;
        return;
    }
    int d = most(abs(x - f->x), abs(y - f->y)), rested = ms - f->still >= REST;
    if (d >= CALM) f->still = ms;
    if (d >= JUMP && rested && !f->slid && f->mode == PRESSED) {
        int was = layout_at(&k->map, &k->hand, f->x, f->y), is = layout_at(&k->map, &k->hand, x, y);
        if (was >= 0 && is >= 0 && was != is) { /* on one key: a slide on the space bar */
            int letters = f->slides && letter_at(k, f->x, f->y) && letter_at(k, x, y);
            f->hop.n = 1, f->hop.jump = d, f->hop.x[0] = x, f->hop.y[0] = y, f->hop.t[0] = ms;
            if (f->slides && f->far >= FAR_GONE) f->slid = 1, f->hop.n = 0; /* it is far from its landing already */
            else if (!letters || d > JUMP_TAP) { split(k); return; }
            else return;
        }
    }
    track(k, x, y, ms);
}

/* ---- from keys.c ---- */
void fingers_feed(keys *k, touch_raw r) {
    key_finger *f = &k->f;
    unsigned bit = 1u << (r.slot & 31);
    if (r.slot < 0 || r.slot >= TOUCH_SLOTS) return;
    if (!r.down) {
        f->down &= ~bit;
        if (f->slot != r.slot) return;
        if (f->hop.n) split(k);
        end(k, r.ms);
    } else if (f->down & bit) { if (f->slot == r.slot) move(k, r.x, r.y, r.ms); }
    else {
        f->down |= bit;
        if (f->slot >= 0) { if (f->hop.n) split(k); end(k, r.ms); } /* the second thumb is down before the first has lifted */
        land(k, r.slot, r.x, r.y, r.ms);
    }
}
double fingers_next(const keys *k) {
    const key_finger *f = &k->f;
    return f->slot < 0 ? 1e18 : fmin(f->hop.n ? f->hop.t[0] + REST : f->due, f->wait ? f->wt + ROLL : 1e18);
}
void fingers_turn(keys *k, double now) {
    key_finger *f = &k->f;
    if (f->hop.n) { split(k); return; } /* it has rested there */
    if (f->wait && now >= f->wt + ROLL) { f->wait = 0, cursor_to(k, f->wx, f->wy, f->wt); return; }
    int c = f->code;
    if (c == C_DELETE) {
        f->mode = SPENT, f->times++, f->due = now + (f->times < LETTERS ? DELETE_NEXT : DELETE_WORD); /* what is late is dropped: nothing is deleted after the lift */
        keys_delete(k, f->times <= LETTERS ? 1 : 2);
    } else f->mode = SPENT, f->slides = 0, f->due = 1e18, keys_held(k, layout_held(c));
}
/* The fingers that are down mean nothing until they lift. */
void fingers_drop(keys *k) {
    unsigned down = k->f.down;
    memset(&k->f, 0, sizeof k->f);
    k->f.down = down, k->f.slot = -1, k->pressed.w = 0, k->f.end = -1e18, k->f.due = 1e18;
}
