/* mouse.h: the mouse of his computer is a finger (MOUSE.md says what it meets). Its button down, moved and up is the raw finger TOUCH_MOUSE at the tip of an arrow,
 * so all of Ink and every app works with it without knowing. The arrow lies over everything and is never part of the page: view.c lays it into the dots that go
 * to the display, and takes it out again. */
#ifndef INK_MOUSE_H
#define INK_MOUSE_H
#include "../kit/kit.h"
#include "../touch/touch.h"
#include "roll.h"
struct ink;
enum { MOUSE_UP, MOUSE_PRESS, MOUSE_HOLDS, MOUSE_LEFT, MOUSE_BYTES = 11 }; /* the message: line/PROTOCOL.md */
typedef struct {
    double x, y;                    /* the tip, in dots of the glass, whichever way the page lies */
    int on, been;                   /* he shall see it; it has a place already */
    int shown, sx, sy;              /* the glass has it, here (dots of the glass) */
    double last, next;              /* the last sign of the mouse; when the glass can take the arrow at its new place */
    double heard, behind;           /* when the newest message happened, by our clock; our clock less that of the computer, at the best */
    double shift;                   /* a press that came late is moved to now, and all of it with it: so it is as long as it was */
    int steps, waits; gesture step; /* steps of a drag told in this turn; the newest one, which was not */
    struct { roll *paper; int drags; double part, until; gesture at; } wheel; /* what it moves: a paper, or by a drag the app; the part of a dot that is left; when it has come to rest */
    uint8_t under[KIT_ARROW_W * KIT_ARROW_H];
} mouse;
void   mouse_hears(struct ink *, const uint8_t *, int n);   /* a message of the line */
void   mouse_gone(struct ink *);                            /* the line, the switch, the page: nothing goes on */
void   mouse_yields(struct ink *);                          /* a real finger lands: it wins */
int    mouse_waits(struct ink *, const gesture *);          /* 1: this step of a drag is not told now, a newer one is coming */
int    mouse_holds(const struct ink *);                     /* its button is down ... */
double mouse_clock(const struct ink *, double now);         /* ... and then time goes on for its finger only with its messages */
void   mouse_turn(struct ink *, double now);                /* the arrow goes where the mouse is */
double mouse_next(const struct ink *);
void   mouse_lay(struct ink *, box);                        /* for view.c: this part goes to the display now. The arrow is laid into `screen` ... */
void   mouse_take(struct ink *);                            /* ... and taken out again */
int    mouse_seen(const struct ink *, int *x, int *y);      /* the glass has the arrow: its tip on the page as it lies now */
#endif
