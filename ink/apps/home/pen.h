/* pen.h: the one place that says with what Home is drawn. Only words.c and house.c include it.
 * Now: the pen, the letters and the small pictures of today (desk/pen.h, apps/hand_pics.h), so that every line stands where he knows it. When kit/ is
 * there, this file hands on kit's pen instead, and words.c changes its calls. */
#ifndef HOME_PEN_H
#define HOME_PEN_H
#pragma STDC FP_CONTRACT OFF /* round exactly as the design's JavaScript: no fused multiply-add */
/* Chalk instead of the pen, for lines at least so many dots wide, and only outside the rooms: the outline of the house, its floors, the clock and the sign.
 * Figures, things in the rooms, names, the date, the bar and "More" always stay clean. 0: the plain pen everywhere, dot for dot as in v1.0.
 * 0 is what he gets: seen at full size the grain frays the outlines more than it adds, beside rooms that are clean (plain-and-chalk.png: 0 and 4). 4 takes the
 * outlines evenly, 5 only where the hand pressed, so in patches, 8 leaves them alone and roughens the black sides of the clock. */
#ifndef HOME_CHALK_FROM
#define HOME_CHALK_FROM 0
#endif
enum { CHALK_EDGE = 178, CHALK_FULL = 246 }; /* of 256: how much chalk at the rim of a line, and inside it (design/chalk-os/RULES.md) */
#ifdef HOME_DRAWS
#include <stdio.h>
#include "../../../desk/pen.h"
#include "../../../apps/hand_pics.h"
#endif
#endif
