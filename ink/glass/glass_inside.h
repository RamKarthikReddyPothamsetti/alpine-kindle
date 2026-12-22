/* glass_inside.h: what the parts of glass share. The parts, from the bottom up:
 *   glass_rules.c   which refresh takes a dot from what it is to what it should be
 *   glass_send.c    what the driver holds, and what may be sent to it when
 *   glass_dots.c    rows of dots: everything that looks at single bytes
 *   glass_jobs.c    what is not finished yet, and what is worn out
 *   glass.c         what the other programs call */
#ifndef INK_GLASS_INSIDE_H
#define INK_GLASS_INSIDE_H
#include "glass.h"

/* What a dot is now. Even: finished, one of 16 shades (the display's own numbers). Odd: the ink is not where the driver
 * believes it is.
 *
 *   state                    driver believes   how the ink got there; what may take it on
 *   0, 30    black, white    0, 30             all its pushes; everything
 *   10, 20   soft greys      10, 20            by DU4, 11 and 17 pushes from black; DU4 and our own waveform
 *   2 to 28  picture greys   2 to 28           by GL16 or GC16; DU, DU4 and GL16. Never 10 or 20: GL16 counts 15 and 19
 *                                              pushes for those, not 11 and 17, so one number would mean two shades.
 *                                              Pictures mix them from their neighbours
 *   PALE     fast            0, 30             by A2: 9 pushes of 21, but the driver believes it is done; A2 (back), or
 *                                              finishing
 *   HALF     half finished   0, 30             by the first of two finishing steps; the second one
 *   FAST     fast, dark page 2, 28             by our own waveform; only that
 *   UNKNOWN                  anything          after opening, or when a refresh failed; GC16, full: it passes through
 *                                              black and white */
enum state {
    BLACK = 0, DARK = 10, LIGHT = 20, WHITE = 30,
    PALE_BLACK = 1, FAST_BLACK = 3, HALF_BLACK = 5, UNKNOWN = 15, HALF_WHITE = 25, FAST_WHITE = 29, PALE_WHITE = 31
};
static inline int is_light(int shade) { return shade >= 16; }
static inline int is_unfinished(int state) { return state & 1; }
static inline int is_soft(int shade) { return shade == DARK || shade == LIGHT; }
static inline int is_text(int shade) { return shade % 10 == 0; }           /* one of the four shades of DU4 */

/* The refreshes, in the order in which one round sends them. A dot that one of them leaves half way must not be taken
 * on by a later one of the same round: therefore FINISH2 comes before FINISH. */
enum pass { INIT, GL16, DU4, DU, SETTLE, FAST, FINISH2, FINISH, NONE };
/* Why a dot is looked at: its page rests; it rests after moving; it is about to move. */
enum why { AT_REST, AFTER_MOVING, BEFORE_MOVING };

/* The display's modes by the driver's numbers. OWN is a free place in the display's table, for a waveform of our own. */
enum { MODE_DU = 1, MODE_GC16 = 2, MODE_A2 = 4, MODE_GL16 = 5, MODE_DU4 = 7, MODE_OWN = 8 };
/* The driver picks the pushes by mode and temperature. We may tell it another temperature than the real one, to get
 * other pushes. */
typedef struct { int mode, told; } glass_wave;

/* Bits of glass.greys. */
enum { SOFT_GREYS = 1, PICTURE_GREYS = 2 };

static const box SCREEN = {0, 0, GLASS_W, GLASS_H};
static inline double glass_now(const glass *g) { return g->out.now(g->out.me); }
static inline int area(box b) { return b.w * b.h; }
static inline int overlap(box a, box b) { return !box_empty(box_cut(a, b)); }
static inline int inside(box in, box out) {
    box c = box_cut(in, out);
    return c.w == in.w && c.h == in.h;
}
/* The driver joins boxes that only touch, too. */
static inline int touching(box a, box b) {
    return !box_empty(b) && overlap((box){a.x - 1, a.y - 1, a.w + 2, a.h + 2}, b);
}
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
/* One step of finishing pale dots. A2 changes the driver's belief to one of these two greys (without a push), and
 * from there DU, told this temperature, has exactly the pushes that are missing. */
typedef struct { int told, white, black; } glass_finish;
const glass_finish *glass_finish_of(const glass *, int pass);
glass_wave glass_wave_of(const glass *, int pass);
int glass_frames(const glass *, glass_wave);            /* how long it moves the ink, in frames of the display */
/* takes over a new temperature or way to move, if nothing is unfinished */
void glass_set_rules(glass *);

/* ---- glass_send.c ---- */
/* the cells marked for this pass become at most 8 boxes; empties the cells */
int glass_boxes(glass *, int pass, box b, box out[8]);
int glass_held(const glass *);                          /* how many refreshes the display holds now */
/* call it before dots are written for a refresh of this kind */
void glass_driver_ready(glass *, glass_wave);
/* until when such a refresh has to wait; 0: it may go now */
double glass_blocked(glass *, box, glass_wave, int may_follow);
/* behind: the refresh this one has to follow, 0: none. 0: it failed */
int glass_send(glass *, box, glass_wave, int full, unsigned behind);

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
} glass_tally;
void glass_keep(glass *, glass_page, box);              /* notes what the page wants */
glass_tally glass_scan(glass *, box, int why);          /* which refresh does each dot need? Marks the cells */
void glass_fast_rows(glass *, glass_page, box);         /* writes the dots of a fast refresh; marks the cells */
void glass_pass_rows(glass *, box, int why, int pass);  /* writes the dots of any other refresh */
void glass_detour_rows(glass *, box, int why, int pass);/* writes the greys that begin a finishing */

/* ---- glass_jobs.c ---- */
glass_job glass_take_job(glass *, int i);
void glass_add_job(glass *, box, int moved, double due);
void glass_put_back(glass *, glass_job);
void glass_lost(glass *, box);                          /* a refresh failed: nobody knows now what is there */
int glass_paint(glass *, box, int why, int pass, int full);      /* 0: it failed, and the box is lost */
/* one round for a part that rests. When to come back; 0: it is finished */
double glass_settle(glass *, glass_job *);
double glass_flash_time(const glass *);                 /* 1e18: no flash is due */
#endif
