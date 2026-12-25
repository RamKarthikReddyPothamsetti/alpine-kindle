/* look.c: see look.h. The pieces are built of blocks, as everything in the house. A white one has white fronts and black lines, a black one is its negative; in the dark look the
 * two ways change places, so white stays white. */
#include "look.h"
#include <stdlib.h>
enum { EDGE = 14 };
static int dark(void) { return kit_now()->board < 128; }
box look_square(const place *b, int q) { const int c = b->turned ? 7 - (q & 7) : q & 7, r = b->turned ? q >> 3 : 7 - (q >> 3); return (box){b->x + c * b->s, b->y + r * b->s, b->s, b->s}; }
int look_at(const place *b, int x, int y) {
    if (x < b->x || y < b->y || x >= b->x + 8 * b->s || y >= b->y + 8 * b->s) return -1;
    const int c = (x - b->x) / b->s, r = (y - b->y) / b->s;
    return b->turned ? r * 8 + 7 - c : (7 - r) * 8 + c;
}
box look_board(const place *b) { return (box){b->x - 5, b->y - EDGE, 8 * b->s + EDGE + 11, 8 * b->s + EDGE + 5}; }

/* ---- a piece ---- */
typedef struct { kit_pen k; float x, y, u; int black; } hand;
static kit_pt at(const hand *h, float x, float y) { return (kit_pt){h->x + x * h->u, h->y + y * h->u}; }
static void form(hand *h, const float *xy, int n, float deep) { /* an outline with straight sides, its side to the right and above it */
    kit_pt p[16], far[16];
    for (int i = 0; i < n; i++) p[i] = at(h, xy[2 * i], xy[2 * i + 1]), far[i] = at(h, xy[2 * i] + deep, xy[2 * i + 1] - deep / 2);
    const float w = (h->black ? 2.4f : 3.6f) * h->u;
    h->k.turned = h->black;
    const int side = h->black ? 0 : 1; /* the side is black either way */
    kit_shape(&h->k, far, n, w, side);
    for (int i = 0; i < n; i++) { const int j = (i + 1) % n; const kit_pt q[4] = {p[i], p[j], far[j], far[i]}; kit_shape(&h->k, q, 4, side ? w : 0, side); }
    if (h->black) kit_line(&h->k, (const kit_pt[]){p[n - 1], far[n - 1]}, 2, w, .2f, 1);
    kit_shape(&h->k, p, n, w, 0);
}
static void stone(hand *h, float x, float y, float w, float high) { form(h, (const float[]){x, y, x + w, y, x + w, y + high, x, y + high}, 4, 9); }
void look_piece(paper *p, int piece, float x, float y, float s) {
    hand h = {.k = kit_take(p, 400 + (unsigned)abs(piece)), .x = x, .y = y, .u = s / 120, .black = (piece < 0) ^ dark()};
    h.k.calm = 1;
    const int kind = abs(piece);
    if (kind == PAWN) { stone(&h, 31, 80, 50, 27), stone(&h, 42, 52, 28, 28); return; }
    stone(&h, 25, 89, 62, 18);
    if (kind == ROOK) { stone(&h, 36, 54, 40, 35), stone(&h, 26, 39, 60, 16); for (int i = 0; i < 3; i++) stone(&h, 26 + 23.f * (float)i, 24, 14, 15); }
    if (kind == KNIGHT) {
        stone(&h, 44, 54, 34, 35), stone(&h, 60, 14, 14, 18), stone(&h, 22, 30, 54, 26);
        kit_pt e = at(&h, 38, 41);
        kit_disc(&h.k, e.x, e.y, 3.8f * h.u, 1);
        kit_line(&h.k, (const kit_pt[]){at(&h, 23, 49), at(&h, 34, 49)}, 2, 3 * h.u, .2f, 1);
    }
    if (kind == BISHOP) {
        stone(&h, 42, 58, 28, 31), form(&h, (const float[]){56, 14, 74, 38, 66, 58, 46, 58, 38, 38}, 5, 8);
        kit_line(&h.k, (const kit_pt[]){at(&h, 62, 27), at(&h, 53, 42)}, 2, 4 * h.u, .2f, 1);
    }
    if (kind == QUEEN) {
        stone(&h, 40, 58, 32, 31), form(&h, (const float[]){30, 58, 20, 24, 40, 42, 56, 16, 72, 42, 92, 24, 82, 58}, 7, 8);
        for (int i = 0; i < 3; i++) { kit_pt q = at(&h, 20 + 36.f * (float)i, i == 1 ? 14 : 22); h.k.turned = 0, kit_disc(&h.k, q.x, q.y, 6.4f * h.u, !h.black), kit_disc(&h.k, q.x, q.y, 4.4f * h.u, 1); }
    }
    if (kind == KING) {
        stone(&h, 40, 58, 32, 31), stone(&h, 28, 38, 56, 21);
        const float bar[24] = {52, 38, 52, 25, 42, 25, 42, 16, 52, 16, 52, 7, 61, 7, 61, 16, 71, 16, 71, 25, 61, 25, 61, 38};
        form(&h, bar, 12, 5);
    }
}

