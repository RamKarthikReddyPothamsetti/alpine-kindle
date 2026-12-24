/* hand.h: made-up fingers for the evals: they land and slip as his do. */
#ifndef HAND_H
#define HAND_H
#include "field.h"
static unsigned seed;
static double dice(void) { seed = seed * 1103515245u + 12345u; return ((seed >> 8) & 0x7FFFFF) / 8388608.; }
static double bell(void) { double s = 0; for (int i = 0; i < 12; i++) s += dice(); return s - 6; }
/* The word as his fingers type it: of 1000 letters `slips` are left out, so many are typed twice or exchanged. Returns its length. */
static int slip(const char *word, int slips, char *t) {
    int l = 0;
    for (int j = 0; word[j]; j++) {
        double r = dice() * 1000;
        if (r < slips) continue;
        t[l++] = word[j];
        if (r < 1.5 * slips) t[l++] = word[j];
        else if (r < 2.5 * slips && l > 1) { char x = t[l - 1]; t[l - 1] = t[l - 2], t[l - 2] = x; }
    }
    t[l] = 0;
    return l;
}
/* Where a finger lands for a letter. his 1: slanted, low in the upper row and high in the lowest; 0: in the middle of the key. */
static void aim(const word_hand *start, char letter, int his, double scatter, int *x, int *y) {
    static const double down[3] = {30, 9, -6};
    int q = letter - 'a', r = (int)((start->y[q] - KEYS_Y) / KEY_STEP), side = start->x[q] < 536 ? -13 : 12;
    *x = (int)(start->x[q] + (his ? side : 0) + bell() * scatter), *y = (int)(start->y[q] + (his ? down[r] : 0) + bell() * scatter * .85);
    *y = *y < KEYS_Y ? KEYS_Y : *y;
}
static void tap(field *f, double *now, int x, int y) { field_raw(f, *now, 0, 1, x, y), field_raw(f, *now + 90, 0, 0, x, y), *now += 180; }
/* What the key says he hit there. */
static int hit(const keys *k, int x, int y) { int s = layout_at(&k->map, &k->hand, x, y); return s >= 0 && k->map.k[s].code > 0 ? k->map.k[s].code : 0; }
static inline int code_at(const keys *k, int code, int *x, int *y) { for (int i = 0; i < k->map.n; i++) if (k->map.k[i].code == code) { box b = k->map.k[i].b; *x = b.x + b.w / 2, *y = b.y + b.h / 2; return 1; } return 0; }
static inline void press(field *f, double *now, int code) { int x, y; if (code_at(f->k, code, &x, &y)) tap(f, now, x, y); }
/* From letter to letter, slower at the turns, which come out round. A finger passes to the right of the keys and low. */
static inline void slide(field *f, double *now, const word_hand *h, const char *word, double scatter) {
    enum { MOST = 500 };
    double x[MOST], y[MOST], lx = 0, ly = 0;
    int n = 0;
    for (const char *c = word; *c; c++) {
        if (c > word && *c == c[-1]) continue;
        double tx = h->x[*c - 'a'] + 14 + .07 * (536 - h->x[*c - 'a']) + bell() * scatter, ty = h->y[*c - 'a'] + 18 + bell() * scatter * .85;
        int m = c == word ? 1 : 4 + (int)(hypot(tx - lx, ty - ly) / 24);
        for (int i = 1; i <= m && n < MOST; i++, n++) { double t = (double)i / m; t = t * t * (3 - 2 * t), x[n] = lx + (tx - lx) * t, y[n] = ly + (ty - ly) * t; if (m == 1) x[n] = tx, y[n] = ty; }
        lx = tx, ly = ty;
    }
    for (int i = 0; i < n; i++) { int a = i ? i - 1 : i, b = i < n - 1 ? i + 1 : i; field_raw(f, *now, 0, 1, (int)((x[a] + x[i] + x[b]) / 3), (int)((y[a] + y[i] + y[b]) / 3)), *now += 12; }
    field_raw(f, *now, 0, 0, (int)x[n - 1], (int)y[n - 1]), *now += 150;
}
/* 1: it has two letters that differ, else it cannot be slid. */
static inline int turns(const char *w) { for (; w[1]; w++) if (w[0] != w[1]) return 1; return 0; }
#endif
