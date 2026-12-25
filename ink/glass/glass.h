/* glass: the only part that knows the display. Give it a page and say what is on it. It picks the display's modes,
 * sends only what changed, finishes what the fast modes began, and flashes when that is due. How it works: README.md.
 * Not for two threads at once. No memory is taken; the struct itself is 3 MB, so make it static. */
#ifndef INK_GLASS_H
#define INK_GLASS_H
#include <stdint.h>
#include "../box.h"

#ifndef GLASS_W             /* the tests use a small display */
#define GLASS_W 1072
#define GLASS_H 1448
#define GLASS_CELL_W 64     /* changes are gathered in cells of this size, then joined to boxes */
#define GLASS_CELL_H 32
#define GLASS_PLACE 256     /* wear is counted in squares of this size */
/* two boxes become one when that adds fewer dots than this: a refresh of its own costs as much */
#define GLASS_JOIN 48000
#endif

enum {
    GLASS_CHANGES = 12,     /* after this many changes of a place, the next new page comes with a flash */
    GLASS_CHANGES_DARK = 6, /* dark pages show old letters sooner (a guess) */
    /* ms without movement until a dark page is settled: that takes 0.14 s, and up to 0.7 s where something went there and back */
    GLASS_REST_OWN = 600,
    GLASS_REST_A2 = 1000,   /* the same for a light page: that takes 0.4 to 0.7 s, and his next swipe would have to wait for it */
    GLASS_REST_ARROW = 3500, /* where an arrow went: not while he uses it, for it would have to wait those 0.35 s */
    GLASS_AGAIN = 450,      /* what changes for the third time within so long moves: pictures come five times a second or more, a man opens two pages in half a second at best */
    GLASS_QUIET = 1000,     /* ms without movement before a flash that was asked for */
};

/* What is on the page: text (four greys), a picture (16 greys), a film (black and white), something under a
 * finger, which must be fast, or the arrow of a mouse, a small thing in black and white that goes over all of these. */
enum look { LOOK_TEXT, LOOK_PICTURE, LOOK_FILM, LOOK_PRESS, LOOK_ARROW };

/* The way to the display. glass_fb.c has the real one, glass_sim.c a pretend one. */
typedef struct {
    void *me;
    /* puts w dots, one byte each, into the frame buffer */
    void (*row)(void *me, int x, int y, int w, const uint8_t *codes);
    /* asks for a refresh; returns its number, 0: it failed */
    unsigned (*send)(void *me, box b, int mode, int full, int told_degrees);
    /* returns when the driver has read the dots of that refresh */
    void (*taken)(void *me, unsigned marker);
    /* ms of a steady clock */
    double (*now)(void *me);
    /* returns when the ink of that refresh stands still */
    void (*done)(void *me, unsigned marker);
    /* a row as it lies in the frame buffer; may be 0: nobody can read there */
    const uint8_t *(*lies)(void *me, int y);
} glass_out;

/* ---- the inside; only for glass_*.c and the tests ---- */
#define GLASS_COLS ((GLASS_W + GLASS_CELL_W - 1) / GLASS_CELL_W)
#define GLASS_ROWS ((GLASS_H + GLASS_CELL_H - 1) / GLASS_CELL_H)
#define GLASS_PCOLS ((GLASS_W + GLASS_PLACE - 1) / GLASS_PLACE)
#define GLASS_PROWS ((GLASS_H + GLASS_PLACE - 1) / GLASS_PLACE)
/* PLACES: so many refreshes the display moves at once. RUNS: so many we keep in mind */
enum { GLASS_JOBS = 8, GLASS_PLACES = 16, GLASS_RUNS = 32, GLASS_PASSES = 7 };

/* What changed in a cell: from, to (not included), and how many dots. */
typedef struct { int x0, y0, x1, y1, n; } glass_cell;

/* A part of the screen that waits for its newest picture. Whatever comes for the same place meanwhile goes with it, so
 * nothing overtakes it. */
typedef struct {
    box b;
    double due;             /* when to go on with it */
    int fast;               /* in the fast mode; 0: a page that is drawn clean at once */
    box page;               /* this part of it is a new page whose wear is not counted yet: a flash may come with it */
} glass_job;

/* A refresh under way. */
typedef struct {
    box b;
    int mode, full, told;
    int round;              /* the round it was sent in: one round never sends a dot twice */
    int waits;              /* some of its dots were still moving, so the driver holds it back */
    int unread;             /* the driver may not have read its dots yet */
    unsigned marker;
    double end, length;     /* when it should be done, and how long it moves the ink */
    double sent, start;     /* start: when the dots that had to wait should begin to move */
} glass_run;

/* The driver picks the pushes by mode and temperature. We may tell it another temperature than the real one, to get
 * other pushes. */
typedef struct { int mode, told; } glass_wave;

/* A rectangle with a film (glass_film.c). */
typedef struct {
    box b;
    int fields, on;                             /* on: nothing else has been drawn there since */
    glass_wave wave;
    int known, slot, owed;                      /* known: bits, whose `have` is right; owed: dots had to wait */
    double end[4];                              /* when each field (or one of the last four whole pictures) stands still */
    unsigned marker[4];                         /* and its refresh */
    double heard;                               /* the last picture that came, also one that was too soon */
    uint8_t have[GLASS_W * GLASS_H / 8];        /* the dots that are there, field after field, 1: black */
    uint8_t moves[4][GLASS_W * GLASS_H / 8];    /* whole pictures: which dots each of the last four turns */
} glass_film_state;

