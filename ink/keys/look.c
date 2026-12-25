/* look.c: how the keys look, and nothing else: straight even keys with letters by hand, every letter always the same (his, 21 Dec 2026: "YES! THIS WORKS!").
 * The keys are of two colours, so that the display's quick modes can draw them: their greys are fine even patterns of dots, which look grey at 300 dots an inch. Letters have the smooth edge of the pen.
 * A pressed key turns dark. The colours come from the look the kit is set to (kit_use): dark mode is the same with the two changed over. */
#include "keys.h"
#include <string.h>

/* The measures. Dots of 16 that are ink: */
enum { GROUND = 1, SPECIAL = 3, FULL = 16, EMPTY = 0 };
enum { ROUND = 6, ROUND_QUICK = 5, DEEP = 4, HIGH = 2, EDGE = 2, BAR_W = 120, BAR_H = 4, BAR_UP = 34, HALO = 8, WORD_EDGE = 8 };
static const float LETTER = 40, LETTER_W = 3.75f, WORD = 28, WORD_W = 3.15f, SMALL = 30.4f, SMALL_W = 2.85f, SMALL_WORD = 24.8f, SMALL_WORD_W = 2.8f, SIGN_W = 1.65f, BASE = .3625f, ARROW = 15;
/* Letters: height of a capital and width of the pen; a full stop must be seen: SIGN_W times as thick. BASE: from the middle of a key down to the line, of the height. */

