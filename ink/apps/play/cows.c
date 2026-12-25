/* cows.c: Cows and Buffalos (his name for it, 25 Dec 2026). A secret number, all its digits different. Each guess is answered: a cow for every right digit in its right place, a buffalo
 * for every right digit in another place, written "1c 2b" (his, the same day: no pictures). He guesses the Kindle's number; or the Kindle guesses his at the same time, and the first one wins; or two people play each other. */
#include "table.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { ONLY_HE, BOTH, PEOPLE };                         /* who guesses */
enum { WHO, LEVEL, DIGITS };                            /* the groups on the page New */
enum { SECRET = 1000000, MOST = 400 };                  /* a move of SECRET + number: somebody's secret. A plain number: a guess */
static struct { int who, level, n; int secret[2], has[2]; int tries[2][MOST], count[2]; int next, won, shown; } S; /* secret[i]: the number that player i thinks of. tries[i]: what i has guessed. won: 1 + who */

/* ---- the rules ---- */
static int size(void) { return S.n == 3 ? 1000 : S.n == 4 ? 10000 : 100000; }
static void digits(int v, int d[5]) { for (int i = S.n - 1; i >= 0; i--) d[i] = v % 10, v /= 10; }
static int fair(int v) { /* no digit twice */
    int d[5], seen = 0;
    if (v < 0 || v >= size()) return 0;
    digits(v, d);
    for (int i = 0; i < S.n; i++) { if (seen & 1 << d[i]) return 0; seen |= 1 << d[i]; }
    return 1;
}
static int answer(int guess, int secret) { /* 10 * cows + buffalos */
    int g[5], s[5], in = 0, r = 0;
    digits(guess, g), digits(secret, s);
    for (int i = 0; i < S.n; i++) in |= 1 << s[i];
    for (int i = 0; i < S.n; i++) r += g[i] == s[i] ? 10 : in >> g[i] & 1;
    return r;
}
static void start(const int *opt) { memset(&S, 0, sizeof S), S.who = opt[WHO], S.level = opt[LEVEL], S.n = 3 + opt[DIGITS], S.next = S.who == PEOPLE ? 0 : 1; }
static int over(void) { return S.won || S.shown; }
static int secrets(void) { return S.who == ONLY_HE ? S.has[1] : S.has[0] && S.has[1]; } /* all of them are there: now they guess */
static int turn(void) { return S.who != PEOPLE && S.next == 1 ? TURN_OURS : TURN_HIS; }
static int does(int m) {
    if (over()) return 0;
    if (m == GIVES_UP) return secrets() && S.who != PEOPLE && S.next == 0 ? S.shown = 1 : 0;
    if (!secrets()) {
        if (m < SECRET || !fair(m - SECRET)) return 0;
        S.secret[S.next] = m - SECRET, S.has[S.next] = 1, S.next ^= 1;
        if (secrets()) S.next = 0;
        return 1;
    }
    if (!fair(m) || S.count[S.next] >= MOST) return 0;
    S.tries[S.next][S.count[S.next]++] = m;
    if (m == S.secret[S.next ^ 1]) S.won = 1 + S.next;
    else if (S.who != ONLY_HE) S.next ^= 1;
    return 1;
}
static int any(void) { for (;;) { const int v = (int)(table_dice() * size()); if (fair(v)) return v; } }
/* The Kindle's guess. A number that agrees with every answer so far is a good one; a beginner forgets some of the answers, and a master takes the number that tells the most. */
static int thinks(int quick) {
    static int all[40000];
    int n = 0, use[MOST], uses = 0;
    if (!secrets()) return SECRET + any();
    const double keeps = S.level == 0 ? .55 : S.level == 1 ? .86 : 1;
    for (int i = 0; i < S.count[1]; i++) if (table_dice() < keeps) use[uses++] = S.tries[1][i];
    for (int v = 0; v < size(); v++) {
        if (!fair(v)) continue;
        int good = 1;
        for (int i = 0; i < uses && good; i++) good = answer(use[i], v) == answer(use[i], S.secret[0]);
        for (int i = 0; i < S.count[1] && good; i++) good = v != S.tries[1][i];
        if (good) all[n++] = v;
    }
    if (!n) return any();
    if (S.level < 2 || n < 3 || !S.count[1]) return all[(int)(table_dice() * n)];
    int best = all[0]; /* the guess after which, on average, the fewest numbers are left */
    double least = 1e18;
    const int tries = quick ? 12 : 40, look = n < 400 ? n : 400;
    for (int k = 0; k < tries && k < n; k++) {
        const int g = all[n <= tries ? k : (int)(table_dice() * n)];
        int left[60] = {0};
        double sum = 0;
        for (int i = 0; i < look; i++) left[answer(g, all[n == look ? i : (int)((double)i * n / look)])]++;
        for (int i = 0; i < 60; i++) sum += (double)left[i] * left[i];
        if (sum < least) least = sum, best = g;
    }
    return best;
}

