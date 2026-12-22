/* png.h: writes a picture of grey dots as a PNG file. No library, no allocation bigger than a few rows. */
#ifndef INK_PNG_H
#define INK_PNG_H
#include <stdint.h>
/* px: h rows of w dots, one byte a dot (0 black .. 255 white), each row `stride` bytes after the one before.
 * Writes to PATH.part first, then fsync and rename to PATH, so that nobody ever sees half a picture. 0: done, -1: not written (errno says why), and nothing is left behind. */
int png_write(const char *path, const uint8_t *px, int w, int h, int stride);
#endif
