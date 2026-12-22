/* inside.h: what the files of the kit share with each other. Not for apps. */
#ifndef KIT_INSIDE_H
#define KIT_INSIDE_H
#include "kit.h"
extern const uint8_t kit_grain[256][256];
box  kit_clip(const paper *);                                  /* its clip, never more than the paper */
void kit_row_inside(paper *, int y, int x0, int x1);           /* x1 not included, already cut */
void kit_row_filled(paper *, int y, int x0, int x1, int pale); /* a filled thing: chalk laid flat */
int  kit_letter(const char **);                                /* the next letter of UTF-8; a broken byte is a '?' */
static inline uint8_t *kit_at(const paper *p, int y) { return p->px + (ptrdiff_t)y * p->stride; }
#endif
