#include <string.h>
#include "look.h"

box look_card(int n) { return (box){72 + n % 2 * (CARD_W + 72), 64 + n / 2 * (CARD_H + 76), CARD_W, CARD_H}; }
void look_cards(paper *p, int none, int page, int pages) {
    kit_ground(p, p->clip, 0);
    if (none) kit_empty(p, (box){0, 0, p->w, p->h}, "Nothing is open", 0);
    if (pages > 1) kit_dots(p, p->w / 2, 1420, pages, page);
}
void look_frame(paper *p, int n, const char *name) {
    box b = look_card(n);
    kit_sheet(p, (box){b.x - 8, b.y - 8, b.w + 16, b.h + 16});
    kit_hand(p, name, b.x + b.w / 2.f, b.y + b.h + 48, 24, KIT_MIDDLE);
}
void look_where(paper *p, box w, int top, int rows) {
    kit_bar(p, w, top, rows);
}
void look_starts(paper *p, const char *name) { kit_hand(p, name, p->w / 2.f, 700, 48, KIT_MIDDLE); }

void look_pressed(paper *p, box b) {
    b = box_cut(b, p->clip);
    for (int y = b.y; y < b.y + b.h; y++) for (int x = b.x; x < b.x + b.w; x++) p->px[(long)y * p->stride + x] ^= 255;
}
