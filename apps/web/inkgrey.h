/* inkgrey.h: a row of InkOS's 16 greys as InkOS gives them to the display, in four (ink/glass/glass_dots.c, keep_row()). */
#ifndef INKGREY_H
#define INKGREY_H
#include <string.h>
static inline void inkgrey_row(unsigned char *to, const unsigned char *from, int n) {
    static const unsigned char grey[16] = {0, 0, 0, 0x55, 0x55, 0x55, 0x55, 0x55, 0xAA, 0xAA, 0xAA, 0xAA, 0xAA, 0xFF, 0xFF, 0xFF};
    unsigned char row[1448]; /* the glass is slow to write dot by dot */
    for (int x = 0; x < n; x++) row[x] = grey[from[x] >> 4];
    memcpy(to, row, (size_t)n);
}
#endif
