/* sentence_eval.c: what the word before is good for. Whole sentences, typed or slid with fingers that scatter, once each round.
 * ./sentence_eval DIR sentences.txt type|slide half rounds hand scatter slips seed [-v]
 * half 1 and 2: every second sentence (the numbers of pairs.c were set with half 1 only), 0: all. hand, scatter, slips: hand.h; for slides scatter is how
 * far beside a letter the finger turns. With pairs.bin in DIR and without it the fingers do the same. -v: which words went wrong. Nothing is learned. */
#include "hand.h"
static int code_at(const keys *k, int code, int *x, int *y) { for (int i = 0; i < k->map.n; i++) if (k->map.k[i].code == code) { box b = k->map.k[i].b; *x = b.x + b.w / 2, *y = b.y + b.h / 2; return 1; } return 0; }
static void press(field *f, double *now, int code) { int x, y; if (code_at(f->k, code, &x, &y)) tap(f, now, x, y); }
/* From letter to letter, slower at the turns, which come out round. A finger passes to the right of the keys and low. */
static void slide(field *f, double *now, const word_hand *h, const char *word, double scatter) {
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
static void forget(keys *k) { k->use.by = k->words.mines = k->words.dirty = 0, layout_hand(&k->hand, 0); }
static int turns(const char *w) { for (; w[1]; w++) if (w[0] != w[1]) return 1; return 0; }
int main(int c, char **v) {
    static keys k; static field fi; static word_hand start;
    char line[400];
    if (c < 10 || !keys_open(&k, v[1])) return 2;
    int slides = !strcmp(v[3], "slide"), half = atoi(v[4]), rounds = atoi(v[5]), his = atoi(v[6]), slips = atoi(v[8]), talk = c > 10;
    int all[2] = {0}, right[2] = {0}, plain[2] = {0}, hurt[2] = {0}, row = 0; /* 0: words of the list, 1: others */
    double scatter = atof(v[7]), now = 1000;
    FILE *f = fopen(v[2], "r");
    if (!f) return 2;
    layout_hand(&start, 0), seed = (unsigned)atoi(v[9]);
    for (int r = 0; r < rounds; r++, rewind(f)) for (int number = 0; fgets(line, sizeof line, f); number++) {
        if (half && number % 2 != half - 1) continue;
        char *rest = 0;
        forget(&k), field_new(&fi, &k, KEYS_PROSE, "");
        for (char *w = strtok_r(line, " \n", &rest); w; w = strtok_r(0, " \n", &rest)) {
            int len = (int)strlen(w), end = strchr(".,", w[len - 1]) ? w[len - 1] : ' ', from = (int)strlen(fi.s), in = 0;
            char t[80], exact[80] = "";
            if (end != ' ') w[len - 1] = 0;
            int other = words_have(&k.words, w) < 0;
            if (slides && turns(w)) { slide(&fi, &now, &start, w, scatter); if (end != ' ') press(&fi, &now, end); }
            else {
                int n = slides ? (int)strlen(strcpy(t, w)) : slip(w, slips, t);
                for (int i = 0; i < n; i++) { int x, y; aim(&start, t[i], his, slides ? 0 : scatter, &x, &y), exact[i] = (char)hit(&k, x, y), exact[i + 1] = 0, tap(&fi, &now, x, y); }
                if (!n) continue;
                for (int i = 0; i < k.cells; i++) in |= !strcmp(k.cell[i], w);
                press(&fi, &now, end);
            }
            forget(&k);
            const char *got = fi.s + from + (fi.s[from] == ' ');
            int good = !strncmp(got, w, strlen(w)) && got[strlen(w)] == end, was = !strcmp(exact, w);
            if (slides) for (int i = 0; i < k.cells; i++) in |= !strcmp(k.cell[i], w);
            all[other]++, right[other] += good, plain[other] += was, hurt[other] += was && !good, row += in || good;
            if (talk && !good) printf("%s %s: \"%s\", got \"%s\"\n", was ? "MADE WRONG" : "wrong", w, exact, got);
            if (end != ' ' && rest && *rest && *rest != '\n' && !slides) press(&fi, &now, ' ');
        }
    }
    printf("%d words of the list: right %.2f %% (as typed %.2f %%), right or in the row %.2f %%, MADE WRONG %d;  %d others: right %d, MADE WRONG %d\n",
           all[0], 100. * right[0] / all[0], 100. * plain[0] / all[0], 100. * row / (all[0] + all[1]), hurt[0], all[1], right[1], hurt[1]);
    fclose(f), forget(&k), keys_close(&k);
}