typedef struct {
    glass_out out;
    int pushes;                                 /* our own waveform: how many pushes it has; 0: not loaded */
    int own;                                    /* our own waveform is in use now (dark pages) */
    int told, warm;                             /* the temperature the driver is told now; what it would be told */
    int degrees;                                /* what it really is */
    /* [why][state][wanted]: which refresh takes the dot on, and its state after that */
    uint8_t pass[3][32][32], next[3][32][32];
    uint8_t to_white[32], to_black[32];         /* the state after a fast refresh */
    uint8_t shine[32];                          /* the byte a state has in the frame buffer */
    glass_job job[GLASS_JOBS];
    int jobs;
    /* What the fast mode has drawn, cell by cell: not finished yet, and when something last moved there. */
    uint8_t open[GLASS_ROWS][GLASS_COLS];       /* 0: finished; enum open */
    double touched[GLASS_ROWS][GLASS_COLS];
    double finish_at;                           /* one round of finishing after the other: not before then */
    double paged[GLASS_ROWS][GLASS_COLS][2];    /* when something new that rests came there last, and the time before that */
    uint8_t avoid[GLASS_ROWS][GLASS_COLS];      /* cells that move: the boxes of this round go around them */
    glass_run run[GLASS_RUNS];
    int runs, round;
    unsigned last;                              /* the last refresh sent ... */
    int last_mode, last_told;                   /* ... and how */
    box unknown;                                /* here nobody knows what the ink shows */
    box flash;                                  /* somebody asked for a flash here */
    box old;                                    /* worn out: the next new page comes with a flash */
    int dark, dark_new;                         /* dark mode; it was switched, and no page has come since */
    double moved;                               /* the last movement */
    int worn[GLASS_PROWS][GLASS_PCOLS];         /* dots changed since the last flash */
    uint8_t greys[GLASS_ROWS][GLASS_COLS];      /* cells that may hold greys the fast mode cannot move */
    glass_cell cell[GLASS_PASSES][GLASS_ROWS][GLASS_COLS];
    uint8_t want[GLASS_H][GLASS_W];             /* what the page wants, as shades 0 to 30 */
    uint8_t state[GLASS_H][GLASS_W];            /* what is there: enum state in glass_inside.h */
    uint8_t line[GLASS_W];
    glass_film_state film;
} glass;

/* ---- what the others call ---- */
/* own_pulses: how many pushes our own waveform has that is loaded into the display (10 to 17); it is used on dark
 * pages. 0: none, all moves in A2. Another number counts as 0, and -1 is returned. */
int glass_open(glass *, const glass_out *, int own_pulses);
/* Right after it and glass_warm(), when another program had the display and ended in good order, and all it sent stands still: what it left there is what the frame buffer says, so the next page needs
 * no flash. 0: there are greys, and nobody knows how they were made. Then all is as if it had not been called. */
int glass_found(glass *);
/* page: its top left dot. changed: where it may be new, in the page's dots. moving: more pictures follow at once. Those go out in the
 * fast mode and are finished when it has been still for a moment. A page that rests is clean at once. */
void glass_show(glass *, const uint8_t *page, int stride, box changed, enum look, int moving);
/* The same for a page with different things on it: boxes that lie side by side and together make one. */
typedef struct { box b; enum look look; } glass_part;
void glass_show_parts(glass *, const uint8_t *page, int stride, const glass_part *, int n, int moving);
double glass_stands(const glass *, box);        /* when all that is under way in this box stands still; 0: it does */
double glass_next(const glass *);               /* when it wants glass_turn(); 1e18: never */
void glass_turn(glass *);                       /* finishes what rests, flashes what somebody asked for */
double glass_waits(const glass *, box);         /* a picture for this place could not go to the display yet: when it can. 0: none waits */
void glass_hold(glass *, box);                  /* his finger is on the page there: what moved is not finished yet, for it may go on */
/* the whole screen, as soon as everything stands still. Call it after waking, too */
void glass_flash(glass *);
void glass_anew(glass *, box);                  /* what is shown there next comes with a flash of its own, wherever it differs or not */
void glass_warm(glass *, int degrees);          /* what the sensor says; 99: there is no sensor */
/* say it before the first dark (or light) page: that moves in another way */
void glass_dark(glass *, int on);

/* ---- a film (glass_film.c) ----
 * One picture of a film at b (its width a multiple of 16, its height of 2), at any speed: 1 bit for a dot, 1 is black, the
 * left one highest, no gaps between the rows. fields: 4, then `field` says which quarter of the dots it has (one of each
 * 2 x 2: top left, bottom right, top right, bottom left), and they come in this order; or 1, all of them.
 * 0: it is on its way. Above 0: too soon; when to come again, with this one or a newer one. -1: no such box.
 * The page must have been there before, and whatever else is shown over the box interrupts the film for a moment. */
double glass_film(glass *, box b, int fields, int field, const uint8_t *bits);
double glass_film_ms(const glass *, box);       /* how long one refresh of this box needs now: four pictures go into this time */
int glass_film_owes(const glass *);             /* a whole picture left dots out that still moved: show it again */
void glass_film_end(glass *);                   /* no more: its place is flashed when all is quiet */

/* ---- the real display (glass_fb.c) ---- */
typedef struct {
    int fd, pitch;
    unsigned marker;
    uint8_t *map, *top;
    unsigned long size;
} glass_fb;
int glass_fb_open(glass_fb *, glass_out *);     /* 0, or -1 if this is not a display it knows */
void glass_fb_close(glass_fb *);                /* before another program draws */
int glass_fb_degrees(void);                     /* the display's sensor, 99: none. Asking once a minute is enough */
#endif
