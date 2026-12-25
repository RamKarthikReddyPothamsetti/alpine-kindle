/* ask.h: "Restart now?" One question for everything that ends Ink, wherever it is asked: in the Control Panel (panel.c), in a line of it; or beside the button he
 * tapped, when an app asked for it (SYSTEM), as every question of the apps. Only the button that says what is done means yes. */
#ifndef INK_ASK_H
#define INK_ASK_H
#include "plug.h"
typedef struct { int what, x, y; box yes; box thing; paper page; } ask; /* what: SHEET_RESTART, SHEET_OFF, SHEET_STOCK, SHEET_INKWELL, SHEET_NORMAL; 0: nothing. In the panel: x, y: where the words begin; "Cancel" stands right of yes. Beside a button: that button, and how large its page is */
enum { ASK_YES_W = 200, ASK_YES_H = 72, ASK_STEP = 230 };
void  ask_draw(paper *, const ask *);
int   ask_yes(const ask *, int x, int y);
sheet ask_sheet(ask *, int what, box thing, box page);
#endif
