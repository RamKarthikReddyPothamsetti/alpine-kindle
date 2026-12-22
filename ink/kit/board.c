/* board.c: the looks as a table, and the grounds that are made of them. */
#include <string.h>
#include "inside.h"
#include "data.h"
/* The numbers of the chalk are those of design/chalk-os (RULES.md, compose.py): shares there are of 1, here of 256. */
#define CHALK .chalk = 1, .wider = 1.10f, .more = .45f, .rim = 80, .slope = 82, .full = 246, .fill = 236
static const kit_look looks[KIT_LOOKS] = {
    [KIT_INK]   = {.name = "ink",   .board = 255, .dust = 255, .line = 0,   .inside = 255, .inside_dust = 255, .text = 0,   .hint = 0x55, .mark = 0xAA, .squares = 1, .square = 0},
    [KIT_GREY]  = {.name = "grey",  .board = 170, .dust = 255, .dust_mean = 6, .dust_swing = 9,  .dust_most = 26, .line = 0,   .inside = 255, .inside_dust = 170, .inside_share = 11, .text = 0,   .hint = 0x55, .mark = 255, .squares = 1, .square = 255, CHALK},
    [KIT_SLATE] = {.name = "slate", .board = 85,  .dust = 170, .dust_mean = 8, .dust_swing = 12, .dust_most = 33, .line = 255, .inside = 85,  .inside_dust = 85,  .text = 255, .hint = 0xAA, .mark = 0,    CHALK},
    [KIT_BLACK] = {.name = "black", .board = 0,   .dust = 85,  .dust_mean = 5, .dust_swing = 8,  .dust_most = 23, .line = 255, .inside = 0,   .inside_dust = 0,   .text = 255, .hint = 0xAA, .mark = 85,   CHALK},
};
static const kit_look *look = &looks[KIT_INK];
const kit_look *kit_use(int n) { if (n >= 0 && n < KIT_LOOKS) look = &looks[n]; return look; }
const kit_look *kit_now(void) { return look; }

box kit_clip(const paper *p) { return box_cut(p->clip, (box){0, 0, p->w, p->h}); }
void kit_fill(paper *p, box b, uint8_t grey) {
    b = box_cut(b, kit_clip(p));
    for (int y = b.y; y < b.y + b.h; y++) memset(kit_at(p, y) + b.x, grey, (size_t)b.w);
}
/* Where the grain is below `share` one grey, else the other; x1 not included. */
static void mixed(uint8_t *q, int y, int x0, int x1, int share, uint8_t few, uint8_t many) {
    const uint8_t *g = kit_grain[y & 255];
    for (int x = x0; x < x1; x++) q[x] = g[x & 255] < share ? few : many;
}
void kit_row_inside(paper *p, int y, int x0, int x1) {
    if (look->inside_share) mixed(kit_at(p, y), y, x0, x1, look->inside_share, look->inside_dust, look->inside);
    else if (x1 > x0) memset(kit_at(p, y) + x0, look->inside, (size_t)(x1 - x0));
}
void kit_row_filled(paper *p, int y, int x0, int x1, int pale) {
    uint8_t *q = kit_at(p, y), line = look->line;
    const uint8_t *g = kit_grain[y & 255];
    int most = look->chalk ? look->fill : 256;
    for (int x = x0; x < x1; x++) if (g[x & 255] < most && !(pale && ((x + y) & 1))) q[x] = line;
}
void kit_inside(paper *p, box b) {
    b = box_cut(b, kit_clip(p));
    for (int y = b.y; y < b.y + b.h; y++) kit_row_inside(p, y, b.x, b.x + b.w);
}
/* Squares as in v1.0: a line every 48 dots, a dot every 4, the upright ones from 36 on. */
void kit_board(paper *p, box b, int squares) {
    enum { GAP = 48, LEFT = 36, STEP = 4 };
    b = box_cut(b, kit_clip(p));
    if (box_empty(b)) return;
    int x1 = b.x + b.w;
    for (int y = b.y; y < b.y + b.h; y++) {
        uint8_t *q = kit_at(p, y);
        if (!look->dust_most) memset(q + b.x, look->board, (size_t)b.w);
        else {
            const uint8_t *s = sponge[y / 8 % SPONGE_H];
            for (int x = b.x, end; x < x1; x = end) {
                end = (x | 7) + 1 < x1 ? (x | 7) + 1 : x1;
                int share = look->dust_mean + look->dust_swing * (s[x / 8 % SPONGE_W] - 128) / 40;
                mixed(q, y, x, end, share < 0 ? 0 : share > look->dust_most ? look->dust_most : share, look->dust, look->board);
            }
        }
        if (!squares || !look->squares) continue;
        if (y % GAP == 0 && y) for (int x = (b.x + STEP - 1) / STEP * STEP; x < x1; x += STEP) q[x] = look->square;
        if (y % STEP == 0) for (int x = LEFT; x < x1; x += GAP) if (x >= b.x) q[x] = look->square;
    }
}