/* ---- the board ---- */
static void dotted(paper *p, box b) { /* a dark square: small dots, in every second place */
    box c = box_cut(b, p->clip);
    const uint8_t ink = kit_now()->line;
    for (int y = c.y; y < c.y + c.h; y++) {
        uint8_t *row = p->px + (long)y * p->stride;
        const int v = (y - b.y) & 7, half = v >= 4 ? 4 : 0;
        if ((v & 3) > 2) continue;
        for (int x = c.x; x < c.x + c.w; x++) if (((x - b.x + half) & 7) < 3) row[x] = ink;
    }
}
static void frame(paper *p, box b, int far, int w) { /* a line inside a square, all around, or only `far` from each corner */
    const uint8_t ink = kit_now()->line, free = kit_now()->inside;
    for (int pass = 0; pass < 2; pass++) {
        const int g = pass ? 4 : 1, t = pass ? w : w + 6, l = far ? far + (pass ? 0 : 3) : b.w - 2 * g;
        const uint8_t v = pass ? ink : free;
        for (int i = 0; i < 4; i++) {
            const int x = i & 1 ? b.x + b.w - g - l : b.x + g, y = i & 2 ? b.y + b.h - g - t : b.y + g, u = i & 1 ? b.x + b.w - g - t : b.x + g, z = i & 2 ? b.y + b.h - g - l : b.y + g;
            kit_fill(p, (box){x, y, l, t}, v), kit_fill(p, (box){u, z, t, l}, v);
        }
    }
}
void look_draw(paper *p, const place *b, const board *now, const uint8_t marks[64]) {
    const int s = b->s, n = 8 * s;
    const box all = {b->x, b->y, n, n};
    if (!box_empty(box_cut(look_board(b), p->clip))) {
        kit_pen k = kit_take(p, 81);
        const float x = (float)b->x, y = (float)b->y, e = EDGE, f = (float)n;
        k.calm = 1;
        kit_shape(&k, KIT_P({x, y}, {x + e, y - e * .7f}, {x + f + e, y - e * .7f}, {x + f + e, y + f - e * .7f}, {x + f, y + f}, {x + f, y}), 3, 1);
        kit_fill(p, all, kit_now()->inside), kit_shape(&k, KIT_P({x, y}, {x + f, y}, {x + f, y + f}, {x, y + f}), 5, -1);
    }
    for (int q = 0; q < 64; q++) {
        const box c = look_square(b, q);
        if (box_empty(box_cut(c, p->clip))) continue;
        if ((((q >> 3) + q) & 1) == dark()) dotted(p, c); /* a1 is a dark one. In the dark look the dots are light: then they lie on the light ones */
        if (marks[q] & MARK_LAST) frame(p, c, s / 5, 5);
        if (now->at[q]) look_piece(p, now->at[q], (float)c.x, (float)c.y, (float)s);
        if (marks[q] & MARK_PICKED) frame(p, c, 0, 7);
        if (marks[q] & MARK_TAKES) frame(p, c, s / 3, 10);
        if (marks[q] & MARK_GOES) { kit_pen k = kit_take(p, 90); k.calm = 1; kit_disc(&k, c.x + s / 2.f, c.y + s / 2.f, s * .155f, 0), kit_disc(&k, c.x + s / 2.f, c.y + s / 2.f, s * .115f, 1); }
    }
}