static void pattern(paper *p, box b, int round, int many) {
    static const uint8_t order[4][4] = {{0, 8, 2, 10}, {12, 4, 14, 6}, {3, 11, 1, 9}, {15, 7, 13, 5}};
    uint8_t ink = kit_now()->line, none = kit_now()->inside;
    box c = box_cut(b, box_cut(p->clip, (box){0, 0, p->w, p->h}));
    for (int y = c.y; y < c.y + c.h; y++) {
        int up = y - b.y < round ? round - (y - b.y) : b.y + b.h - 1 - y < round ? round - (b.y + b.h - 1 - y) : 0, in = 0;
        if (up) in = round; /* a small square is missing at each corner, as at the blocks of Home */
        uint8_t *q = p->px + (long)y * p->stride;
        for (int x = c.x > b.x + in ? c.x : b.x + in; x < c.x + c.w && x < b.x + b.w - in; x++) q[x] = order[y & 3][x & 3] < many ? ink : none;
    }
}
static void arrow(kit_pen *k, int code, float x, float y) {
    float dx = code == C_LEFT ? -1 : code == C_RIGHT, dy = code == C_UP ? -1 : code == C_DOWN, a = ARROW, tipx = x + dx * a, tipy = y + dy * a, h = a * .6f;
    kit_line(k, KIT_P({x - dx * a, y - dy * a}, {tipx, tipy}), SMALL_W, .1f, 1);
    kit_lines(k, KIT_P({tipx - dx * h + dy * h, tipy - dy * h + dx * h}, {tipx, tipy}, {tipx - dx * h - dy * h, tipy - dy * h - dx * h}), SMALL_W, .1f, 1);
}
static void label(paper *p, const key_spot *s) {
    char t[sizeof s->label];
    const char *c = s->label;
    int quick = s->look == KEY_QUICK || s->look == KEY_ON, one = c[0] && !c[1], dark = s->look == KEY_GO || s->look == KEY_ON;
    float x = (float)s->b.x + (float)s->b.w / 2, y = (float)s->b.y + (float)s->b.h / 2, size = one ? quick ? SMALL : LETTER : quick ? SMALL_WORD : WORD;
    float w = one ? quick ? SMALL_W : LETTER_W : quick ? SMALL_WORD_W : WORD_W;
    unsigned seed = 1;
    for (; *c; c++) seed = seed * 31 + (unsigned char)*c;
    kit_pen k = kit_take(p, seed % 4000 + 1);
    k.calm = 1, k.turned = dark;
    if (s->code <= C_LEFT && s->code >= C_RIGHT) { arrow(&k, s->code, x, y); return; }
    if (s->code == ' ' && !*s->label) { pattern(p, (box){(int)x - BAR_W / 2, s->b.y + s->b.h - BAR_UP, BAR_W, BAR_H}, 0, FULL); return; }
    if (one && strchr(".,:;'\"", *s->label)) w *= SIGN_W;
    kit_hand_fit(s->label, size, s->b.w - 2 * WORD_EDGE, t, sizeof t);
    kit_pen halo = k;
    if (s->look == KEY_SPECIAL) kit_write(&halo, t, x, y + BASE * size, size, KIT_MIDDLE, w + HALO, 0); /* the grey of the key keeps away from the word */
    kit_write(&k, t, x + (one ? 1 : 0), y + BASE * size, size, KIT_MIDDLE, w, 1);
}
/* Each key is a block, seen from the same corner as everything else: a front, and a black side at the right and above. A key that is pressed, or is on, is the negative. */
static void draw_key(paper *p, const key_spot *told, int pressed) {
    key_spot now = *told, *s = &now;
    const int quick = s->look == KEY_QUICK || s->look == KEY_ON, round = quick ? ROUND_QUICK : ROUND;
    if (pressed) s->look = s->look == KEY_GO ? KEY_PLAIN : s->look == KEY_ON ? KEY_QUICK : quick ? KEY_ON : KEY_GO;
    const int dark = s->look == KEY_GO || s->look == KEY_ON;
    const box b = s->b;
    pattern(p, (box){b.x, b.y - HIGH, b.w + DEEP, b.h + HIGH}, 0, GROUND);
    for (int i = DEEP; i > 0; i -= 2) pattern(p, (box){b.x + i, b.y - (i * HIGH + DEEP - 1) / DEEP, b.w, b.h}, round, FULL);
    if (dark) pattern(p, (box){b.x + DEEP, b.y - HIGH + EDGE, b.w - EDGE, b.h - EDGE}, round, EMPTY);
    pattern(p, b, round, FULL);
    if (!dark) pattern(p, (box){b.x + EDGE, b.y + EDGE, b.w - 2 * EDGE, b.h - 2 * EDGE}, round - 1, s->look == KEY_SPECIAL ? SPECIAL : EMPTY);
    label(p, s);
}
static int same(const key_spot *a, const key_spot *b) { return a->look == b->look && a->code == b->code && !memcmp(&a->b, &b->b, sizeof a->b) && !strcmp(a->label, b->label); }
/* The keys from number `from` on in one part of the keyboard: only those that changed, or all of it when they lie elsewhere now. */
static box part(keys *k, paper *p, int from, int n, int old, int olds, box all) {
    int moved = k->whole || n != olds;
    box changed = {0, 0, 0, 0};
    for (int i = 0; i < n && !moved; i++) moved = memcmp(&k->map.k[from + i].b, &k->drawn.k[old + i].b, sizeof(box)) != 0;
    if (moved) pattern(p, all, 0, GROUND), changed = all;
    for (int i = 0; i < n; i++) {
        const key_spot *s = &k->map.k[from + i];
        int now = k->pressed.w && !memcmp(&k->pressed, &s->b, sizeof(box)), was = k->drawn_pressed.w && !memcmp(&k->drawn_pressed, &s->b, sizeof(box));
        if (!moved && now == was && same(s, &k->drawn.k[old + i])) continue;
        draw_key(p, s, now);
        changed = box_join(changed, (box){s->b.x, s->b.y - HIGH, s->b.w + DEEP, s->b.h + HIGH});
    }
    return changed;
}
box keys_draw(keys *k, paper *p) {
    if (k->drawn_line != kit_now()->line) k->whole = 1;
    const key_board *all = layout_board(k->map.turned);
    box row = {0, all->quick, all->w, QUICK_H}, rest = {0, row.y + QUICK_H, all->w, all->h - row.y - QUICK_H};
    box a = part(k, p, 0, k->map.quick, 0, k->drawn.quick, row);
    box b = part(k, p, k->map.quick, k->map.n - k->map.quick, k->drawn.quick, k->drawn.n - k->drawn.quick, rest);
    k->drawn = k->map, k->drawn_pressed = k->pressed, k->drawn_line = kit_now()->line, k->whole = 0;
    return box_join(a, b);
}
void keys_again(keys *k) { k->whole = 1; }
