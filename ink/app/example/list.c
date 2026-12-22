/* The smallest useful app: a list of 500 lines under a header. A tap marks a line, holding unmarks all, and it comes back to its place. */
#include "app.h"
#include <stdio.h>
#include <string.h>

enum { LINES = 500, LINE = 96, HEAD = 120, LEFT = 56 };
typedef struct { char marked[LINES]; int count; } list;

static void draw(ink_app *a, paper *p, box part) {
    (void)part;
    char text[40];
    snprintf(text, sizeof text, "List: %d marked", ((list *)a->me)->count);
    kit_text(p, KIT_BOLD, 48, LEFT, 36, text, kit_now()->text);
    kit_fill(p, (box){0, HEAD - 4, p->w, 4}, kit_now()->line);
}
static void strip(ink_app *a, paper *p, int from, int to) {
    const list *l = a->me;
    for (int i = from / LINE; i < LINES && i * LINE < to; i++) {
        int y = i * LINE - from;
        char text[40];
        snprintf(text, sizeof text, "Line %d", i + 1);
        if (l->marked[i]) kit_fill(p, (box){0, y, p->w, LINE - 1}, kit_now()->line);
        kit_text(p, KIT_PLAIN, 36, LEFT, y + 30, text, l->marked[i] ? kit_now()->board : kit_now()->text);
        kit_fill(p, (box){LEFT, y + LINE - 1, p->w - 2 * LEFT, 1}, kit_now()->line);
    }
}
static void show(ink_app *a, const char *place, int kind) {
    list *l = a->me;
    if (kind != WIRE_NEW) return;
    for (int i, n; sscanf(place, "%d%n", &i, &n) == 1; place += n) if (i >= 0 && i < LINES && !l->marked[i]) l->marked[i] = 1, l->count++;
    ink_paper(a, (box){0, HEAD, WIRE_W, WIRE_H - HEAD}, LINES * LINE, INK_STAY);
}
static void hide(ink_app *a, char place[WIRE_TEXT]) { /* the row he sees first is kept by app.c; the marks are ours */
    const list *l = a->me;
    for (int i = 0, n = 0; i < LINES && n < WIRE_TEXT - 8; i++) if (l->marked[i]) n += snprintf(place + n, 8, "%d ", i);
}
static box thing(ink_app *a, int x, int y, int row) { (void)a, (void)x, (void)y; return row < 0 ? (box){0, 0, 0, 0} : (box){0, row / LINE * LINE, WIRE_W, LINE - 1}; }
static void tapped(ink_app *a, int x, int y, int row) {
    (void)x, (void)y;
    list *l = a->me;
    if (row < 0) return;
    l->marked[row / LINE] ^= 1, l->count += l->marked[row / LINE] ? 1 : -1;
    ink_rows(a, row / LINE * LINE, (row / LINE + 1) * LINE);
    ink_change(a, (box){0, 0, WIRE_W, HEAD});
}
static void held(ink_app *a, int x, int y, int row) {
    (void)x, (void)y, (void)row;
    memset(a->me, 0, sizeof(list));
    ink_rows(a, 0, LINES * LINE);
    ink_change(a, (box){0, 0, WIRE_W, HEAD});
}
int main(void) {
    static ink_app app;
    static list l;
    return ink_run(&app, &(ink_calls){.show = show, .draw = draw, .strip = strip, .thing = thing, .tapped = tapped, .held = held, .hide = hide}, &l);
}
