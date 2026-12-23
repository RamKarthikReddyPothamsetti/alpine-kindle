/* Colours to black and white dots, by one rule for every page. See DESIGN.md. */
#include <stdint.h>

typedef struct { int x, y, w, h; uint8_t r, g, b, signs; } letters;  /* one line of words as Chrome laid it out, and its colour; signs: coloured ones (emoji) are among them */
typedef struct { int x, y, w, h; } picture;                   /* img, video, canvas, a background that is a file: it may be a photo, a drawing, or nearly nothing */

enum { DOTS_DARK = 1 /* white on black; photos stay as they are */ };

/* px: w x h x 3 bytes. row: the page's row at the top of them. out: one byte a dot, 1 = black. Returns 0, or -1 when there is no memory. */
int dots_make(const uint8_t *px, int w, int h, const letters *l, int nl, const picture *p, int np, int row, int flags, uint8_t *out);

/* rows.c. One byte a dot to one bit, each row in whole bytes; and PackBits. Both return how many bytes came out. */
int rows_bits(const uint8_t *dots, int w, int h, uint8_t *out);
int rows_pack(const uint8_t *in, int n, uint8_t *out);
