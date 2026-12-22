/* A stand-in for kit/ until it is there: boxes, and capital letters of 3 x 5 dots made bigger. */
#ifndef INK_KIT_H
#define INK_KIT_H
#include <stdint.h>
#include "../../box.h"
typedef struct { uint8_t *px; int w, h, stride; box clip; } paper;
void kit_fill(paper *, box, uint8_t grey);
int  kit_text(paper *, int font, int px, int x, int top, const char *utf8, uint8_t ink);
int  kit_width(int font, int px, const char *utf8);
#endif