/* ---- the page ---- */
static int typed[5], typed_n;
static void rests(void) { typed_n = 0; }
static void tile(paper *p, box b, int digit) { /* a digit on its block; -1: an empty place */
    char t[2] = {(char)('0' + digit), 0};
    const int deep = b.w > 80 ? 10 : 7;
    if (digit < 0) { kit_pen k = kit_take(p, 5); k.calm = 1, k.pale = 1; const box f = kit_front(b, deep); kit_shape(&k, KIT_P({(float)f.x + 3, (float)f.y + 3}, {(float)(f.x + f.w) - 3, (float)f.y + 3}, {(float)(f.x + f.w) - 3, (float)(f.y + f.h) - 3}, {(float)f.x + 3, (float)(f.y + f.h) - 3}), 3, -1); return; }
    const box f = kit_front(b, deep);
    kit_pen k = kit_take(p, 90 + (unsigned)digit);
    k.calm = 1, kit_block(&k, b, deep, b.w > 60 ? 3.4f : 2.6f, 0);
    kit_write(&k, t, (float)f.x + (float)f.w / 2, (float)f.y + (float)f.h * .5f + (float)f.h * .26f, (float)f.h * .52f, KIT_MIDDLE, 0, 1);
}
typedef struct { int x, y, w, step, rows, cell; } column;
static column list_at(const table *t, int i) { /* one list of guesses, or two beside each other; alone he has both columns for his own */
    const int s = t->a->turned, wide = s ? 470 : 536, five = S.n == 5;
    column c = {56 + i * (s ? 456 : 500), s ? 330 : 388, wide - 60, s ? 72 : 76, 10, five ? 58 : 70};
    if (S.who == ONLY_HE) c.y -= s ? 0 : 28;
    return c;
}
static void guess_draw(paper *p, const column *c, int row, int v, int secret, int number) {
    int d[5];
    const int y = c->y + row * c->step, a = answer(v, secret), side = c->step - 14;
    const float x = (float)(c->x + S.n * c->cell + 18);
    (void)number;
    digits(v, d);
    for (int i = 0; i < S.n; i++) tile(p, (box){c->x + i * c->cell, y, c->cell - 6, side}, d[i]);
    for (int i = 0; i < 2; i++) { const char worth[3] = {(char)('0' + (i ? a % 10 : a / 10)), i ? 'b' : 'c', 0}; kit_hand(p, worth, x + 74 * (float)i, (float)y + (float)side * .5f + 19, 34, KIT_LEFT); }
}
static void list_draw(table *t, paper *p, int i, const char *name) {
    const int n = S.count[i];
    column c = list_at(t, i);
    if (name) kit_hand(p, name, (float)c.x, (float)c.y - 18, 32, KIT_LEFT);
    if (S.who == ONLY_HE) { /* two columns: the first ten, then the next ten; later the first ones go */
        const int most = 2 * c.rows, from = n > most ? (n - most + c.rows - 1) / c.rows * c.rows : 0;
        for (int k = from; k < n; k++) { const column q = list_at(t, (k - from) / c.rows); guess_draw(p, &q, (k - from) % c.rows, S.tries[i][k], S.secret[i ^ 1], k + 1); }
        return;
    }
    for (int k = n > c.rows ? n - c.rows : 0, row = 0; k < n; k++, row++) guess_draw(p, &c, row, S.tries[i][k], S.secret[i ^ 1], k + 1);
}
/* The places of the digits, and below or beside them the slots with Delete and Enter. */
static box key(const table *t, int digit) {
    if (t->a->turned) { const int i = digit ? digit - 1 : 10; return (box){1000 + i % 3 * 132, 420 + i / 3 * 104, 122, 92}; }
    return (box){56 + (digit + 9) % 10 * 97, 1316, 88, 100};
}
static box slot(const table *t, int i) { const int w = t->a->turned ? 76 : 88, x = t->a->turned ? 1000 : 56; return (box){x + i * (w + 4), t->a->turned ? 326 : 1194, w, w}; }
enum { DELETE, ENTER, GIVE_UP };
static box button(const table *t, int i) { if (i == GIVE_UP) return t->a->turned ? (box){1000, 954, 386, 84} : (box){822, 242, 194, 76}; return t->a->turned ? (box){1000 + i * 198, 848, 188, 92} : (box){i ? 786 : 570, 1194, i ? 230 : 196, 88}; }
static int state(const table *t, int i) { return !table_may(t) ? KIT_NOT : i == GIVE_UP ? KIT_FREE : i == DELETE ? typed_n ? KIT_FREE : KIT_NOT : typed_n == S.n ? KIT_FREE : KIT_NOT; }
static int used(int digit) { for (int i = 0; i < typed_n; i++) if (typed[i] == digit) return 1; return 0; }
static void number(int v, char *out) { int d[5]; digits(v, d); for (int i = 0; i < S.n; i++) out[i] = (char)('0' + d[i]); out[S.n] = 0; }
static int gives(void) { return S.who != PEOPLE && S.count[0] > 0; } /* before the first guess there is nothing to give up */
static void draw(table *t, paper *p) {
    char line[96], right[32] = "", secret[8];
    const int s = t->a->turned;
    if (!secrets()) snprintf(line, sizeof line, S.who == PEOPLE ? "Player %d: your secret number" : "Your secret number", S.next + 1);
    else if (S.won || S.shown) {
        number(S.secret[S.won == 2 ? 0 : 1], secret);
        if (S.won && S.who == PEOPLE) snprintf(line, sizeof line, "Player %d wins!", S.won);
        else if (S.won == 1) snprintf(line, sizeof line, "%s: you found it!", secret), snprintf(right, sizeof right, S.count[0] == 1 ? "1 guess" : "%d guesses", S.count[0]);
        else number(S.secret[1], secret), snprintf(line, sizeof line, S.won ? "The Kindle wins" : "My number was %s", secret), S.won ? snprintf(right, sizeof right, "Mine was %s", secret) : 0;
    } else if (S.who == PEOPLE) snprintf(line, sizeof line, "Player %d guesses", S.next + 1);
    else snprintf(line, sizeof line, S.next ? "The Kindle is thinking" : S.count[0] ? "Your guess" : "Guess my number");
    if (s) kit_hand(p, line, 1000, 296, 34, KIT_LEFT), kit_hand(p, right, 1000, 356, 30, KIT_LEFT); else table_says(t, p, line, *right ? right : 0);
    if (S.who == ONLY_HE || !secrets()) list_draw(t, p, 0, 0);
    else list_draw(t, p, 0, S.who == PEOPLE ? "Player 1" : "You"), list_draw(t, p, 1, S.who == PEOPLE ? "Player 2" : "The Kindle");
    if (S.who != ONLY_HE && S.who != PEOPLE && secrets()) { /* the number that he picked, beside the guesses at it (his, 25 Dec 2026). With two people it stays a secret */
        const column c = list_at(t, 1);
        char his[8], says[24];
        number(S.secret[0], his), snprintf(says, sizeof says, "yours: %s", his);
        kit_hand(p, says, s ? (float)c.x + 170 : 1016, (float)c.y - 18, 28, s ? KIT_LEFT : KIT_RIGHT);
    }
    if (!S.count[0] && !S.count[1]) { /* what the animals mean */
        const float x = s ? 80 : 130, y = s ? 440 : 560, h = s ? 34 : 42;
        const int px = 32;
        if (secrets()) {
            kit_hand(p, "1c", x, y + 12, 40, KIT_LEFT), kit_type(p, KIT_PLAIN, px, (int)x + 100, (int)y + 11, "a cow: right digit, right place", kit_now()->text);
            kit_hand(p, "1b", x, y + 2.2f * h + 12, 40, KIT_LEFT), kit_type(p, KIT_PLAIN, px, (int)x + 100, (int)(y + 2.2f * h) + 11, "a buffalo: right digit, wrong place", kit_now()->text);
        } else kit_type(p, KIT_PLAIN, px, (int)x, (int)y, S.who == PEOPLE ? "The other one looks away. All digits are different." : "The Kindle has to guess it. All digits are different.", kit_now()->text);
        if (secrets()) kit_type(p, KIT_PLAIN, px, (int)x, (int)(y + 4.4f * h) + 11, "All digits are different.", kit_now()->text);
    }
    if (over()) return;
    if (gives()) kit_button(p, button(t, GIVE_UP), "Give up", state(t, GIVE_UP));
    for (int i = 0; i < S.n; i++) tile(p, slot(t, i), i < typed_n ? typed[i] : -1);
    kit_button(p, button(t, DELETE), "Delete", state(t, DELETE)), kit_button(p, button(t, ENTER), secrets() ? "Guess" : "Keep it", state(t, ENTER));
    for (int d = 0; d < 10; d++) {
        char name[2] = {(char)('0' + d), 0};
        if (used(d)) kit_button(p, key(t, d), name, KIT_NOT); else tile(p, key(t, d), d);
    }
}
static box thing(table *t, int x, int y) {
    const box none = {0, 0, 0, 0};
    if (!table_may(t)) return none;
    for (int d = 0; d < 10; d++) if (!used(d) && typed_n < S.n && !kit_hit(key(t, d), x, y)) return key(t, d);
    for (int i = 0; i < (gives() ? 3 : 2); i++) if (state(t, i) == KIT_FREE && !kit_hit(button(t, i), x, y)) return button(t, i);
    return none;
}
static void tapped(table *t, int x, int y) {
    if (!table_may(t)) return;
    if (gives() && !kit_hit(button(t, GIVE_UP), x, y)) { table_does(t, GIVES_UP); return; }
    box all[10];
    for (int d = 0; d < 10; d++) all[d] = key(t, d);
    const int d = kit_nearest(all, 10, x, y);
    const box low = slot(t, 0), a = all[1], z = all[t->a->turned ? 9 : 0];
    const box typing = t->a->turned ? (box){low.x, low.y, 398, z.y + z.h - low.y} : (box){low.x, low.y, 960, a.y + a.h - low.y};
    if (d >= 0) { if (!used(d) && typed_n < S.n) typed[typed_n++] = d, ink_change(t->a, typing), ink_change(t->a, button(t, ENTER)), ink_change(t->a, button(t, DELETE)); return; }
    if (state(t, DELETE) == KIT_FREE && !kit_hit(button(t, DELETE), x, y)) { typed_n--, ink_change(t->a, typing), ink_change(t->a, button(t, ENTER)), ink_change(t->a, button(t, DELETE)); return; }
    if (state(t, ENTER) == KIT_FREE && !kit_hit(button(t, ENTER), x, y)) {
        int v = 0;
        for (int i = 0; i < S.n; i++) v = v * 10 + typed[i];
        table_does(t, secrets() ? v : SECRET + v);
    }
}
static int asks(const int *opt, int g) { return g != LEVEL || opt[WHO] == BOTH; }
static void says(const int *opt, char out[96]) {
    static const char *const LINE[3] = {"The Kindle thinks of a number, and you find it.", "You both guess, in turns. The first one wins.", "You guess each other's number, in turns."};
    snprintf(out, 96, "%s", LINE[opt[WHO]]);
}
const play PLAY = {.title = "Cows and Buffalos", .file = "cows", .group = {{"Who guesses", {"Only you", "Both", "2 players"}, 3, 0}, {"The Kindle plays", {"Easy", "Medium", "Hard"}, 3, 1}, {"Digits", {"3", "4", "5"}, 3, 1}},
    .asks = asks, .says = says, .soon = 900, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped, .rests = rests};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { return S.won != 1; }
int as_ours(int level) { /* he guesses as the Kindle would: both halves change places for a moment */
    static int kept, turned;
    if (level >= 0) { kept = S.level, S.level = level, turned = S.next == 0; } else S.level = kept;
    if (turned) { int s = S.secret[0], h = S.has[0], c = S.count[0]; static int q[MOST]; S.secret[0] = S.secret[1], S.secret[1] = s, S.has[0] = S.has[1], S.has[1] = h, S.count[0] = S.count[1], S.count[1] = c; memcpy(q, S.tries[0], sizeof q), memcpy(S.tries[0], S.tries[1], sizeof q), memcpy(S.tries[1], q, sizeof q); }
    return 0;
}
#endif
