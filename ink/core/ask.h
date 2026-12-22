/* ask.h: "Restart now?" Yes, No. One question for everything that ends Ink, wherever it is asked: in the Control Panel (panel.c), or as a small sheet of its own
 * beside what he tapped, when an app asked for it (SYSTEM). Only "Yes" means yes. */
#ifndef INK_ASK_H
#define INK_ASK_H
#include "plug.h"
typedef struct { int what, x, y; box yes; } ask;         /* what: SHEET_RESTART, SHEET_OFF, SHEET_STOCK, SHEET_INKWELL; 0: nothing. x, y: where the words begin; "No" stands right of "Yes" */
enum { ASK_YES_W = 200, ASK_YES_H = 72, ASK_STEP = 230 };
void  ask_draw(paper *, const ask *);
int   ask_yes(const ask *, int x, int y);
sheet ask_sheet(ask *, int what, int x, int y, int h);   /* he tapped at x, y of a page that is h high */
#endif
