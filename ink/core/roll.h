/* roll.h: a paper that scrolls. Ink moves it; the app only fills the ring (wire.h) with the rows Ink asks for. Numbers only: no clock, no dots, no socket.
 *
 *            0 ........ lo ===== top [ what he sees ] ======= hi ........ rows
 *                       the rows that are in the ring: 3 screens at most (wire_ring)
 *
 * One question to the app at a time, the most urgent one first: what he should see now, rows that changed, what comes next the way he goes, a little
 * behind him. So a slow app never works on rows nobody needs any more.
 *
 * Rows that are not there yet: an app that paints gets ROLL_PAINTS more ms, so that nothing blinks. After that a finger moves the paper all the same,
 * and what is missing is empty until it comes: a page must never stick to the glass while he pulls. A page that runs by itself waits for its rows where
 * it is, ROLL_WAITS at most, and goes on with the speed it had. A new page comes
 * with all its rows; if the app does not have them, after the same time with those that are there. */
#ifndef INK_ROLL_H
#define INK_ROLL_H
#include "../box.h"
#include "coast.h"

enum { ROLL_MS = 143, ROLL_STRIP = 400, ROLL_CARRY = 300, ROLL_PAINTS = 60, ROLL_WAITS = 1000 }; /* a step every 143 ms: his pick, the whole window 7 times a second. ROLL_CARRY: quick swipes one after the other go faster */

typedef struct roll {
    box window;
    int rows;
    double at;                 /* where it should stand: the finger's or the run's place */
    int top, seen;             /* the first row he sees; it has been shown at all */
    int lo, hi;                /* in the ring */
    int old_lo, old_hi;        /* in the ring, but the app says they look different now */
    int ask_lo, ask_hi, ask_id, ids; /* asked for; ask_id 0: nothing is */
    int dry_up, dry_down;      /* the app has said that it does not have the rows above lo, below hi yet; nobody asks again until it says that something came */
    int none;                  /* it had not one row of a whole window. While he goes on over what is empty it is asked again with each step, not at every place in between */
    int new_lo, new_hi;        /* came since the last look */
    int finger, way;           /* a finger moves it; 1 down the paper, -1 up */
    int hand;                  /* he has set it in motion, and it has not come to rest since: it moves, and does not leap to a place it was sent to */
    double anchor, next;       /* paper place + finger's y; when the next step may be shown */
    double stuck;              /* since when a run waits for rows; 0: it does not */
    coast run;
    int ends;                  /* it rests only where it begins and where it ends, as two pages one below the other */
    double carry, landed;      /* the speed a landing finger stopped, and when */
} roll;

void   roll_paper(roll *, box window, int rows, int place, int all_new); /* place -1: stay where it is, also while it runs; but on a page that has been turned it stands */
void   roll_stale(roll *, int from, int to);
int    roll_ask(roll *, int *from, int *to);                /* the next strip to ask for: its number, or 0 */
int    roll_filled(roll *, int id);                         /* 1: the strip that was asked for */
void   roll_part(roll *, int id, int from, int to);         /* only these rows of it are there (none: 0, 0). The app says roll_stale() for the others when they come */
int    roll_has(const roll *, int row);                     /* it is in the ring, and the app is not painting over it just now */
int    roll_ready(const roll *);                            /* everything he should see is there */
int    roll_landed(roll *, double now);                     /* a finger comes down. 1: it stopped a run, so it presses nothing */
void   roll_drag(roll *, int y, int begins);
void   roll_lift(roll *, double now, double speed);         /* speed of the paper, dots per ms */
void   roll_to(roll *, int place);
void   roll_run(roll *, double now, int place, double speed); /* it goes there before his eyes and comes to rest there; speed: what it has now, 0: none */
void   roll_by(roll *, int dots);                           /* the wheel of a mouse: as a finger that goes so far; roll_lift() when it rests */
enum { ROLL_STILL, ROLL_ROWS, ROLL_MOVED };
int    roll_step(roll *, double now, int *from, int *to);   /* ROLL_ROWS: only rows from .. to look different; ROLL_MOVED: the whole window */
int    roll_rests(const roll *);
int    roll_end(const roll *);                              /* where it comes to rest, as far as is known now */
double roll_next(const roll *);                             /* when roll_step() is due, 1e18 = not before something happens */
#endif
