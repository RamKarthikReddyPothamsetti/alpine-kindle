/* tictac.c: Tic-Tac-Toe (his, 25 Dec 2026: "how could we forget tic tac toe..?"). Three in a row win. Against the Kindle in three levels, or two people; X begins. A game is short, so "Again" stands
 * below it when it is over, and then the other one begins. */
#include "table.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { AGAINST, FIRST };
enum { EASY, MEDIUM, HARD, PEOPLE };
static struct { int against, ours, n; signed char at[9]; } S; /* at: 0 free, 1 X, 2 O. ours: the Kindle's mark, 0: two people */
static const signed char LINE[8][3] = {{0, 1, 2}, {3, 4, 5}, {6, 7, 8}, {0, 3, 6}, {1, 4, 7}, {2, 5, 8}, {0, 4, 8}, {2, 4, 6}};

/* ---- the rules ---- */
static void start(const int *opt) { memset(&S, 0, sizeof S), S.against = opt[AGAINST], S.ours = opt[AGAINST] == PEOPLE ? 0 : opt[FIRST] ? 1 : 2; }
static int next(void) { return S.n % 2 + 1; }
static int won(int *line) { for (int i = 0; i < 8; i++) { const int a = S.at[LINE[i][0]]; if (a && a == S.at[LINE[i][1]] && a == S.at[LINE[i][2]]) { if (line) *line = i; return a; } } return 0; }
static int over(void) { return S.n == 9 || won(0); }
static int turn(void) { return next() == S.ours ? TURN_OURS : TURN_HIS; }
static int does(int m) { if (over() || m < 0 || m > 8 || S.at[m]) return 0; S.at[m] = (signed char)next(), S.n++; return 1; }

/* ---- the Kindle ---- */
static void put(int m, int who) { S.at[m] = (signed char)who, S.n += who ? 1 : -1; }
static int worth(void) { /* for the one whose turn it is: more than 0 he can win, the sooner the more; 0 a draw */
    if (won(0)) return S.n - 10;
    int best = -100;
    if (S.n == 9) return 0;
    for (int m = 0; m < 9; m++) if (!S.at[m]) { put(m, next()); const int v = -worth(); put(m, 0); if (v > best) best = v; }
    return best;
}
static int makes_three(int who) { for (int m = 0; m < 9; m++) if (!S.at[m]) { S.at[m] = (signed char)who; const int w = won(0); S.at[m] = 0; if (w) return m; } return -1; }
static int thinks(int quick) {
    const int me = next(), level = S.against;
    int good[9], n = 0, best = -100, m;
    (void)quick;
    if ((level == MEDIUM || (level == EASY && table_dice() < .6)) && (m = makes_three(me)) >= 0) return m;
    if (level == MEDIUM && (m = makes_three(3 - me)) >= 0) return m;
    for (m = 0; m < 9; m++) if (!S.at[m]) {
        int v = 0;
        if (level == HARD) put(m, me), v = -worth(), put(m, 0);
        if (v > best) best = v, n = 0;
        if (v == best) good[n++] = m;
    }
    return good[(int)(table_dice() * n) % n];
}

/* ---- the page ---- */
static int lit = 3; /* so many squares of the winning three are dark by now */
static box square(const table *t, int i) { const int s = t->a->turned ? 268 : 300, x = t->a->turned ? 60 : 86, y = t->a->turned ? 214 : 350; return (box){x + i % 3 * s, y + i / 3 * s, s - 14, s - 14}; }
static box again(const table *t) { return t->a->turned ? (box){940, 440, 300, 96} : (box){386, 1300, 300, 96}; }
static void mark(kit_pen *k, box f, int who, int ink) {
    const float x = (float)f.x + (float)f.w / 2, y = (float)f.y + (float)f.h / 2, r = (float)f.w * .28f, w = (float)f.w * .085f;
    if (who == 1) kit_lines(k, KIT_P({x - r, y - r}, {x + r, y + r}), w, 0, ink), kit_lines(k, KIT_P({x + r, y - r}, {x - r, y + r}), w, 0, ink);
    if (who == 2) kit_disc(k, x, y, r + w / 2, ink), kit_disc(k, x, y, r - w / 2, !ink);
}
static void draw(table *t, paper *p) {
    int line = -1;
    const int w = won(&line);
    const char *says = w ? S.ours ? w == S.ours ? "The Kindle wins" : "You win!" : w == 1 ? "X wins!" : "O wins!" : S.n == 9 ? "A draw" : !S.ours ? next() == 1 ? "X: your turn" : "O: your turn" : turn() == TURN_HIS ? "Your turn" : "The Kindle plays";
    table_says(t, p, says, !S.ours || over() ? 0 : S.ours == 1 ? "You are O" : "You are X");
    for (int i = 0; i < 9; i++) {
        const box b = square(t, i);
        int dark = 0;
        if (line >= 0) for (int j = 0; j < lit; j++) dark |= LINE[line][j] == i;
        if (box_empty(box_cut((box){b.x - 8, b.y - 8, b.w + 16, b.h + 16}, p->clip))) continue;
        kit_pen k = kit_take(p, 60 + (unsigned)i);
        k.calm = 1;
        kit_block(&k, b, 14, 4, dark), mark(&k, kit_front(b, 14), S.at[i], !dark);
    }
    if (over()) kit_button(p, again(t), "Again", KIT_FREE);
}
static int moves(table *t, int first) { /* the winning three turn dark, one after the other */
    int line;
    if (!first && lit < 3) lit++, table_all(t);
    if (first) lit = first == 1 && won(&line) && ink_saver(t->a) != 2 ? 0 : 3;
    return lit < 3 ? 220 : 0;
}
static int square_at(const table *t, int x, int y) { for (int i = 0; i < 9; i++) if (!kit_hit(square(t, i), x, y)) return i; return -1; }
static box thing(table *t, int x, int y) {
    if (over()) return kit_hit(again(t), x, y) ? (box){0, 0, 0, 0} : again(t);
    const int i = table_may(t) ? square_at(t, x, y) : -1;
    return i < 0 || S.at[i] ? (box){0, 0, 0, 0} : square(t, i);
}
static void tapped(table *t, int x, int y) {
    if (over()) { if (!kit_hit(again(t), x, y)) table_again(t, S.ours ? FIRST : -1); return; }
    const int i = table_may(t) ? square_at(t, x, y) : -1;
    if (i >= 0) table_does(t, i);
}
static int asks(const int *opt, int group) { return group != FIRST || opt[AGAINST] != PEOPLE; }
static void says(const int *opt, char out[96]) {
    static const char *const WORDS[4] = {"It often misses your row of two.", "It sees every row of two, yours and its own.", "It never loses. A draw is a win for you.", "You take turns on this Kindle. X begins."};
    snprintf(out, 96, "%s", WORDS[opt[AGAINST]]);
}
static void rests(void) { lit = 3; }
const play PLAY = {.title = "Tic-Tac-Toe", .file = "tictac", .group = {{"Against", {"Easy", "Medium", "Hard", "Two players"}, 4, 1}, {"Who begins", {"You", "The Kindle"}, 2, 0}},
    .asks = asks, .says = says, .back = 1, .soon = 450, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped, .rests = rests, .moves = moves};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { const int w = won(0); return !w ? 2 : w == S.ours; }
int as_ours(int level) { static int kept; if (level >= 0) kept = S.against, S.against = level; else S.against = kept; return 0; }
#endif
