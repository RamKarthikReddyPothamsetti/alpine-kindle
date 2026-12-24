/* replay.c: his recorded typing and slides through touch.c and the whole keyboard. Prints what comes out. ./replay DIR [-v] */
#include "field.h"
#include "data.h"
static int words(const char *a, const char *b, int *all) { /* how many words are the same; 0 when a word is missing or too many */
    char x[2000], y[2000], *p, *q, *r = 0, *s = 0; int n = 0, i = 0, j = 0;
    snprintf(x, sizeof x, "%s", a), snprintf(y, sizeof y, "%s", b);
    p = strtok_r(x, " ", &r), q = strtok_r(y, " ", &s);
    while (p || q) { n += p && q && !strcmp(p, q); if (p) i++, p = strtok_r(0, " ", &r); if (q) j++, q = strtok_r(0, " ", &s); }
    *all = j;
    return i == j ? n : 0;
}
int main(int c, char **v) {
    static keys k; static field f;
    int talk = c > 2;
    const point *p = typing;
    if (c < 2 || !keys_open(&k, v[1])) return 2;
    double t = 1000;
    for (int i = 0, all, right = 0, sum = 0; i < 5; i++) {
        k.words.dirty = 0, k.words.mines = 0, layout_hand(&k.hand, 0); /* each from the start: nothing learned yet */
        field_new(&f, &k, KEYS_PROSE, ""), k.words.mines = 0, layout_hand(&k.hand, 0);
        for (int j = 0; j < typing_n[i]; j++, p++) field_raw(&f, t + p->t, 0, p->x >= 0, p->x, p->y);
        t += 1e5, field_time(&f, t);
        int n = words(f.s, typing_text[i], &all);
        right += n, sum += all;
        printf("typing %d: %d of %d%s%s\n", i, n, all, talk ? "  " : "", talk ? f.s : "");
        if (i == 4) printf("TYPING %d of %d\n", right, sum);
    }
    int first[3] = {0}, three[3] = {0}, all[3] = {0};
    p = slides;
    for (int i = 0; i < 64; i++) {
        field_new(&f, &k, KEYS_PROSE, "");
        for (int j = 0; j < slides_n[i]; j++, p++) field_raw(&f, t + p->t, 0, p->x >= 0, p->x, p->y);
        t += 1e4;
        char want[40]; int s = slides_word[i].set, in = 0;
        snprintf(want, sizeof want, "%s ", slides_word[i].word);
        for (int j = 0; j < k.cells; j++) in |= !strcmp(k.cell[j], slides_word[i].word);
        all[s]++, first[s] += !strcmp(f.s, want), three[s] += in && f.s[0];
        if (talk && strcmp(f.s, want)) printf("  %s: got \"%s\" (%s, %s, %s)\n", want, f.s, k.cell[0], k.cell[1], k.cell[2]);
        keys_delete(&k, 0); /* nothing is learned from it */
    }
    for (int s = 1; s < 3; s++) printf("SLIDES set %d: %d of %d, %d in the row\n", s, first[s], all[s], three[s]);
    if (k.missed) printf("MISSED %d\n", k.missed);
    keys_close(&k);
}
