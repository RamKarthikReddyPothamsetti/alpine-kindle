/* A plain first page that opens everything, until Home is here. Rows: what it says, which app of apps.txt. */
#include "app.h"
enum { ROW = 120, HEAD = 200, LEFT = 56 };
static const struct { const char *says, *app; } row[] = {{"Example list (new)", "list"}, {"Notes (today's)", "notes"}, {"Books (today's)", "books"}, {"Web (today's)", "web"},
    {"Terminal (today's)", "terminal"}, {"Files (today's)", "files"}, {"Settings (today's)", "settings"}};
enum { ROWS = sizeof row / sizeof *row };
static void draw(ink_app *a, paper *p, box part) {
    (void)a, (void)part;
    kit_text(p, 0, 64, LEFT, 60, "Chalk OS, first parts", 0), kit_fill(p, (box){0, HEAD - 6, p->w, 6}, 0);
    for (int i = 0; i < ROWS; i++) kit_text(p, 0, 44, LEFT, HEAD + i * ROW + 36, row[i].says, 0), kit_fill(p, (box){LEFT, HEAD + (i + 1) * ROW - 2, p->w - 2 * LEFT, 2}, 0);
}
static box thing(ink_app *a, int x, int y, int r) { (void)a, (void)x, (void)r; int i = (y - HEAD) / ROW; return y >= HEAD && i < ROWS ? (box){0, HEAD + i * ROW, WIRE_W, ROW - 2} : (box){0, 0, 0, 0}; }
static void tapped(ink_app *a, int x, int y, int r) { (void)x, (void)r; int i = (y - HEAD) / ROW; if (y >= HEAD && i < ROWS) ink_open_app(a, row[i].app); }
int main(void) { static ink_app a; return ink_run(&a, &(ink_calls){.draw = draw, .thing = thing, .tapped = tapped}, 0); }
