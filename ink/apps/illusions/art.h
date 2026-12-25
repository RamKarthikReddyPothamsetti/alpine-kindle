/* art.h: pictures that trick the eye, each drawn by a rule into a square of n x n greys, so the small one in the gallery and the large one are the same. Nothing here knows Ink. */
#ifndef ILLUSIONS_ART_H
#define ILLUSIONS_ART_H
#include <stdint.h>
enum { BULGE, WHEELS, RINGS, SLANT, HIDDEN, DOTS, GREY, LONGER, STARE, ARTS };
/* truth: what is really there. at: how far he has pulled (SLANT, HIDDEN: in thousandths of the side; LONGER: how long the lower line is, 1000: as long as the upper one; STARE: seconds left). what: HIDDEN: which figure */
void art_draw(int which, uint8_t *to, int n, int truth, int at, int what);
enum { ART_FIGURES = 5 };
#endif
