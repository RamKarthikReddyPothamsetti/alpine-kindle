/* touch.h: fingers to gestures, for the whole system. Pure logic: no clock, no drawing, no device (that is touch_dev.h).
 *
 * How Ink uses it, for every raw change r:
 *     n = touch_feed(&t, r, out);  then  k = touch_keys(&t, raws): give those to keys_touch(), and out[0..n-1] to whom they concern.
 * After ALL waiting changes have been read: touch_time(&t, now, out) and touch_keys() again. Sleep until touch_next(&t) at most.
 * (Read first, then the time: a lift that waits unread would otherwise become a HOLD.)
 *
 * Places in rules and gestures are as he HOLDS the Kindle: side = 1 means that the top of the page lies at the right edge of the glass,
 * across = 0..h-1, down = 0..w-1. Raw changes, also those for the keyboard, stay dots of the glass.
 *
 * What an app can rely on:
 *   DOWN          a finger rests on the page (45 ms after the landing, 80 if it moves): show the pressed look.
 *   After a DOWN comes exactly one end: TAP, DOUBLE, DRAG_END or CANCEL. A TAP always has its DOWN before it.
 *   DOUBLE        a second quick tap (only in the boxes of `twice`). Each further quick tap is one more DOUBLE, then without a DOWN.
 *   HOLD          then DRAG_BEGIN .. DRAG_END in any direction if the finger moves on, or CANCEL if it lifts. What the HOLD did stays.
 *   CANCEL        the finger is gone or not yours any more: take the pressed look back, do nothing.
 *   DRAG_BEGIN DRAG* (DRAG_END | CANCEL), PINCH_BEGIN PINCH* (PINCH_END | CANCEL). scale: against the distance at
 *                 the landing, so it is not quite 1 at PINCH_BEGIN; x, y is the middle between the fingers.
 *   vx, vy at DRAG_END is the speed to go on with (see `way` in touch.c), 0 if the finger had come to rest.
 * All others come once and are the system's (FORWARD, and what a rule switched on for it, too). */
#ifndef INK_TOUCH_H
#define INK_TOUCH_H
#include "../box.h"

typedef struct { double ms; int slot, down, x, y; } touch_raw; /* one change of one finger; down 0 = lifted, -1 = it is gone, and nothing it began is meant (CANCEL). A new finger in a slot needs a lift before it */
typedef struct { int what; double ms; int x0, y0, x, y; float vx, vy, scale; } gesture;
enum { TOUCH_NONE, DOWN, TAP, DOUBLE, HOLD, DRAG_BEGIN, DRAG, DRAG_END, BACK, FORWARD, HOME, SWITCHER, APP_BEFORE, APP_AFTER,
       PANEL, GLANCE, TOP, SEND, SHOT, CLEAN, PINCH_BEGIN, PINCH, PINCH_END, CANCEL };

#define TOUCH_ON(what) (1u << (what))
enum { DRAG_UP_DOWN = 1, DRAG_SIDEWAYS = 2, DRAG_FREE = 4 }; /* a page; a page with swipe rows: both; a drawing or a zoomed page: FREE */
enum { TOUCH_SLOTS = 16, TOUCH_WAY = 24 };
enum { TOUCH_MOUSE = TOUCH_SLOTS - 1, TOUCH_RIM = 8 }; /* this slot is no finger on the glass but the mouse of his computer: an edge means nothing to it, and it is never two taps that the
                                                        * panel has joined. What a finger pulls down from the top edge, it opens by a tap in the first rows */

/* Start from touch_usual() and change what the app needs. Dots and ms. The reasons for the numbers stand in touch.c. */
typedef struct {
    int w, h, side;          /* the glass; does the page lie sideways */
    unsigned on;             /* TOUCH_ON(BACK) | ...: also FORWARD, PINCH, HOLD and TOP. What is off is not taken from the app */
    int drags;               /* DRAG_UP_DOWN | DRAG_SIDEWAYS, or DRAG_FREE; 0: moving fingers mean nothing (Books) */
    box twice[2];            /* where a second tap counts; a single tap waits there for `again` ms. Empty: nowhere */
    box keys;                /* the open keyboard, all its rows; empty: none. What lies below it belongs to the system alone */
    int follow;              /* 1: PANEL and GLANCE come at once, then DRAG_BEGIN .. DRAG_END of the same finger, so that the sheet can follow it */
    int dead, edge, top, tip, bottom, low, pull, nav, home, switcher, two, two_side, pinch, pinch_one;
    double press, together, again, joined, hold, rest, settle, lost;
} touch_rules;

typedef struct {
    int down, mode, ghost, told, quiet, begun, axis, edge, late, twice;
    int x0, y0, x, y, far, reach;          /* landing, now, farthest from the landing, lowest row reached */
    double land, seen, still, rest;        /* landing, last report, since when it hardly moves from report to report / has been near its place */
} touch_finger;
typedef struct {
    touch_rules r;
    touch_finger f[TOUCH_SLOTS];
    int lead;                              /* the one finger that may tap, drag or swipe from an edge; -1: none */
    struct { int on, a, b, done, pinch, ax, ay, bx, by; double t, up, far0; } pair;
    struct { int on, n, jump; double t; touch_raw raw[3]; } hop;   /* a jump of the lead finger that is held back */
    struct { int on, counted; double up; gesture g; int box; } tap; /* a tap that waits for a second one */
    struct { double t; int x, y; } way[TOUCH_WAY];
    int ways, nk, no, missed;              /* missed: gestures that did not fit into out: must stay 0 */
    double now, over;
    touch_raw k[8];
    gesture *out;
} touch;

touch_rules touch_usual(void);
void   touch_open(touch *, const touch_rules *);        /* no finger is down */
void   touch_set(touch *, const touch_rules *);         /* new rules; a finger that is down keeps its owner */
int    touch_feed(touch *, touch_raw, gesture out[8]);
int    touch_time(touch *, double now, gesture out[8]);
double touch_next(const touch *);                       /* when touch_time wants to be called; 1e18: never */
int    touch_keys(touch *, touch_raw out[8]);           /* what the last touch_feed / touch_time had for the keyboard */
/* gone 0: another app comes to the front: fingers that are down mean nothing until they lift. gone 1: the device lost track: none is down. */
int    touch_drop(touch *, int gone, double now, gesture out[8]);
#endif
