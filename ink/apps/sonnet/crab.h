#ifndef CRAB_H
#define CRAB_H
#include "kit.h"
enum { CRAB_X = 600, CRAB_PICTURES = 16, CRAB_MS = 167, ACT_DOT = 4, HUNT_DOT = 8, HUNT_FOOT = 760 };
box  crab_box(void);                     /* all it ever covers */
int  crab_feet(void);                    /* the row he stands on */
void crab_draw(paper *, int picture);    /* picture: of the wave; -1: it stands and waits */
#endif
