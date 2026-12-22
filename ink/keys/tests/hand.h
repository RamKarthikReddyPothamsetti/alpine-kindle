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
#endif
