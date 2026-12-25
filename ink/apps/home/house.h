/* house.h: Home's drawings and what moves in them. They come out of design/inkos/home (home.sh), one file for each way to hold the Kindle, and one more pair for a day with clothes of
 * its own. Nothing here knows Ink or the time: home.c says what time it is, and calls house_step() once for each picture, HOUSE_MS apart.
 * There are two pages: `page` is where the pictures are put together, `out` is what he sees; so only what really changed is sent. */
#ifndef HOME_HOUSE_H
#define HOME_HOUSE_H
#include <stdint.h>
#include "../../box.h"
enum { HOUSE_DOTS = 1072 * 1448, HOUSE_MS = 167, HOUSE_BAR = 40 };
enum { WEB, SONNET, BOOKS, NOTES, TERMINAL, FILES, SETTINGS, SIGN, SKY, DATE, SKETCH, CLOCK, VIDEO, ILLUSIONS, DIGGER, LADDER, ROOMS }; /* SIGN to DATE: around the house; SKETCH and after: under it */
enum { HS_GLOBE, HS_GEARS, HS_ROBOT, HS_READER, HS_DRAWER, HS_PENCIL, HS_SCREEN, HS_RUNNER, HS_WAVE, HS_BUILDER, HS_DIG, HS_FINDS, HS_CLIPS, HS_SLEEPER = HS_CLIPS, HS_BUILD, HS_CHANGE };
enum { PAGE_DAY, PAGE_NIGHT, PAGE_CELLAR, PAGES };
enum { CLOCK_NONE, CLOCK_STANDS, CLOCK_PIECES };  /* how house_draw() leaves the clock: in pieces is the picture after waking */
enum { BY_ROPE, FALLS, BY_HAND };                 /* how the minute changes: a builder with a rope; it falls from the sky; piece by piece */
enum { FINDS = 4 };
typedef struct { signed char digit, stands; short up; } house_digit; /* stands: how many of its pieces, 9 all, -1 none; up: so many dots above its place */
typedef struct {
    const uint8_t *file; long size;           /* the drawing, mapped; 0: there is none */
    const int32_t *n, *room, *digit, *pile, *clip[HS_CLIPS];
    int w, h, digits;
    int where, count, piled, found;           /* which page; how many digits; what lies there instead of them; what the digger has found: 0 nothing */
    house_digit at[4], was[4];                /* the clock now; and before the minute that is just changing */
    int change, late;                         /* how it changes; the pictures a digit waits for the one before it */
    int step, until, plans, last;             /* the next picture; the programme ends before this one, 0: all is still; the piece that moved last by itself */
    struct { int what, at; } plan[12];
    uint64_t eight[256];                      /* 8 dots out of one byte */
    uint8_t page[HOUSE_DOTS], out[HOUSE_DOTS];
} house;
int  house_open(house *, const char *file, int w, int h); /* 0, or -1: then house_draw() gives rooms without pictures, so that he can still go everywhere */
int  house_time(house *, int hour, int minute); /* 1: another time than before; 2: it has more digits or fewer. Nothing is drawn yet */
void house_draw(house *, int page, int clock);/* without date and bar (words.c). Nothing moves afterwards */
void house_date(const house *, int *middle, int *foot);
int  house_seconds(const house *, int *x, int *foot); /* where the small seconds are written; 0: nowhere */
void house_ground(house *, box);              /* the empty page there; x and w: whole bytes */
box  house_room(const house *, int room);
int  house_hit(const house *, int x, int y);  /* which room of this page, -1: none */
box  house_lamp(const house *, int room);     /* what turns dark while he presses it; empty: nothing */
void house_come(house *, int waking);         /* he comes Home: everything moves once, within ten seconds */
void house_minute(house *, unsigned any);     /* house_time() said 1 and the old time still stands there: the new one is put up before his eyes */
int  house_piece(house *, unsigned any);      /* now and then one piece, never the same twice in a row */
void house_play(house *, int what);           /* this one now */
void house_find(house *, int what);           /* it lies beside the digger from now on: 1 to FINDS */
int  house_step(house *, box changed[24]);    /* the next picture; how many boxes changed. until is 0 after the last one */
box  house_out(house *, box);                 /* brings this part of `page` to `out`. Returns what of it changed */
#endif
