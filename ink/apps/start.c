/* A plain first page that opens everything, until Home is here. Rows: what it says, which app of apps.txt. */
#include "app.h"
enum { ROW = 120, HEAD = 200, LEFT = 56 };
static const struct { const char *says, *app; } row[] = {{"Example list (new)", "list"}, {"Notes (today's)", "notes"}, {"Books (today's)", "books"}, {"Web (today's)", "web"},
    {"Terminal (today's)", "terminal"}, {"Files (today's)", "files"}, {"Settings (today's)", "settings"}};
enum { ROWS = sizeof row / sizeof *row };
static void draw(ink_app *a, paper *p, box part) {
    (void)a, (void)part;
    kit_hand(p, "Chalk OS, first parts", LEFT, 130, 52, KIT_LEFT), kit_rule(p, 0, p->w, HEAD - 6, 6, 3);
    for (int i = 0; i < ROWS; i++) kit_hand(p, row[i].says, LEFT, HEAD + i * ROW + 76, 34, KIT_LEFT), kit_rule(p, LEFT, p->w - LEFT, HEAD + (i + 1) * ROW - 3, KIT.pen_part, (unsigned)i);
}
static box thing(ink_app *a, int x, int y, int r) { (void)a, (void)x, (void)r; int i = (y - HEAD) / ROW; return y >= HEAD && i < ROWS ? (box){0, HEAD + i * ROW, WIRE_W, ROW - 2} : (box){0, 0, 0, 0}; }
static void tapped(ink_app *a, int x, int y, int r) { (void)x, (void)r; int i = (y - HEAD) / ROW; if (y >= HEAD && i < ROWS) ink_open_app(a, row[i].app); }
int main(void) { static ink_app a; return ink_run(&a, &(ink_calls){.draw = draw, .thing = thing, .tapped = tapped}, 0); }
