/* match.c NETS A B GAMES SEED: two opponents of the app play each other, with changing colours. A, B: a rating of a net with its heat and least ("1100:75:80", in hundredths and
 * thousandths), or "fish2200:MS". Says how many points A made. To see that a higher level is a stronger one. */
#include "../fish.h"
#include "../people.h"
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef struct { person p; fish f; int rating, heat, least, is_fish, ms; } side;
static const char *DIR;
static void opens(side *s, const char *t) {
    char path[300];
    memset(s, 0, sizeof *s);
    if (!strncmp(t, "fish", 4)) { s->is_fish = 1, sscanf(t + 4, "%d:%d", &s->rating, &s->ms); return; }
    sscanf(t, "%d:%d:%d", &s->rating, &s->heat, &s->least), snprintf(path, sizeof path, "%s/%d.net", DIR, s->rating);
    if (!person_open(&s->p, path)) printf("no net %s\n", path), exit(2);
}
static move plays(side *s, const game *g) {
    static move m[CHESS_MOVES];
    static float l[CHESS_MOVES];
    if (!s->is_fish) { int n = person_thinks(&s->p, g, m, l); return m[person_picks(l, n, (float)s->heat / 100, (float)s->least / 1000, drand48())]; }
    char path[300];
    move is = {0, 0, 0};
    snprintf(path, sizeof path, "%s/stockfish", DIR);
    if (!fish_ask(&s->f, path, g, s->rating, s->ms)) printf("no engine\n"), exit(2);
    for (int does; !(does = fish_hears(&s->f, &g->at[g->n], &is));) poll(&(struct pollfd){s->f.from, POLLIN, 0}, 1, 1000);
    return is;
}
int main(int c, char **v) {
    static game g;
    static side s[2];
    double a = 0;
    int long_ones = 0, n = c > 4 ? atoi(v[4]) : 10;
    DIR = v[1], opens(&s[0], v[2]), opens(&s[1], v[3]), srand48(c > 5 ? atoi(v[5]) : 1);
    for (int i = 0; i < n; i++) {
        game_start(&g);
        int over;
        while (!(over = game_over(&g)) && g.n < 300) game_do(&g, plays(&s[(g.n + i) & 1], &g));
        const int loser = (g.n + i) & 1; /* whose turn it is: checkmated */
        a += over == CHECKMATE ? loser : .5, long_ones += g.n >= 300;
    }
    fish_ends(&s[0].f), fish_ends(&s[1].f);
    printf("%s against %s: %.1f of %d%s\n", v[2], v[3], a, n, long_ones ? " (some stopped after 150 moves)" : "");
    return 0;
}
