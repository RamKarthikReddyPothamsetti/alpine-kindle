#include <string.h>
#include "look.h"

int look_cards_on(int turned) { return turned ? 3 : 4; }
box look_card(int n, int turned) { return turned ? (box){41 + n * (CARD_W + 41), 208, CARD_W, CARD_H} : (box){72 + n % 2 * (CARD_W + 72), 64 + n / 2 * (CARD_H + 76), CARD_W, CARD_H}; }
void look_cards(paper *p, int none, int page, int pages) {
    kit_ground(p, p->clip, 0);
    if (none) kit_empty(p, (box){0, 0, p->w, p->h}, "No open apps.", 0);
    if (pages > 1) kit_dots(p, p->w / 2, p->h - 28, pages, page);
}
void look_frame(paper *p, box b, const char *name) {
    kit_sheet(p, (box){b.x - 8, b.y - 8, b.w + 16, b.h + 16});
    kit_hand(p, name, b.x + b.w / 2.f, b.y + b.h + 48, 24, KIT_MIDDLE);
}
void look_where(paper *p, box w, int top, int rows) {
    kit_bar(p, w, top, rows);
}
void look_starts(paper *p, const char *name) { kit_hand(p, name, p->w / 2.f, p->h * .48f, 48, KIT_MIDDLE); }

void look_pressed(paper *p, box b, int block) { /* block: a button lies in it. Then only its own shape turns, and it stays a block */
    const box all = block == 2 ? kit_row_face(b) : b;
    b = box_cut(b, p->clip);
    for (int y = b.y; y < b.y + b.h; y++) {
        int from = b.x, to = b.x + b.w;
        if (block && !kit_block_row(all, y, &from, &to)) continue;
        if (from < b.x) from = b.x;
        if (to > b.x + b.w) to = b.x + b.w;
        for (int x = from; x < to; x++) p->px[(long)y * p->stride + x] ^= 255;
    }
}
