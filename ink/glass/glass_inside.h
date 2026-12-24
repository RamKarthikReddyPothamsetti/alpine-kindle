/* glass_inside.h: what the parts of glass share. The parts, from the bottom up:
 *   glass_rules.c   which refresh takes a dot from what it is to what it should be
 *   glass_send.c    what the driver holds, and what may be sent to it when
 *   glass_dots.c    rows of dots: everything that looks at single bytes
 *   glass_jobs.c    what is not finished yet, and what is worn out
 *   glass_film.c    a rectangle that never rests
 *   glass.c         what the other programs call */
#ifndef INK_GLASS_INSIDE_H
#define INK_GLASS_INSIDE_H
#include "glass.h"

/* What a dot is now. Even: it is clean, one of 16 shades (the display's own numbers). Odd: it looks black or white, but the ink lacks
 * pushes, so what was there before may show.
 *
 *   state                    driver believes   how the ink got there; what may take it on
 *   0, 30    black, white    0, 30             all its pushes; everything
 *   10, 20   soft greys      10, 20            by DU4, 11 and 17 pushes from black; DU4 and our own waveform
 *   2 to 28  picture greys   2 to 28           by GL16 or GC16; DU4 and GL16. Never 10 or 20: GL16 counts 15 and 19 pushes for
 *                                              those, not 11 and 17, so one number would mean two shades. Pictures mix them from
 *                                              their neighbours
 *   PALE     fast            0, 30             the last pushes went the right way, at least as many as A2 has: 9 of 21. The driver
 *                                              believes that is all; A2, DU4, or finishing
 *   TOLD     to be finished  a grey            a PALE one of which the driver was told that it is a grey. From there DU has as many
 *                                              pushes that way as are missing, or more; that, or DU4
 *   HALF, LAST                                 below 9 degrees that has to be done twice: PALE and TOLD of the second time
 *   FAST     fast, dark page 2, 28             by our own waveform; only that
 *   UNKNOWN                  anything          after opening, or when a refresh failed; GC16, full: it passes through
 *                                              black and white */
enum state {
    BLACK = 0, DARK = 10, LIGHT = 20, WHITE = 30,
    PALE_BLACK = 1, FAST_BLACK = 3, HALF_BLACK = 5, TOLD_BLACK = 7, LAST_BLACK = 9, UNKNOWN = 15,
    LAST_WHITE = 21, TOLD_WHITE = 23, HALF_WHITE = 25, FAST_WHITE = 29, PALE_WHITE = 31
};
static inline int is_light(int shade) { return shade >= 16; }
static inline int is_unfinished(int state) { return state & 1; }
static inline int is_told(int state) { return state == TOLD_BLACK || state == TOLD_WHITE || state == LAST_BLACK || state == LAST_WHITE; }
static inline int is_soft(int shade) { return shade == DARK || shade == LIGHT; }
static inline int is_text(int shade) { return shade % 10 == 0; }           /* one of the four shades of DU4 */

/* The refreshes, in the order in which one round sends them: what one of them leaves is never something that a later one takes on. Only
 * TELL would, if a dot is still pale after the others (glass_tally.pale); then it waits for the next round. */
enum pass { INIT, GL16, SETTLE, DU4, FAST, FINISH, TELL, NONE };
/* Why a dot is looked at: its page rests; it rests after moving; it is about to move. */
enum why { AT_REST, AFTER_MOVING, BEFORE_MOVING };

/* The display's modes by the driver's numbers. OWN is a free place in the display's table, for a waveform of our own. */
enum { MODE_DU = 1, MODE_GC16 = 2, MODE_A2 = 4, MODE_GL16 = 5, MODE_DU4 = 7, MODE_OWN = 8 };

/* glass.open: a cell that the fast mode has drawn. Its wear is counted once, when it is finished. */
enum open { FINISHED, OPEN, COUNTED };

/* Bits of glass.greys. */
enum { SOFT_GREYS = 1, PICTURE_GREYS = 2, TOLD_DOTS = 4 };      /* TOLD_DOTS: the driver believes that they are grey, so A2 cannot move them either */

static const box SCREEN = {0, 0, GLASS_W, GLASS_H};
static inline double glass_now(const glass *g) { return g->out.now(g->out.me); }
static inline int area(box b) { return b.w * b.h; }
static inline int overlap(box a, box b) { return !box_empty(box_cut(a, b)); }
static inline int inside(box in, box out) {
    box c = box_cut(in, out);
    return c.w == in.w && c.h == in.h;
}
/* So long after the call the driver has read the dots and the ink begins to move: ms, measured from 16 x 16 dots to the whole screen. */
static inline double glass_reading(box b) { return 14 + 5.0 * area(b) / area(SCREEN); }
/* The driver joins boxes that only touch, too. */
static inline int touching(box a, box b) {
    return !box_empty(b) && overlap((box){a.x - 1, a.y - 1, a.w + 2, a.h + 2}, b);
}
/* A film that plays never stands still. So no box may cover it, for it would wait for ever; also while the film pauses, for it may go
 * on at any time. What only touches one that plays is not finished until it pauses: finishing waits in the driver, and the film would have
 * to stop for it. */
