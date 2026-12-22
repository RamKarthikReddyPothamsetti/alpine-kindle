/* pen.h: the one place that says with what Home is drawn. Only words.c and house.c include it.
 * Now: the pen, the letters and the small pictures of today (desk/pen.h, apps/hand_pics.h), so that every line stands where he knows it. When kit/ is
 * there, this file hands on kit's pen instead, and words.c changes its calls. */
#ifndef HOME_PEN_H
#define HOME_PEN_H
#pragma STDC FP_CONTRACT OFF /* round exactly as the design's JavaScript: no fused multiply-add */
#ifdef HOME_DRAWS
#include <stdio.h>
#include "../../../desk/pen.h"
#include "../../../apps/hand_pics.h"
#endif
#endif
