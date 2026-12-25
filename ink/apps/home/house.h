/* house.h: Home's drawings and what moves in them. They come out of design/inkos/home (home.sh), one file for each way to hold the Kindle.
 * Nothing here knows Ink or the time: home.c says what time it is, and calls house_step() once for each picture, HOUSE_MS apart.
 * The house is longer than the screen, and scrolls. There are two pages: `page` is where the pictures are put together, `out` is what he sees; so only what really changed is sent. */
#ifndef HOME_HOUSE_H
#define HOME_HOUSE_H
#include <stdint.h>
#include "../../box.h"
enum { HOUSE_DOTS = 1072 * 2400 /* of the whole house */, HOUSE_MS = 167, HOUSE_BAR = 40 };
enum { WEB, SONNET, BOOKS, NOTES, TERMINAL, FILES, SETTINGS, SKETCH, CLOCK, VIDEO, ILLUSIONS, DIGGER, SKY, DATE, ROOMS };
enum { HS_GLOBE, HS_GEARS, HS_ROBOT, HS_READER, HS_DRAWER, HS_PENCIL, HS_SCREEN, HS_WAVE, HS_BUILDER, HS_DIG, HS_DISCO, HS_FINDS, HS_SKETCH, HS_CLOCK, HS_VIDEO, HS_ILLUSIONS, HS_MARKS, HS_RIDE, HS_DOTS, HS_PORTER, HS_CLIPS, HS_SLEEPER = HS_CLIPS, HS_BUILD, HS_CHANGE };
enum { PAGE_DAY, PAGE_NIGHT, PAGES };          /* the whole house; the picture while the Kindle sleeps, as high as the screen */
enum { CLOCK_NONE, CLOCK_STANDS, CLOCK_PIECES };  /* how house_draw() leaves the clock: in pieces is the picture after waking */
enum { BY_ROPE, FALLS, BY_HAND };                 /* how the minute changes: a builder with a rope; it falls from the sky; piece by piece */
enum { FINDS = 4 };
/* What a room shows while it is true: no computer; a question is under way; an answer he has not seen; a new file; no note, one, three or more (two are in the drawing); a third, two thirds, all of the sand of the timer; the cable is in. */
enum { MARK_SNAIL, MARK_ASKS, MARK_DONE, MARK_PARCEL, MARK_NO_NOTE, MARK_ONE, MARK_THREE, MARK_SAND, MARK_BIKE = MARK_SAND + 3, MARKS };
typedef struct { signed char digit, stands; short up; } house_digit; /* stands: how many of its pieces, 9 all, -1 none; up: so many dots above its place */
typedef struct {
    const uint8_t *file; long size;           /* the drawing, mapped; 0: there is none */
    const int32_t *n, *room, *digit, *pile, *clip[HS_CLIPS];
    int w, h, screen, digits;                 /* h: the rows of the whole house; screen: of the screen */
    int where, count, piled, found;           /* which page; how many digits; what lies there instead of them; what the digger has found: 0 nothing */
    house_digit at[4], was[4];                /* the clock now; and before the minute that is just changing */
    int change, late;                         /* how it changes; the pictures a digit waits for the one before it */
    int step, until, plans, last;             /* the next picture; the programme ends before this one, 0: all is still; the piece that moved last by itself */
    unsigned told;                            /* the rooms of the lower floors that have moved since he came Home: one bit for each line of alone[] in house.c */
    unsigned marks;                           /* what is true now: one bit for each MARK_ */
    int brings;                               /* the new file has not been carried in yet */
    int shakes;                               /* the alarm clock rings, and stands so many thousandths of a dot beside its place */
    struct { int what, at; } plan[12];
    uint64_t eight[256];                      /* 8 dots out of one byte */
    uint8_t page[HOUSE_DOTS], out[HOUSE_DOTS];
} house;
int  house_open(house *, const char *file, int w, int screen); /* 0, or -1: then house_draw() gives rooms without pictures, so that he can still go everywhere */
int  house_time(house *, int hour, int minute); /* 1: another time than before; 2: it has more digits or fewer. Nothing is drawn yet */
void house_draw(house *, int page, int clock);/* without date and bar (words.c). Nothing moves afterwards */
void house_date(const house *, int *middle, int *foot);
int  house_seconds(const house *, int *x, int *foot); /* where the small seconds are written; 0: nowhere */
void house_ground(house *, box);              /* the empty page there; x and w: whole bytes */
box  house_hands(house *, int *x, int *y, int *size); /* the face of the alarm clock without hands, for the true time (words.c); x, y: where they turn; size: in thousandths. Empty: no drawing */
box  house_room(const house *, int room);
int  house_hit(const house *, int x, int y);  /* which room, -1: none */
box  house_lamp(const house *, int room);     /* what turns dark while he presses it; empty: nothing */
int  house_true(house *, unsigned marks, box changed[MARKS]); /* this is true from now on. How many boxes changed. While a movement plays that shows such a mark itself nothing happens: ask again when it is over */
void house_come(house *, int waking);         /* he comes Home: everything moves once, within ten seconds */
void house_minute(house *, unsigned any);     /* house_time() said 1 and the old time still stands there: the new one is put up before his eyes */
int  house_piece(house *, unsigned any, int top, int foot); /* now and then one piece, in a room that lies between these rows, and never the same twice in a row; first those that are new. -1: there is none */
int  house_new(const house *, int top, int foot); /* a room of the lower floors that has not moved yet since he came Home lies between these rows */
void house_play(house *, int what);           /* this one now */
void house_find(house *, int what);           /* it lies beside the digger from now on: 1 to FINDS */
int  house_step(house *, box changed[24]);    /* the next picture; how many boxes changed. until is 0 after the last one */
box  house_out(house *, box);                 /* brings this part of `page` to `out`. Returns what of it changed */
#endif
