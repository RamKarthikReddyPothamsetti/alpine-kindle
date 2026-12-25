/* acts.h: the small things the crab does when somebody finds out that he can (his wish of 25 Dec 2026). Pictures of 40 x 40 dots, drawn as blocks. */
#ifndef ACTS_H
#define ACTS_H
#include "kit.h"
enum { ACT_DANCE, ACT_GHOST, ACT_PIANO, ACT_DRUMS, ACT_ROPE, ACT_DJ, ACTS_OF_HIS, ACT_WIFI = ACTS_OF_HIS, ACT_PARTY, ACTS }; /* the first six are for a tap on him */
typedef struct { int act, picture, left; double at; } act_play; /* act: 0 nothing plays, else its number + 1. at: when the next picture comes */
void act_begin(act_play *, int act, double now);                    /* now: when it begins; until then he stands in the first picture */
int  act_goes(act_play *, double now);                              /* 1: another picture is due and is now `picture` (or it is over: act 0) */
box  act_box(int act, int middle, int foot, int s);                 /* all it ever covers; s: the side of a dot */
void act_draw(paper *, int act, int picture, int middle, int foot, int s); /* he stands on the row `foot` */
#endif
