/* typing_eval.c: made-up typing, to set the numbers of words.c without looking at his recordings. Words of the list (common ones more often) and words
 * nobody knows are typed with fingers that scatter. ./typing_eval DIR words hand scatter slips seed [dump]
 * hand 1: as he lands (slanted: low in the upper row, high in the lowest), 0: in the middle of the keys. slips: of 1000 letters so many are left out,
 * so many typed twice or exchanged. DIR/unknown.txt: words that were taken out of DIR/words.txt before. */
#include "field.h"
static unsigned seed;
static double dice(void) { seed = seed * 1103515245u + 12345u; return ((seed >> 8) & 0x7FFFFF) / 8388608.; }
static double bell(void) { double s = 0; for (int i = 0; i < 12; i++) s += dice(); return s - 6; }
int main(int c, char **v) {
    static keys k; static word_hand start; static char list[90000][32], strange[5000][32]; static double upto[90000];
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
    layout_hand(&start);
    int good = 0, plain = 0, hurt = 0, row = 0, known = 0, odd_kept = 0, odd_plain = 0;
    static field fi;
    for (int i = 0; i < want; i++) {
        int un = m && i % 5 == 4, lo = 0, hi = n - 1;
        double at = dice() * all;
        while (lo < hi) { int mid = (lo + hi) / 2; if (upto[mid] < at) lo = mid + 1; else hi = mid; }
        const char *word = un ? strange[(int)(dice() * m)] : list[lo];
        char typed[80], t[64], exact[64] = "", out[80]; int l = 0;
        for (int j = 0; word[j]; j++) {
            double r = dice() * 1000;
            if (r < slips) continue;
            t[l++] = word[j];
            if (r < 1.5 * slips) t[l++] = word[j];
            else if (r < 2.5 * slips && l > 1) { char x = t[l - 1]; t[l - 1] = t[l - 2], t[l - 2] = x; }
        }
        t[l] = 0;
        if (l < 1) continue;
        k.use.by = 0;
        field_new(&fi, &k, KEYS_PROSE, "");
        if (d) fprintf(d, "%s %d %d", word, un, l);
        for (int j = 0; j < l; j++) {
            static const double down[3] = {30, 9, -6};
            int q = t[j] - 'a', r = (int)((start.y[q] - KEYS_Y) / KEY_STEP), side = start.x[q] < 536 ? -13 : 12;
            int x = (int)(start.x[q] + (his ? side : 0) + bell() * scatter), y = (int)(start.y[q] + (his ? down[r] : 0) + bell() * scatter * .85);
            y = y < KEYS_Y ? KEYS_Y : y;
            int s = layout_at(&k.map, &k.hand, x, y), e = (int)strlen(exact);
            if (s >= 0 && k.map.k[s].code > 0) exact[e] = (char)k.map.k[s].code, exact[e + 1] = 0;
            if (d) fprintf(d, " %d %d", x, y);
            field_raw(&fi, now, 0, 1, x, y), field_raw(&fi, now + 90, 0, 0, x, y), now += 180;
        }
        if (d) fputc('\n', d);
        int in = 0;
        for (int j = 0; j < k.cells; j++) in |= !strcmp(k.cell[j], word);
        field_raw(&fi, now, 0, 1, 500, 1270), field_raw(&fi, now + 90, 0, 0, 500, 1270), now += 180;
        snprintf(typed, sizeof typed, "%s ", word), snprintf(out, sizeof out, "%.70s", fi.s);
        int right = !strcmp(out, typed), was = !strcmp(exact, word);
        if (un) odd_plain += was, odd_kept += was && right;
        else known++, good += right, plain += was, hurt += was && !right, row += in || right;
    }
    printf("known words: right %.1f %% (without correction %.1f %%), made wrong %.2f %%, right or in the row %.1f %%;  unknown words typed well and left alone: %.1f %%\n",
           100. * good / known, 100. * plain / known, 100. * hurt / known, 100. * row / known, odd_plain ? 100. * odd_kept / odd_plain : 0);
    if (d) fclose(d);
    k.use.by = 0, keys_close(&k);
}
