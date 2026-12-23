/* roll.h: a paper that scrolls. Ink moves it; the app only fills the ring (wire.h) with the rows Ink asks for. Numbers only: no clock, no dots, no socket.
 *
 *            0 ........ lo ===== top [ what he sees ] ======= hi ........ rows
 *                       the rows that are in the ring: 3 screens at most
 *
 * One question to the app at a time, the most urgent one first: what he should see now, rows that changed, what comes next the way he goes, a little
 * behind him. So a slow app never works on rows nobody needs any more. The paper goes as far as there are rows, and further when they come: he never
 * sees an empty place, and nothing leaps. */
#ifndef INK_ROLL_H
#define INK_ROLL_H
#include "../box.h"
#include "coast.h"

enum { ROLL_MS = 143, ROLL_STRIP = 400, ROLL_CARRY = 300 }; /* a step every 143 ms: his pick, the whole window 7 times a second. ROLL_CARRY: quick swipes one after the other go faster */

typedef struct {
    box window;
    int rows;
    double at;                 /* where it should stand: the finger's or the run's place */
    int top, seen;             /* the first row he sees; it has been shown at all */
    int lo, hi;                /* in the ring */
    int old_lo, old_hi;        /* in the ring, but the app says they look different now */
    int ask_lo, ask_hi, ask_id, ids; /* asked for; ask_id 0: nothing is */
    int new_lo, new_hi;        /* came since the last look */
    int finger, way;           /* a finger moves it; 1 down the paper, -1 up */
    double anchor, next;       /* paper place + finger's y; when the next step may be shown */
    coast run;
    double carry, landed;      /* the speed a landing finger stopped, and when */
} roll;

void   roll_paper(roll *, box window, int rows, int place, int all_new); /* place -1: stay where it is, also while it runs */
void   roll_stale(roll *, int from, int to);
int    roll_ask(roll *, int *from, int *to);                /* the next strip to ask for: its number, or 0 */
int    roll_filled(roll *, int id);                         /* 1: the strip that was asked for */
int    roll_has(const roll *, int row);                     /* it is in the ring, and the app is not painting over it just now */
int    roll_ready(const roll *);                            /* everything he should see is there */
int    roll_landed(roll *, double now);                     /* a finger comes down. 1: it stopped a run, so it presses nothing */
void   roll_drag(roll *, int y, int begins);
void   roll_lift(roll *, double now, double speed);         /* speed of the paper, dots per ms */
void   roll_to(roll *, int place);
enum { ROLL_STILL, ROLL_ROWS, ROLL_MOVED };
int    roll_step(roll *, double now, int *from, int *to);   /* ROLL_ROWS: only rows from .. to look different; ROLL_MOVED: the whole window */
int    roll_rests(const roll *);
double roll_next(const roll *);                             /* when roll_step() is due, 1e18 = not before something happens */
#endif
