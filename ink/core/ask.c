#include "ask.h"

static const char *says(int what) { return what == SHEET_NORMAL ? "This is off in Ultra" : what == SHEET_RESTART ? "Restart now?" : what == SHEET_OFF ? "Shut down now?" : what == SHEET_STOCK ? "Open the original Kindle screen?" : "Open Inkwell?"; }
static const char *does(int what) { return what == SHEET_NORMAL ? "Use Normal" : what == SHEET_RESTART ? "Restart" : what == SHEET_OFF ? "Shut down" : "Open"; }

/* in the Control Panel */
void ask_draw(paper *on, const ask *a) {
    box no = a->yes;
    no.x += ASK_STEP;
    kit_hand(on, says(a->what), a->x, a->y, 28, KIT_LEFT);
    kit_button(on, a->yes, does(a->what), KIT_FREE), kit_button(on, no, "Cancel", KIT_FREE);
}
int ask_yes(const ask *a, int x, int y) { return kit_hit(a->yes, x, y) == 0; }

/* beside a button of a page: the question of all apps */
static kit_ask question(const ask *a) { return (kit_ask){.thing = a->thing, .question = says(a->what), .yes = does(a->what), .no = "Cancel"}; }
static box opens(void *me, double now, int turn) { (void)now, (void)turn; const ask *a = me; const kit_ask q = question(a); return kit_ask_changed(&a->page, &q); }
static void draws(void *me, paper *on, box part) { (void)part; const kit_ask q = question(me); kit_ask_draw(on, &q); }
static int touches(void *me, const gesture *g, box *changed) {
    (void)changed;
    const ask *a = me;
    const kit_ask q = question(a);
    return g->what != TAP ? SHEET_STAYS : kit_ask_hit(&a->page, &q, g->x, g->y, 0) == 1 ? a->what : SHEET_CLOSES;
}
sheet ask_sheet(ask *a, int what, box thing, box page) {
    *a = (ask){.what = what, .thing = thing, .page = {.w = page.w, .h = page.h}};
    return (sheet){.me = a, .open = opens, .draw = draws, .touch = touches};
}
