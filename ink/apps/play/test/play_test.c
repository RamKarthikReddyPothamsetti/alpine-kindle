/* play_test.c: the rules of one game, played by themselves. cc -DPLAY_TEST ../GAME.c test/play_test.c.  Every game must end, a list of its moves must give the same game again, and nothing that is
 * not allowed may be done. play_test N A B: N games of level A (he) against level B. */
#include "table.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
extern const play PLAY;
double table_dice(void) { return drand48(); }
const char *const TABLE_NAME[4] = {"", "", "", ""};
int table_may(const table *t) { (void)t; return 0; }
int table_does(table *t, int m) { (void)t, (void)m; return 0; }
void table_all(table *t) { (void)t; }
void table_says(table *t, paper *p, const char *l, const char *r) { (void)t, (void)p, (void)l, (void)r; }
void table_again(table *t, int other) { (void)t, (void)other; }
void table_block(paper *p, box b, int d, int w, unsigned s) { (void)p, (void)b, (void)d, (void)w, (void)s; }
int result(void); int as_ours(int level); /* of the game's own half below */
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1000 + (double)t.tv_nsec / 1e6; }
int main(int n, char **a) {
    const int games = n > 1 ? atoi(a[1]) : 50, one = n > 2 ? atoi(a[2]) : 1, two = n > 3 ? atoi(a[3]) : 1, extra = n > 4 ? atoi(a[4]) : 1;
    int won[3] = {0}, longest = 0, bad = 0;
    long all = 0;
    double slow = 0;
    srand48(7);
    for (int g = 0; g < games; g++) {
        int did[T_MOVES], k = 0, opt[T_GROUPS] = {PLAY.group[0].n > 3 ? two : 1, extra, 1};
        PLAY.start(opt);
        while (!PLAY.over() && k < T_MOVES) {
            const int his = PLAY.turn() == TURN_HIS;
            as_ours(his ? one : two);
            const double t0 = ms();
            const int m = PLAY.thinks(0);
            const double took = ms() - t0;
            if (took > slow) slow = took;
            as_ours(-1);
            if (PLAY.does(-7) || PLAY.does(99999) || !PLAY.does(m)) { printf("game %d move %d: %d is not right\n", g, k, m), bad++; break; }
            did[k++] = m;
        }
        if (!PLAY.over()) printf("game %d does not end\n", g), bad++;
        const int r = result();
        won[r]++, all += k, longest = k > longest ? k : longest;
        PLAY.start(opt);
        for (int i = 0; i < k; i++) if (!PLAY.does(did[i])) { printf("game %d: move %d is not taken again\n", g, i), bad++; break; }
        if (result() != r) printf("game %d: another end\n", g), bad++;
    }
    printf("%s, %d against %d: he %d, the Kindle %d, draws %d; %ld moves each, longest %d; slowest move %.0f ms; %d bad\n", PLAY.title, one, two, won[0], won[1], won[2], all / games, longest, slow, bad);
    return bad != 0;
}
