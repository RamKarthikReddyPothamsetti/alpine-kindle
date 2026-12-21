/* slide_real.c - his own slides (tests/real-slides.json, as text on stdin: "word n" and n lines "ms x y") through the same steps as
 * suggest.h: filling the gaps, the tests that make it a slide, the word. Prints one line a slide and the sum. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "words.h"
#include "slide_word.h"
#define PATH 512
static int path[PATH][2], ms_[PATH], np;
static void add(int x, int y, int ms) {
    if (np > 0) {
        int l = np - 1, lx = path[l][0], ly = path[l][1];
        for (int t = ms_[l] + 15; t < ms - 8 && np < PATH - 1; t += 15) path[np][0] = lx, path[np][1] = ly, ms_[np] = t, np++;
    }
    if (np < PATH) path[np][0] = x, path[np][1] = y, ms_[np] = ms, np++;
}
int main(int argc, char **argv) {
    words *w = words_open(argv[1]);
    int quiet = argc > 2;
    if (!w) return 2;
    static const char *rows[3] = {"qwertyuiop", "asdfghjkl", "zxcvbnm"};
    static const int x0[3] = {71, 123, 219}, y0[3] = {1053, 1157, 1261};
    char L[27]; int at[26][2], k = 0;
    for (int a = 0; a < 3; a++) for (int i = 0; rows[a][i]; i++) L[k] = rows[a][i], at[k][0] = x0[a] + 103 * i, at[k][1] = y0[a], k++;
    L[k] = 0;
    words_keys(w, (const int (*)[2])at, L, k);
    char word[64]; int n, first = 0, three = 0, all = 0, not = 0;
    while (scanf("%63s %d", word, &n) == 2) {
        np = 0; int jump = 0;
        for (int i = 0; i < n; i++) { int t, x, y; if (scanf("%d %d %d", &t, &x, &y) != 3) return 3; add(x, y, t); }
        for (int i = 1; i < np; i++) { long dx = path[i][0] - path[i - 1][0], dy = path[i][1] - path[i - 1][1]; long d = dx * dx + dy * dy; if (d > jump) jump = (int)d; }
        char out[3][32] = {{0}};
        int is = slide_is(w, (const int (*)[2])path, ms_, np), c = slide_word(w, (const int (*)[2])path, ms_, np, out), at_ = 9;
        for (int i = 0; i < c; i++) if (!strcmp(out[i], word)) { at_ = i; break; }
        all++, first += at_ == 0, three += at_ < 3, not += !is;
        if (!quiet) printf("%-9s %s  %-10s %-10s %-10s biggest step %d%s\n", word, at_ == 0 ? "ok    " : at_ < 3 ? "in 3  " : "WRONG ", out[0], out[1], out[2], (int)sw_sqrtf((float)jump), is ? "" : "  NOT SEEN AS A SLIDE");
    }
    printf("%d slides: %d first, %d in three, %d not seen as a slide\n", all, first, three, not);
    return 0;
}
