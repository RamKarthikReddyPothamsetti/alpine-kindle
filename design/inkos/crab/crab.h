/* crab.h: our crab and what it does. It stands in the header of Sonnet, looks for the computer when that is away, and is glad when a timer is over. */
#ifndef CRAB_H
#define CRAB_H
#include "kit.h"
enum { CRAB_WAVES, CRAB_WALKS, CRAB_DANCES, CRAB_HOPS, CRAB_SLEEPS, CRAB_DISCO, CRAB_JUGGLES, CRAB_LIFTS, CRAB_PARTY, CRAB_HIDES, CRAB_SEARCHES, CRAB_TYPES, CRAB_MOVES };
enum { CRAB_MS = 167 };                                                     /* between two pictures */
typedef struct { int move, picture, left; double at; } crab_play;           /* move: 0 nothing plays, else its number + 1. at: when the next picture comes */
void crab_begin(crab_play *, int move, int times, double now);              /* until `now` it stands in the first picture */
int  crab_goes(crab_play *, double now);                                    /* 1: another picture is due and is now `picture` (or it is over: move 0) */
int  crab_pictures(int move);
box  crab_covers(int move, int middle, int foot, float big);                /* all it ever covers. big 1: the crab is 160 dots wide */
void crab_draw(paper *, int move, int picture, int middle, int foot, float big); /* it stands on the row `foot`; move -1: it only stands there */
#endif
