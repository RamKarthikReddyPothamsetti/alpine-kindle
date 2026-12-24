/* bench.c: how long finding a word takes, on the Kindle too: it only computes. ./bench DIR (with words.txt, and pairs.bin or not: "the" stands before the
 * words of the first part, it has the most pairs) [ms]: rests so long before each lift, so that the processor has gone down to its slow clock, as after a real press. */
#define _POSIX_C_SOURCE 200809L
#include <time.h>
#include "field.h"
#include "data.h"
static double cpu(void) { struct timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1e3 + (double)t.tv_nsec / 1e6; }
int main(int c, char **v) {
    static keys k; static field f;
    double t = ms(), now = 1000, worst = 0, sum = 0;
    int n = 0, idle = c > 2 ? atoi(v[2]) : 0;
    struct timespec nap = {0, idle * 1000000L};
    if (c < 2 || !keys_open(&k, v[1])) return 2;
    printf("open: %.0f ms, %u words, struct %zu kB\n", ms() - t, k.words.many, sizeof k / 1024);
    double bare = 1e9, full = 1e9;
    word_found h; word_tap w[] = {{.c = 7}, {.c = 0}}; /* "ha" behind "the": with nothing learned, and with all places taken, 200 of the pairs behind "the" */
    for (int r = 0; r < 20; r++) t = ms(), words_find(&k.words, &k.hand, "the", w, 2, &h), bare = fmin(bare, ms() - t);
    for (int i = 0; i < MINE_MOST; i++) {
        char a[8] = {(char)('a' + i % 26), (char)('a' + i / 26 % 26), (char)('a' + i / 676), 'q', 'x', 0};
        words_used(&k.words, a, 3);
        if (i < TWO_MOST) for (int j = 0; j < 3; j++) words_two_used(&k.words, TWO_PAIR, i < 200 ? "the" : a, i < 200 ? a : "the");
    }
    for (int r = 0; r < 20; r++) t = ms(), words_find(&k.words, &k.hand, "the", w, 2, &h), full = fmin(full, ms() - t);
    printf("find \"ha\": %.3f ms, with everything learned that has a place %.3f\n", bare, full);
    k.words.mines = k.words.dirty = 0, memset(k.words.two, 0, sizeof k.words.two);
    const point *p = typing;
    static const char *const longs[] = {"internationalization", "congratulations", "t", "th", "te", "s", "co", "qqqqqqqq", "helo", "inthe", "tomorow"};
    for (int l = 0; l < 11; l++) {
        word_tap w[WORD_LONG]; word_found h; int m = (int)strlen(longs[l]);
        double top = 0, low = 1e9;
        for (int i = 0; i < m; i++) w[i] = (word_tap){.c = (uint8_t)(longs[l][i] - 'a'), .x = k.hand.x[longs[l][i] - 'a'] + 9, .y = k.hand.y[longs[l][i] - 'a'] + 30, .at = 1};
        for (int r = 0; r < 5; r++) { t = ms(), words_find(&k.words, &k.hand, "the", w, m, &h), t = ms() - t; top = t > top ? t : top, low = t < low ? t : low; }
        printf("find %-22s %.2f to %.2f ms\n", longs[l], low, top);
    }
    for (int i = 0; i < 5; i++) {
        field_new(&f, &k, KEYS_PROSE, "");
        for (int j = 0; j < typing_n[i]; j++, p++) { if (idle && p->x < 0) nanosleep(&nap, 0); t = ms(), field_raw(&f, now + p->t, 0, p->x >= 0, p->x, p->y), t = ms() - t; if (p->x < 0) sum += t, n++, worst = t > worst ? t : worst; }
        now += 1e5;
    }
    printf("typing, one lift with all that follows: %.1f ms on average, at worst %.1f\n", sum / n, worst);
    p = slides, worst = sum = 0;
    double work = 0, most = 0;
    for (int i = 0; i < 64; i++) {
        field_new(&f, &k, KEYS_PROSE, "");
        for (int j = 0; j < slides_n[i]; j++, p++) {
            if (idle && p->x < 0) nanosleep(&nap, 0);
            double at = cpu();
            t = ms(), field_raw(&f, now + p->t, 0, p->x >= 0, p->x, p->y), t = ms() - t, at = cpu() - at;
            if (p->x < 0) { sum += t, worst = t > worst ? t : worst, work += at; if (at > most) most = at; if (at > 50) printf("  %s: %.0f ms, processor %.0f\n", slides_word[i].word, t, at); }
        }
        now += 1e4;
    }
    printf("slides, the lift: %.1f ms on average, at worst %.1f; processor alone %.1f, at worst %.1f\n", sum / 64, worst, work / 64, most);
}
