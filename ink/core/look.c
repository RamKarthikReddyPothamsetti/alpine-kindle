#include <string.h>
#include "look.h"

box look_card(int n) { return (box){72 + n % 2 * (CARD_W + 72), 64 + n / 2 * (CARD_H + 76), CARD_W, CARD_H}; }
void look_cards(paper *p, int none, int page, int pages) {
    kit_fill(p, p->clip, 255);
    if (none) kit_text(p, 0, 36, 360, 700, "Nothing is open", 0);
    for (int i = 0; pages > 1 && i < pages; i++) kit_fill(p, (box){p->w / 2 - pages * 20 + i * 40, 1410, 20, i == page ? 20 : 6}, 0);
}
void look_frame(paper *p, int n, const char *name) {
    box b = look_card(n);
    kit_fill(p, (box){b.x - 4, b.y - 4, b.w + 8, b.h + 8}, 0);
    kit_text(p, 0, 30, b.x, b.y + b.h + 16, name, 0);
}
void look_where(paper *p, box w, int top, int rows) {
    if (rows <= w.h) return;
    int bar = (int)((long long)w.h * w.h / rows);
    if (bar < 60) bar = 60;
    kit_fill(p, (box){w.x + w.w - 18, w.y + (int)((long long)(w.h - bar) * top / (rows - w.h)), 6, bar}, 0);
}
void look_starts(paper *p, const char *name) { kit_text(p, 0, 48, (p->w - kit_width(0, 48, name)) / 2, 640, name, 0); }

static int radius(int step) { return 30 + 40 * step; }
box look_ring_box(int x, int y, int step) { int r = radius(step); return box_cut((box){x - r, y - r, 2 * r + 1, 2 * r + 1}, (box){0, 0, 1072, 1448}); }
/* It turns the dots over, so it shows on white and on black. */
void look_ring(paper *p, int x, int y, int step) {
    box b = box_cut(look_ring_box(x, y, step), p->clip);
    int out = radius(step), in = out - 8;
    for (int j = b.y; j < b.y + b.h; j++) for (int i = b.x; i < b.x + b.w; i++) {
        int d = (i - x) * (i - x) + (j - y) * (j - y);
        if (d <= out * out && d >= in * in) p->px[(long)j * p->stride + i] ^= 255;
    }
}

/* Twice the mean of 7 by 7 dots, which is close to a round blur of sigma 2.8; then a 4 x 4 pattern makes four greys of it. Plain loops over whole
 * rows: the compiler turns them into NEON. The sums keep as many bits as fit into 16: white ends as 7 * (7 * (255 * 49 >> 2) >> 3). */
void look_soften(uint8_t *px, int w, int n, int stride) {
    enum { WIDE = 1072, PAD = 6, WHITE = 7 * (7 * (255 * 49 >> 2) >> 3), GREY = WHITE / 3 };
    static const uint8_t pattern[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    uint16_t once[7][WIDE], twice[7][WIDE], sum1[WIDE] = {0}, sum2[WIDE] = {0}, add[WIDE], across[WIDE + PAD];
    uint8_t row[WIDE + 2 * PAD];
    if (w > WIDE || n < 1) return;
    memset(once, 0, sizeof once), memset(twice, 0, sizeof twice);
    for (int y = -PAD; y < n + PAD; y++) { /* beyond an edge its own row goes on */
        uint16_t *o = once[(y + 14) % 7], *t = twice[(y + 14) % 7];
        memcpy(row + PAD, px + (long)(y < 0 ? 0 : y < n ? y : n - 1) * stride, (size_t)w);
        memset(row, row[PAD], PAD), memset(row + PAD + w, row[PAD + w - 1], PAD);
        for (int x = 0; x < w + PAD; x++) across[x] = (uint16_t)(row[x] + row[x + 1] + row[x + 2] + row[x + 3] + row[x + 4] + row[x + 5] + row[x + 6]);
        for (int x = 0; x < w; x++) {
            uint16_t new = (uint16_t)((across[x] + across[x + 1] + across[x + 2] + across[x + 3] + across[x + 4] + across[x + 5] + across[x + 6]) >> 2);
            sum1[x] = (uint16_t)(sum1[x] + new - o[x]), o[x] = new;
        }
        for (int x = 0; x < w; x++) {
            uint16_t new = sum1[x] >> 3;
            sum2[x] = (uint16_t)(sum2[x] + new - t[x]), t[x] = new;
        }
        if (y < PAD) continue;
        for (int x = 0; x < w; x++) add[x] = (uint16_t)((2 * pattern[y & 3][x & 3] + 1) * GREY / 32);
        uint8_t *to = px + (long)(y - PAD) * stride;
        for (int x = 0; x < w; x++) {
            uint16_t v = (uint16_t)(sum2[x] + add[x]);
            to[x] = (uint8_t)((v >= GREY ? 85 : 0) + (v >= 2 * GREY ? 85 : 0) + (v >= 3 * GREY ? 85 : 0));
        }
    }
}
