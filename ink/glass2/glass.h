/* glass: the only part of Ink that knows the display. Give it a page and say what is on it; it picks the display's modes, sends only what
 * changed, finishes what the fast modes began, and flashes when that is due. Contract: ink/CONTRACT.md. How it works: glass.c.
 * Not for two threads at once. No memory is taken; the struct itself is 3 MB, so make it static. */
#ifndef INK_GLASS_H
#define INK_GLASS_H
#include <stdint.h>
#include "../box.h"
#ifndef GLASS_W            /* the tests use a small display */
#define GLASS_W 1072
#define GLASS_H 1448
#define GLASS_CELL_W 64    /* changes are gathered in cells of this size, then joined to boxes */
#define GLASS_CELL_H 32
#define GLASS_PLACE 256    /* "a place", for counting what wears it out */
#define GLASS_JOIN 48000   /* two boxes become one when that adds fewer dots than this: a refresh of its own costs as much */
#endif
enum { GLASS_CHANGES = 12,     /* a place gets a flash after this many changes (his: 12 for fast pages; to be set anew by his eyes) */
       GLASS_CHANGES_DARK = 6,                                             /* dark pages show old letters sooner (a guess) */
       GLASS_REST_OWN = 200,   /* ms without movement until it is settled: a dark page (0.14 s, nothing blinks) ... */
       GLASS_REST_A2 = 600,    /* ... and a light one (0.35 s; the time is that of desk/panel.h) */
       GLASS_QUIET = 1000 };   /* no flash until this long after the last movement */

enum look { LOOK_TEXT, LOOK_PICTURE, LOOK_FILM, LOOK_PRESS };
/* row: puts w dots (one byte each, ready to be copied) into the frame buffer. send: asks for a refresh, returns its number (0: it failed).
 * taken: comes back when the driver has read the dots of that refresh. done: comes back when the ink of that refresh stands still (at once if it does). */
typedef struct {
    void *me;
    void (*row)(void *me, int x, int y, int w, const uint8_t *codes);
    unsigned (*send)(void *me, box b, int mode, int full, int told_degrees);
    void (*taken)(void *me, unsigned marker);
    double (*now)(void *me);
    void (*done)(void *me, unsigned marker);
} glass_out;

#define GLASS_COLS ((GLASS_W + GLASS_CELL_W - 1) / GLASS_CELL_W)
#define GLASS_ROWS ((GLASS_H + GLASS_CELL_H - 1) / GLASS_CELL_H)
#define GLASS_PCOLS ((GLASS_W + GLASS_PLACE - 1) / GLASS_PLACE)
#define GLASS_PROWS ((GLASS_H + GLASS_PLACE - 1) / GLASS_PLACE)
enum { GLASS_JOBS = 8, GLASS_RUNS = 16, GLASS_PASSES = 9 };
typedef struct { int x0, y0, x1, y1, n; } glass_cell;                               /* what changed in a cell: from, to (not included), how many dots */
typedef struct { box b; double due; int fast, moved, counted; } glass_job;          /* a part that is not finished. fast: a moving picture that had to wait */
typedef struct { box b; int mode, full, told, round, waits, unread; unsigned marker; double end, length; } glass_run; /* a refresh under way. waits: some of its dots were still moving; unread: the driver may not have its dots yet */
typedef struct {
    glass_out out;
    int pushes, own, told, warm;                  /* our own pulses: how many; in use now; what the driver is told now; what it would be told */
    uint8_t pass[3][32][32], next[3][32][32];     /* [why][state][wanted]: which refresh takes the dot on, and what it is then */
    uint8_t to_white[32], to_black[32], shine[32];/* fast: the next state; the byte a state has in the frame buffer */
    glass_job job[GLASS_JOBS]; int jobs;
    glass_run run[GLASS_RUNS]; int runs, round;
    unsigned last; int last_mode, last_told;      /* the last refresh sent */
    box unknown, soft, flash;                     /* not known what is there; may hold greys the fast mode cannot move; to be flashed */
    int dark, dark_new; double moved;
    int worn[GLASS_PROWS][GLASS_PCOLS];
    glass_cell cell[GLASS_PASSES][GLASS_ROWS][GLASS_COLS];
    uint8_t want[GLASS_H][GLASS_W], state[GLASS_H][GLASS_W], line[GLASS_W + 16];
} glass;

int glass_open(glass *, const glass_out *, int own_pulses);   /* own_pulses: how many of our own the display has loaded (wave.py own 16), used on dark
                                                               * pages; 0: none, all moves in A2. Others than 10 to 17: 0 is taken and -1 returned */
void glass_show(glass *, const uint8_t *page, int stride, box changed, enum look, int moving);  /* page: its top left dot; changed: in the page's dots */
double glass_next(const glass *);                              /* when it wants glass_turn(), 1e18 = never */
void glass_turn(glass *);
void glass_flash(glass *);                                    /* the whole screen, as soon as everything stands still. Also: call it after waking */
void glass_warm(glass *, int degrees);                        /* what the sensor says; 99 = no sensor */
void glass_dark(glass *, int on);                             /* say it before you show the first dark (or light) page: it moves in another way */

/* The real display (glass_fb.c). Ends with glass_fb_close(), before another program draws. */
typedef struct { int fd, pitch; unsigned marker; uint8_t *map, *top; unsigned long size; } glass_fb;
int glass_fb_open(glass_fb *, glass_out *);                   /* 0, or -1 if this is not a display it knows */
void glass_fb_close(glass_fb *);
int glass_fb_degrees(void);                                   /* the display's sensor, 99 if there is none. Every 50 refreshes or once a minute is enough */
#endif
