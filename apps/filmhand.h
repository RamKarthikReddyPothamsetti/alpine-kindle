/* filmhand.h: what a finger means on a film. One rule for the Web app and the Video app (the owner's wish, 21 Dec 2026):
 *   two quick taps on the left / right side: 10 seconds back / on, each further tap 10 more
 *   one finger that rests: the speed shows; moved to the right / left it goes up / down, and stays so after the lift
 *   a tap near the bottom edge: the controls; a tap anywhere else: pause, or go on
 * Pure logic: no drawing, no clock of its own, no globals. Everything is as he holds the Kindle: `side` = the film lies sideways, its top at the glass's right edge. */
#ifndef FILMHAND_H
#define FILMHAND_H
#include <math.h>
#include <string.h>

/* The panel joins two quick taps into one touch, without a lift (his typing, 20 Dec 2026): 226 to 295 ms long, his single taps 68 to 172. If the second
 * tap lands a little beside the first, the finger hops there within one report, after a rest of 68 ms and more; his swipes set out after 49 at most. */
enum { FH_JOINED = 200, FH_REST = 60, FH_STILL = 10, FH_HOP = 120 };
enum { FH_DEAD = 24, FH_TWICE = 320, FH_HOLD = 450, FH_STEP = 80, FH_LEAST = 25, FH_MOST = 300, FH_BAND = 90 };
/* dots a resting finger may tremble; ms between two taps; ms until it rests; dots of the finger for 25 percent; percent; rows of the bottom edge, at least */
typedef enum {
    FH_NONE,     /* nothing to do now */
    FH_PRESS,    /* pause, or go on */
    FH_JUMP,     /* .value: -10 or 10 seconds */
    FH_RATE,     /* .value: percent; show it. The first one is the speed as it is: the finger has come to rest */
    FH_RATE_END, /* .value: percent; the finger is gone, the sign may go soon */
    FH_CONTROLS, /* a tap near the bottom edge */
    FH_MOVED     /* the finger went off before it rested: not ours any more (Web: the page scrolls) */
} fh_what;
typedef struct { fh_what what; int value; } fh_act;
typedef struct {
    int x, y, w, h, side;          /* the film on the glass; does it lie sideways */
    int rate;                      /* its speed, percent */
    int down, x0, y0, mode;        /* the finger; where it landed; 0 undecided, 1 rests (speed), 2 no longer ours, 3 it was a jump */
    int from, part, waits;         /* the speed at the landing; -1 left, 0 middle, 1 right, 2 bottom edge; a single tap waits for a second one */
    int hop, stray;                /* it hopped to a second tap; how far it had strayed before */
    double t0, up;                 /* landing, last lift */
} film_hand;

static void fh_box(film_hand *f, int x, int y, int w, int h, int side) { f->x = x, f->y = y, f->w = w, f->h = h, f->side = side; }
static int fh_in(const film_hand *f, int x, int y) { return f->w > 0 && x >= f->x && x < f->x + f->w && y >= f->y && y < f->y + f->h; }
static int fh_part(const film_hand *f, int x, int y) {
    int wide = f->side ? f->h : f->w, high = f->side ? f->w : f->h, u = f->side ? y - f->y : x - f->x, v = f->side ? f->x + f->w - 1 - x : y - f->y;
    int band = high / 5 > FH_BAND ? high / 5 : FH_BAND;
    if (band > high * 2 / 5) band = high * 2 / 5;
    return v >= high - band ? 2 : u < wide * 2 / 5 ? -1 : u >= wide - wide * 2 / 5 ? 1 : 0;
}
static fh_act fh_down(film_hand *f, int x, int y, double now) {
    fh_act a = {FH_NONE, 0};
    int part = fh_part(f, x, y), again = f->waits && now - f->up <= FH_TWICE && part == f->part && (part == 1 || part == -1);
    if (f->waits && !again && f->mode != 4) a.what = FH_PRESS; /* the tap before was a single one, and not the end of a jump */
    f->down = 1, f->x0 = x, f->y0 = y, f->t0 = now, f->part = part, f->from = f->rate, f->waits = f->hop = f->stray = 0, f->mode = again ? 3 : 0;
    if (again) a = (fh_act){FH_JUMP, part * 10};
    return a;
}
static fh_act fh_move(film_hand *f, int x, int y, double now) {
    int d = f->side ? y - f->y0 : x - f->x0; /* to his right is more */
    if (!f->down) return (fh_act){FH_NONE, 0};
    int far = (int)hypot(x - f->x0, y - f->y0);
    if (!f->mode && far >= FH_DEAD) {
        if ((f->part == 1 || f->part == -1) && !f->hop && f->stray < FH_STILL && far <= FH_HOP && now - f->t0 >= FH_REST) { f->hop = 1, f->x0 = x, f->y0 = y; return (fh_act){FH_NONE, 0}; } /* what comes next tells: a scroll goes on */
        f->mode = 2;
        return (fh_act){FH_MOVED, 0};
    }
    if (far > f->stray) f->stray = far;
    if (f->mode == 1) {
        int r = f->from + (int)lround((double)d / FH_STEP) * 25;
        r = r < FH_LEAST ? FH_LEAST : r > FH_MOST ? FH_MOST : r;
        if (r != f->rate) { f->rate = r; return (fh_act){FH_RATE, r}; }
    }
    return (fh_act){FH_NONE, 0};
}
static fh_act fh_up(film_hand *f, double now) {
    int mode = f->mode;
    if (!f->down) return (fh_act){FH_NONE, 0};
    f->down = 0, f->mode = 0, f->up = now;
    if (mode == 1) return (fh_act){FH_RATE_END, f->rate};
    if (mode == 3) { f->waits = 1; f->mode = 4; return (fh_act){FH_NONE, 0}; } /* a third tap: 10 more; none: nothing (fh_turn) */
    if (mode) return (fh_act){FH_NONE, 0};
    if (f->part == 2) return (fh_act){FH_CONTROLS, 0};
    if (!f->part) return (fh_act){FH_PRESS, 0}; /* the middle has no second tap: at once */
    f->waits = 1;
    if (f->hop || now - f->t0 >= FH_JOINED) { f->mode = 4; return (fh_act){FH_JUMP, f->part * 10}; } /* two taps that the panel has joined */
    return (fh_act){FH_NONE, 0};
}
/* Call it with the clock: when a finger comes to rest, and when a single tap has waited long enough. */
static fh_act fh_turn(film_hand *f, double now) {
    if (f->down && !f->mode && f->part != 2 && now - f->t0 >= FH_HOLD) { f->mode = 1; return (fh_act){FH_RATE, f->rate}; }
    if (!f->down && f->waits && now - f->up > FH_TWICE) { int jumped = f->mode == 4; f->waits = f->mode = 0; if (!jumped) return (fh_act){FH_PRESS, 0}; }
    return (fh_act){FH_NONE, 0};
}
/* In how many ms fh_turn wants to be called; -1: not at all. */
static int fh_wait(const film_hand *f, double now) {
    double t = f->down && !f->mode && f->part != 2 ? f->t0 + FH_HOLD : !f->down && f->waits ? f->up + FH_TWICE + 1 : -1;
    return t < 0 ? -1 : t > now ? (int)(t - now) + 1 : 0;
}
static void fh_forget(film_hand *f) { f->down = f->mode = f->waits = 0; } /* a sheet, a second finger, another page: what was under way is nothing */
#endif
