/* look.h: everything Ink draws itself. PLACEHOLDERS: how it looks is not decided yet, and only look.c has to change for it.
 * The paper given is the screen, cut to the rows that are put together now; nothing outside `clip` can be hit. */
#ifndef INK_LOOK_H
#define INK_LOOK_H
#include "kit.h"
enum { CARD_W = 1072 * 2 / 5, CARD_H = 1448 * 2 / 5, CARDS = 4 };  /* the small pictures of the open apps: two fifths of the size, four on a page */
box  look_card(int n);                                             /* where the n-th card of a page lies */
void look_cards(paper *, int none, int page, int pages);           /* the ground of the open apps; none: nothing is open */
void look_frame(paper *, int n, const char *name);                 /* round the n-th card, before its picture is put there */
void look_where(paper *, box window, int top, int rows);           /* where he is in a paper that scrolls */
void look_starts(paper *, const char *name);                       /* an app that needs a moment to start */
enum { LOOK_RINGS = 2, LOOK_RING_MS = 120 };                       /* the answer to a press: so many steps, each so long */
box  look_ring_box(int x, int y, int step);                        /* step: 1 to LOOK_RINGS */
void look_ring(paper *, int x, int y, int step);
void look_soften(uint8_t *page, int w, int h, int stride);         /* a page in, the same page slightly blurred out, in the four greys of LOOK_TEXT: everything beside an open sheet */
#endif
