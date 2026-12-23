#include "ask.h"
enum { WIDE = 640, HIGH = 192, EDGE = 24, AWAY = 72 }; /* AWAY: so far from his finger, so that a second tap answers nothing */

void ask_draw(paper *on, const ask *a) {
    const char *says = a->what == SHEET_RESTART ? "Restart now?" : a->what == SHEET_OFF ? "Power off now?" : a->what == SHEET_STOCK ? "Open the original Kindle screen?" : "Open Inkwell?";
    box no = a->yes;
    no.x += ASK_STEP;
    kit_hand(on, says, a->x, a->y, 28, KIT_LEFT);
    kit_button(on, a->yes, "Yes", KIT_FREE), kit_button(on, no, "No", KIT_FREE);
}
int ask_yes(const ask *a, int x, int y) { return kit_hit(a->yes, x, y) == 0; }

static box place(const ask *a) { return (box){a->x - 36, a->y - 56, WIDE, HIGH}; }
static box opens(void *me, double now, int turn) { (void)now, (void)turn; return place(me); }
static void draws(void *me, paper *on, box part) { (void)part; kit_sheet(on, place(me)), ask_draw(on, me); }
static int touches(void *me, const gesture *g, box *changed) {
    (void)changed;
    const ask *a = me;
    return g->what != TAP ? SHEET_STAYS : ask_yes(a, g->x, g->y) ? a->what : SHEET_CLOSES;
}
sheet ask_sheet(ask *a, int what, int x, int y, int h) {
    int left = x - WIDE / 2, top = y - AWAY - HIGH;
    if (left < EDGE) left = EDGE;
    if (left > WIRE_W - EDGE - WIDE) left = WIRE_W - EDGE - WIDE;
    if (top < EDGE) top = y + AWAY;
    if (top > h - EDGE - HIGH) top = h - EDGE - HIGH;
    *a = (ask){what, left + 36, top + 56, {left + WIDE - 36 - ASK_STEP - ASK_YES_W, top + HIGH - 24 - ASK_YES_H, ASK_YES_W, ASK_YES_H}};
    return (sheet){.me = a, .open = opens, .draw = draws, .touch = touches};
}
