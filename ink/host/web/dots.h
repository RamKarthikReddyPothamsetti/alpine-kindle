/* Colours to black and white dots, by one rule for every page. See DESIGN.md. */
#include <stdint.h>

typedef struct { int x, y, w, h; uint8_t r, g, b, signs; } letters;  /* one line of words as Chrome laid it out, and its colour; signs: coloured ones (emoji) are among them */
typedef struct { int x, y, w, h, photo; } picture;            /* img, video, canvas, a background that is a file. photo: 1 it is one, 0 it is a drawing or nearly nothing, -1 not known: dots_make finds out and writes the answer here */

typedef struct { int x, y, w, h; } box;                        /* whatever paints something, whole, also where the window ends: so large is what a strip of ground belongs to */

enum { DOTS_DARK = 1 /* white on black; photos stay as they are */ };

/* px: w x h x 3 bytes. row: the number of each row in the page. out: one byte a dot, 1 = black. wide: one byte a row, 1: something lies there that is somewhere as wide as a strip of ground, and is no ground or a small one (where the window cuts it, it could be the other). Returns 0, or -1 when there is no memory. */
int dots_make(const uint8_t *px, int w, int h, const letters *l, int nl, picture *p, int np, const box *b, int nb, const int *row, int flags, uint8_t *out, uint8_t *wide);

/* rows.c. One byte a dot to one bit, each row in whole bytes; and PackBits. Both return how many bytes came out. */
int rows_bits(const uint8_t *dots, int w, int h, uint8_t *out);
int rows_pack(const uint8_t *in, int n, uint8_t *out);

/* colours.c. A picture of Chrome to w x h x 3 bytes of colour. */
int colours_from_png(const uint8_t *in, int w, int h, int bytes, int keep, uint8_t *out);
