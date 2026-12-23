/* inside.h: what the files of the kit share with each other. Not for apps. */
#ifndef KIT_INSIDE_H
#define KIT_INSIDE_H
#include "kit.h"
box  kit_clip(const paper *);                                  /* its clip, never more than the paper */
void kit_row_inside(paper *, int y, int x0, int x1);           /* x1 not included, already cut */
kit_pen kit_near(const kit_pen *, float *x, float *y);         /* the same pen, nearer: x and y become small. A thing is the same wherever it lies; its seed goes back to the pen */
void kit_row_filled(const kit_pen *, int y, int x0, int x1); /* a filled thing */
static inline uint8_t kit_shade(int s, int v) {                /* s thirds of the way from the ground to the ink; v 0: from the ink to the ground */
    const kit_look *l = kit_now();
    int to = v ? l->line : l->inside, from = v ? l->inside : l->line;
    return (uint8_t)(from + (to - from) * s / 3);
}
static inline void kit_nearer(uint8_t *q, int s, int v) { uint8_t g = kit_shade(s, v); if (kit_shade(3, v) ? g > *q : g < *q) *q = g; }
const kit_pic *kit_man(void);                                  /* who says that a page is empty */
int  kit_letter(const char **);                                /* the next letter of UTF-8; a broken byte is a '?' */
static inline uint8_t *kit_at(const paper *p, int y) { return p->px + (ptrdiff_t)y * p->stride; }
#endif
