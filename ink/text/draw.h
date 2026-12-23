/* draw.h: puts the letters of a text (text.h) on a paper, one by one and each as wide as it is measured: so a cursor or a mark never stands inside a letter. */
#ifndef INK_TEXT_DRAW_H
#define INK_TEXT_DRAW_H
#include "../kit/kit.h"
#include "text.h"
int  text_letter(int font, int px, uint32_t letter);              /* how wide; for text_width */
int  text_line(paper *, const text *, int a, int b, int x, int top, int font, int px, uint8_t ink); /* its bytes a to b in one row. Gives where they end; without a paper it only measures */
#endif
