/* typing_eval.c: made-up typing, to set the numbers of words.c without looking at his recordings. Words of the list (common ones more often) and words
 * nobody knows are typed with fingers that scatter, each behind another word of the list that has nothing to do with it: what the pairs do there is harm.
 * Real sentences: sentence_eval.c. ./typing_eval DIR words hand scatter slips seed [dump]
 * hand 1: as he lands (slanted: low in the upper row, high in the lowest), 0: in the middle of the keys. slips: of 1000 letters so many are left out,
 * so many typed twice or exchanged. DIR/unknown.txt: words that were taken out of DIR/words.txt before. */
#include "hand.h"
static char list[90000][32]; static double upto[90000];
static const char *draw(int n) { /* a word of the list */
    int lo = 0, hi = n - 1;
    double at = dice() * upto[n - 1];
    while (lo < hi) { int mid = (lo + hi) / 2; if (upto[mid] < at) lo = mid + 1; else hi = mid; }
    return list[lo];
}
int main(int c, char **v) {
    static keys k; static word_hand start; static char strange[5000][32];
    int n = 0, m = 0;
    char path[300], w[64];
    double all = 0, count, now = 1000;
    if (c < 7 || !keys_open(&k, v[1])) return 2;
    int want = atoi(v[2]), his = atoi(v[3]), slips = atoi(v[5]);
    double scatter = atof(v[4]);
    seed = (unsigned)atoi(v[6]);
    snprintf(path, sizeof path, "%s/words.txt", v[1]);
    FILE *f = fopen(path, "r"), *d = c > 7 ? fopen(v[7], "w") : 0;
    while (n < 60000 && fscanf(f, "%63s %lf", w, &count) == 2) if (count > 0 && strlen(w) > 1 && strlen(w) < 16 && !strchr(w, '\'')) snprintf(list[n], 32, "%.31s", w), upto[n++] = all += pow(count, .72);
    fclose(f), snprintf(path, sizeof path, "%s/unknown.txt", v[1]);
    if ((f = fopen(path, "r"))) { while (m < 5000 && fscanf(f, "%63s", w) == 1) if (strlen(w) > 3) snprintf(strange[m++], 32, "%.31s", w); fclose(f); }
    layout_hand(&start, 0);
    int good = 0, plain = 0, hurt = 0, row = 0, known = 0, odd_kept = 0, odd_plain = 0;
    static field fi;
    for (int i = 0; i < want; i++) {
        int un = m && i % 5 == 4;
        const char *last = draw(n), *word = un ? strange[(int)(dice() * m)] : draw(n);
        char typed[80], t[64], exact[64] = "", out[80];
        int l = slip(word, slips, t);
        if (l < 1) continue;
        k.use.by = k.words.mines = k.words.dirty = 0, layout_hand(&k.hand, 0);
        snprintf(typed, sizeof typed, "%s ", last), field_new(&fi, &k, KEYS_PROSE, typed);
        if (d) fprintf(d, "%s %d %d", word, un, l);
        for (int j = 0; j < l; j++) {
            int x, y, e = (int)strlen(exact);
            aim(&start, t[j], his, scatter, &x, &y);
            exact[e] = (char)hit(&k, x, y), exact[e + 1] = 0;
            if (d) fprintf(d, " %d %d", x, y);
            tap(&fi, &now, x, y);
        }
        if (d) fputc('\n', d);
        int in = 0;
        for (int j = 0; j < k.cells; j++) in |= !strcmp(k.cell[j], word);
        tap(&fi, &now, 500, 1270);
        snprintf(typed, sizeof typed, "%s %s ", last, word), snprintf(out, sizeof out, "%.79s", fi.s);
        int right = !strcmp(out, typed), was = !strcmp(exact, word);
        if (un) odd_plain += was, odd_kept += was && right;
        else known++, good += right, plain += was, hurt += was && !right, row += in || right;
    }
    printf("known words: right %.1f %% (without correction %.1f %%), made wrong %d of %d, right or in the row %.1f %%;  unknown words typed well and left alone: %.1f %%\n",
           100. * good / known, 100. * plain / known, hurt, plain, 100. * row / known, odd_plain ? 100. * odd_kept / odd_plain : 0);
    if (d) fclose(d);
    k.use.by = 0, keys_close(&k);
}
