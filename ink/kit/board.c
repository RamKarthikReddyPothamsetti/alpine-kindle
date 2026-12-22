/* board.c: the looks as a table, and the grounds that are made of them. */
#include <string.h>
#include "inside.h"
static const kit_look looks[KIT_LOOKS] = {
    [KIT_DAY]  = {.name = "day",  .board = 255, .line = 0,   .inside = 255, .text = 0,   .hint = 0x55, .mark = 0xAA, .square = 0},
    [KIT_DARK] = {.name = "dark", .board = 0,   .line = 255, .inside = 0,   .text = 255, .hint = 0xAA, .mark = 0x55, .square = 0x55},
};
static const kit_look *look = &looks[KIT_DAY];
const kit_look *kit_use(int n) { if (n >= 0 && n < KIT_LOOKS) look = &looks[n]; return look; }
const kit_look *kit_now(void) { return look; }

box kit_clip(const paper *p) { return box_cut(p->clip, (box){0, 0, p->w, p->h}); }
void kit_fill(paper *p, box b, uint8_t grey) {
    b = box_cut(b, kit_clip(p));
    for (int y = b.y; y < b.y + b.h; y++) memset(kit_at(p, y) + b.x, grey, (size_t)b.w);
}
void kit_inside(paper *p, box b) { kit_fill(p, b, look->inside); }
void kit_row_inside(paper *p, int y, int x0, int x1) { if (x1 > x0) memset(kit_at(p, y) + x0, look->inside, (size_t)(x1 - x0)); }
void kit_row_filled(const kit_pen *k, int y, int x0, int x1) {
    uint8_t *q = kit_at(k->on, y), line = look->line, inside = look->inside;
    if (x1 <= x0) return;
    if (k->pale) for (int x = x0; x < x1; x++) q[x] = (x + y + k->from) & 1 ? inside : line;
    else memset(q + x0, line, (size_t)(x1 - x0));
}
void kit_bare(paper *p, box b) { kit_fill(p, b, look->board); }
/* As in v1.0 (apps/hand.h): a line every 48 dots, a dot every 4, the upright ones from 36 on, none along the very top. */
void kit_ground(paper *p, box b, long from) {
    enum { GAP = 48, LEFT = 36, STEP = 4 };
    kit_bare(p, b), b = box_cut(b, kit_clip(p));
    int first = LEFT, x1 = b.x + b.w;
    while (first < b.x) first += GAP;
    for (int y = b.y; y < b.y + b.h; y++) {
        long row = y + from;
        uint8_t *q = kit_at(p, y);
        if (row % STEP) continue;
        for (int x = first; x < x1; x += GAP) q[x] = look->square;
        if (row % GAP == 0 && row) for (int x = (b.x + STEP - 1) / STEP * STEP; x < x1; x += STEP) q[x] = look->square;
    }
}
