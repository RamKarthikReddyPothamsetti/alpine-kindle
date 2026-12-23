/* house.h: the house, its clock and what moves in it, taken over dot for dot from desk/house.h; its globals are one struct now. Nothing here knows Ink or the time:
 * home.c says what time it is, and calls house_step() once for each picture, HOUSE_MS apart.
 * There are two pages: `page` is where the pictures are put together, `out` is what he sees; so only what really changed is sent. */
#ifndef HOME_HOUSE_H
#define HOME_HOUSE_H
#include <stdint.h>
#include "../../box.h"
#include "places.h"
enum { HOUSE_W = 1072, HOUSE_H = 1448, HOUSE_MS = 167, HOUSE_BAR = 40, HOUSE_ROOMS = sizeof house_rooms / sizeof *house_rooms, HOUSE_SONNET = 1, HOUSE_MORE = HOUSE_ROOMS - 1 };
enum { HS_GLOBE, HS_GEARS, HS_ROBOT, HS_READER, HS_DRAWER, HS_PENCIL, HS_SCREEN, HS_RUNNER, HS_WAVE, HS_CLIPS, HS_SLEEPER = HS_CLIPS, HS_PIECES, HS_BUILD = HS_PIECES };
enum { HOUSE_CLOCKLESS, HOUSE_RESTS, HOUSE_PIECES, HOUSE_NIGHT }; /* how house_draw() leaves it: the clock in pieces is the picture after waking */
typedef struct {
    const uint8_t *file; long size;           /* house.bin, mapped; 0: there is none */
    const int32_t *n, *digit, *pile, *clip[HS_CLIPS]; int digits;
    int count, d[4], s[4], piled;             /* the clock: how many digits, which, what stands of each (-1 nothing), what lies on the roof */
    int step, until, plans, last;             /* the next picture; the programme ends before this one, 0: all is still; the piece that moved last by itself */
    struct { int what, at; } plan[12];
    uint64_t eight[256];                      /* 8 dots out of one byte */
    uint8_t page[HOUSE_W * HOUSE_H], out[HOUSE_W * HOUSE_H];
} house;
int  house_open(house *, const char *file);   /* 0, or -1: then house_draw() gives rooms with their names, so that he can still go everywhere */
int  house_time(house *, int hour, int minute);/* 1: another time than before */
void house_draw(house *, int how);            /* without date and bar (words.c). Nothing moves afterwards */
int  house_room(int x, int y);                /* which of house_rooms, -1: none */
box  house_lamp(int room);                    /* what turns dark while he presses it: what the lamp of the room lights */
void house_come(house *, int waking);         /* he comes Home: everything moves once, within ten seconds */
int  house_piece(house *, unsigned any);      /* now and then one piece, never the same twice in a row */
void house_wave(house *);                     /* the crab of the Sonnet room ducks, comes up smiling and waves */
int  house_step(house *, box changed[24]);    /* the next picture; how many boxes changed. until is 0 after the last one */
box  house_out(house *, box);                 /* brings this part of `page` to `out`. Returns what of it changed */
#endif