enum { FILM_PAUSES = 1000 };    /* ms: so long after its last picture it stands. If it goes on just while something is finished, it is 0.3 s late */
static inline int has_film(const glass *g, box b) { return g->film.on && overlap(b, g->film.b); }
static inline int beside_film(const glass *g, box b) { return g->film.on && glass_now(g) < g->film.heard + FILM_PAUSES && touching(b, g->film.b); }
/* How many dots too many the join of two boxes has; -1: they overlap. */
static inline int growth(box a, box b) { return overlap(a, b) ? -1 : area(box_join(a, b)) - area(a) - area(b); }
static inline box cell_box(int r, int c) {
    return box_cut(SCREEN, (box){c * GLASS_CELL_W, r * GLASS_CELL_H, GLASS_CELL_W, GLASS_CELL_H});
}
static inline box place_box(int r, int c) {
    return box_cut(SCREEN, (box){c * GLASS_PLACE, r * GLASS_PLACE, GLASS_PLACE, GLASS_PLACE});
}
/* All cells (or places) that a box touches. */
#define FOR_GRID(b, r, c, w_, h_) \
    for (int r = (b).y / (h_); r * (h_) < (b).y + (b).h; r++) \
        for (int c = (b).x / (w_); c * (w_) < (b).x + (b).w; c++)
#define FOR_CELLS(b, r, c) FOR_GRID(b, r, c, GLASS_CELL_W, GLASS_CELL_H)
#define FOR_PLACES(b, r, c) FOR_GRID(b, r, c, GLASS_PLACE, GLASS_PLACE)

/* ---- glass_rules.c ---- */
/* How pale dots are finished. A2 changes the driver's belief to one of these two greys (without a push), and from there DU, told this
 * temperature, has the pushes that are missing, and none the other way. */
typedef struct { int told, white, black, twice; } glass_finish;
glass_wave glass_wave_of(const glass *, int pass);
int glass_frames(const glass *, glass_wave);            /* how long it moves the ink, in frames of the display */
/* takes over a new temperature or way to move, if nothing is unfinished */
void glass_set_rules(glass *);

/* ---- glass_send.c ---- */
/* The cells marked for this pass become at most 8 boxes; empties the cells. Around: in the whole screen, no box covers a cell of
 * glass.avoid or lies beside another, and *left becomes 1 if some marked cells are in none. */
int glass_boxes(glass *, int pass, box b, box out[8]);
int glass_boxes_around(glass *, int pass, box out[8], int *left);
int glass_held(const glass *);                          /* how many refreshes the display holds now */
double glass_read_by(const glass_run *);                /* when the driver must have read its dots; not later if they have been asked for */
/* Until when the driver may still hold it back; what comes until then would be joined with it. Later its dots have been read, and it is a
 * refresh under way like any other. */
double glass_held_until(const glass *, const glass_run *);
/* call it before dots are written for a refresh of this kind */
void glass_driver_ready(glass *, glass_wave);
void glass_forget(glass *);                             /* those that are done; asks the display, not only the clock */
/* until when such a refresh has to wait; 0: it may go now */
double glass_blocked(glass *, box, glass_wave, int may_follow);
int glass_send(glass *, box, glass_wave, int full);     /* 0: it failed */
double glass_still_at(const glass *, box);              /* when everything under this box will stand still; 0: it does */

/* ---- glass_dots.c ---- */
typedef struct {
    const uint8_t *dots;                                /* 0: what is wanted is known already */
    int stride;
    enum look look;
} glass_page;
typedef struct {
    int count[GLASS_PASSES];
    int turned;                                         /* dots that go from light to dark or back */
    int more;                                           /* another round is needed */
    int pale;                                           /* some dots will be pale after this one */
} glass_tally;
void glass_keep(glass *, glass_page, box);              /* notes what the page wants */
int glass_greys_in(const glass *, box);                 /* bits as in glass.greys: what is there now */
void glass_loosen(glass *, box);                        /* until the next glass_keep() no soft grey may stay */
/* Which refresh does each dot need? Marks the cells. With page.dots it first notes what the page wants, and the dots of the pass `take` are
 * written at once (NONE: none): each walk over the whole screen takes the Kindle about 10 ms. */
glass_tally glass_scan(glass *, glass_page, box, int why, int take);
void glass_fast_rows(glass *, glass_page, box);         /* writes the dots of a fast refresh; marks the cells */
void glass_pass_rows(glass *, box, int why, int pass);  /* writes the dots of any other refresh, if that is not done yet */

/* ---- glass_jobs.c ---- */
glass_job glass_take_job(glass *, int i);
void glass_add_job(glass *, glass_job);
double glass_rest_time(const glass *);
void glass_touch(glass *, box, int drawn);              /* something moves there now; drawn: the fast mode has drawn it */
void glass_half_worn(glass *);
double glass_finish_time(const glass *);                /* when the next cells want to be finished; 1e18: none */
int glass_unfinished(const glass *, box);
void glass_finish_round(glass *);                       /* finishes what has rested long enough */
void glass_lost(glass *, box);                          /* a refresh failed: nobody knows now what is there */
int glass_send_pass(glass *, box, int why, int pass, int full);  /* 0: it failed, and the box is lost */
int glass_paint(glass *, box, int why, int pass, int full);      /* its dots, then the refresh */
/* one round for a part that rests; page: its text, if that is not in `want` yet. When to come back; 0: it is finished */
double glass_settle(glass *, glass_page, glass_job *);
double glass_flash_time(const glass *);                 /* 1e18: no flash is due */
#endif
