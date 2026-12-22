/* picture.h: a PNG or BMP file as grey dots, shown fitted to the screen. PNG: every kind except interlaced ones; BMP: 8, 24 and 32 bits, not packed.
 * The memory is taken once, in picture_open(); its pages cost nothing until a picture uses them. Needs third_party/puff for the PNG's inflating. */
#ifndef FILES_PICTURE_H
#define FILES_PICTURE_H
#include <stdint.h>
#include "kit.h"

enum { PIC_FILE = 8 << 20, PIC_RAW = 24 << 20, PIC_DOTS = 4000000 };   /* the most of the file, of what it unpacks to, and of dots */
enum { PIC_OK, PIC_UNREADABLE, PIC_BIG, PIC_BAD };
typedef struct { uint8_t *file, *raw, *grey; int w, h; } picture;
int  picture_open(picture *);                          /* 0: no memory */
int  picture_load(picture *, const char *path);        /* PIC_...; on failure w is 0 */
void picture_draw(const picture *, paper *, box part); /* in the middle, as big as fits (a small one at most 4 times as big as it is); the rest is the ground */
#endif
