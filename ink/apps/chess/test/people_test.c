/* people_test.c NET [e2e4 ...]: says what the net thinks after these moves: "e7e5 38.12" ..., and how long it took. test/people.py compares it with lc0. */
#include "../people.h"
#include <stdio.h>
#include <time.h>
int main(int argc, char **argv) {
    static game g;
    static move m[CHESS_MOVES];
    static float likely[CHESS_MOVES];
    person p;
    struct timespec a, b;
    if (argc < 2 || !person_open(&p, argv[1])) return printf("no net\n"), 2;
    game_start(&g);
    for (int i = 2; i < argc; i++) { move d; if (!chess_read(&g.at[g.n], argv[i], &d)) return printf("not allowed: %s\n", argv[i]), 2; game_do(&g, d); }
    clock_gettime(CLOCK_MONOTONIC, &a);
    int n = person_thinks(&p, &g, m, likely);
    clock_gettime(CLOCK_MONOTONIC, &b);
    for (int i = 0; i < n; i++) { char t[6]; chess_text(m[i], t), printf("%s %.2f\n", t, likely[i] * 100); }
    fprintf(stderr, "%.1f ms\n", (b.tv_sec - a.tv_sec) * 1e3 + (b.tv_nsec - a.tv_nsec) / 1e6);
    person_close(&p);
    return 0;
}
