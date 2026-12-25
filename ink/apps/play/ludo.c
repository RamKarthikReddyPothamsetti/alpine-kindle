/* ludo.c: Ludo, against one to three players of the Kindle, or two to four people. The rules are those of the game on the phone: a six brings a piece out; a six, a piece sent back and a piece
 * that comes home give another roll; three sixes in a row end the turn. Nobody can be sent back from a square with a star, or from a square where a player begins. */
#include "table.h"
#include <stdio.h>
#include <string.h>
enum { ROLL = 100, PASSES = 200, YARD = 0, BEGIN = 1, LAST = 51, HOME = 57 }; /* where a piece is, seen by its player: 1 to 51 on the way around, 52 to 56 in his own lane, 57 home */
static struct { int people, computers, seat[4], n; signed char at[4][4]; int who, die, sixes, moved, from, won; } S; /* seat[i]: 0 lower left (he), then with the clock. die 0: to be rolled */

/* ---- the rules ---- */
static void start(const int *opt) {
    static const int SEAT[5][4] = {{0}, {0}, {0, 2}, {0, 1, 2}, {0, 1, 2, 3}};
    memset(&S, 0, sizeof S), S.people = opt[0] < 3 ? 1 : opt[0] - 1, S.computers = opt[0] < 3 ? opt[0] + 1 : 0, S.n = S.people + S.computers, S.moved = -1, S.won = -1;
    memcpy(S.seat, SEAT[S.n], sizeof S.seat);
}
static int ring(int player, int pos) { return (S.seat[player] * 13 + pos - 1) % 52; } /* the square on the way around, the same number for all */
static int is_safe(int q) { return q % 13 == 0 || q % 13 == 8; }
static int can(int player, int i, int die) { const int at = S.at[player][i]; return at == YARD ? die == 6 : at < HOME && at + die <= HOME; }
static int ways(int player, int die, int *one) { int n = 0; for (int i = 0; i < 4; i++) if (can(player, i, die)) { int same = 0; for (int k = 0; k < i; k++) same |= S.at[player][k] == S.at[player][i]; if (!same) n++, *one = i; } return n; } /* two pieces on one square are one way */
static int over(void) { return S.won >= 0; }
static int hits(int player, int to) { /* pieces that are sent back when he comes to this place */
    int n = 0;
    if (to < BEGIN || to > LAST || is_safe(ring(player, to))) return 0;
    for (int o = 0; o < S.n; o++) if (o != player) for (int k = 0; k < 4; k++) n += S.at[o][k] >= BEGIN && S.at[o][k] <= LAST && ring(o, S.at[o][k]) == ring(player, to);
    return n;
}
static void next(void) { S.who = (S.who + 1) % S.n, S.die = S.sixes = 0; }
static int turn(void) { int one; return S.who >= S.people || (S.die && ways(S.who, S.die, &one) < 2) ? TURN_OURS : TURN_HIS; } /* where there is nothing to choose, it goes by itself */
static int does(int m) {
    if (over()) return 0;
    if (!S.die) { if (m <= ROLL || m > ROLL + 6) return 0; S.die = m - ROLL, S.sixes = S.die == 6 ? S.sixes + 1 : 0; return 1; }
    int one;
    if (m == PASSES) { if (S.sixes < 3 && ways(S.who, S.die, &one)) return 0; next(); return 1; }
    if (m < 0 || m > 3 || S.sixes == 3 || !can(S.who, m, S.die)) return 0;
    const int from = S.at[S.who][m], to = from == YARD ? BEGIN : from + S.die, out = hits(S.who, to);
    if (out) for (int o = 0; o < S.n; o++) if (o != S.who) for (int k = 0; k < 4; k++) if (S.at[o][k] >= BEGIN && S.at[o][k] <= LAST && ring(o, S.at[o][k]) == ring(S.who, to)) S.at[o][k] = YARD;
    S.at[S.who][m] = (signed char)to, S.moved = S.who * 4 + m, S.from = from;
    int home = 0;
    for (int i = 0; i < 4; i++) home += S.at[S.who][i] == HOME;
    if (home == 4) { S.won = S.who; return 1; }
    if (S.die == 6 || out || to == HOME) S.die = 0; else next();
    return 1;
}
static int danger(int player, int pos) { /* how many of the others stand up to six squares behind */
    int n = 0;
    if (pos < BEGIN || pos > LAST || is_safe(ring(player, pos))) return 0;
    for (int o = 0; o < S.n; o++) if (o != player) for (int k = 0; k < 4; k++) if (S.at[o][k] >= BEGIN && S.at[o][k] <= LAST) { const int d = (ring(player, pos) - ring(o, S.at[o][k]) + 52) % 52; n += d >= 1 && d <= 6 && S.at[o][k] + d <= LAST; }
    return n;
}
static int thinks(int quick) {
    int best = -1, one;
    double most = -1e9;
    (void)quick;
    if (!S.die) return ROLL + 1 + (int)(table_dice() * 6);
    if (S.sixes == 3 || !ways(S.who, S.die, &one)) return PASSES;
    for (int i = 0; i < 4; i++) {
        if (!can(S.who, i, S.die)) continue;
        const int from = S.at[S.who][i], to = from == YARD ? BEGIN : from + S.die;
        double v = table_dice() + to * .12 + hits(S.who, to) * 60 + danger(S.who, from) * (8 + from * .5) - danger(S.who, to) * (8 + to * .5);
        if (from == YARD) v += 32;
        if (to == HOME) v += 40; else if (to > LAST && from <= LAST) v += 18; else if (to <= LAST && is_safe(ring(S.who, to))) v += 10;
        if (from >= BEGIN && from <= LAST && is_safe(ring(S.who, from))) v -= 7;
        if (v > most) most = v, best = i;
    }
    return best;
}

/* ---- the page: 15 squares each way ---- */
static int cell(const table *t) { return t->a->turned ? 53 : 66; }
static box squares(const table *t, float c, float r, float w, float h) { const int s = cell(t); const float x = t->a->turned ? 60 : 41, y = t->a->turned ? 250 : 336; return (box){(int)(x + c * (float)s), (int)(y + r * (float)s), (int)(w * (float)s), (int)(h * (float)s)}; }
static void turn_by(int quarters, int *r, int *c) { while (quarters--) { const int k = *r; *r = *c, *c = 14 - k; } }
static void on_way(int seat, int pos, int *r, int *c) { /* 1 to 56 */
    static const signed char ARM[13][2] = {{13, 6}, {12, 6}, {11, 6}, {10, 6}, {9, 6}, {8, 5}, {8, 4}, {8, 3}, {8, 2}, {8, 1}, {8, 0}, {7, 0}, {6, 0}};
    const int q = pos - 1;
    if (pos > LAST) *r = 13 - (pos - LAST - 1), *c = 7; else *r = ARM[q % 13][0], *c = ARM[q % 13][1], seat += q / 13;
    turn_by(seat % 4, r, c);
}
static const signed char CORNER[4][2] = {{9, 0}, {0, 0}, {0, 9}, {9, 9}}; /* the yards: row, column */
static box die_box(const table *t) { const signed char *q = CORNER[S.seat[S.who]]; return squares(t, (float)q[1] + 2.1f, (float)q[0] + 2.1f, 1.9f, 1.9f); }
static box piece_box(const table *t, int player, int i) {
    const int seat = S.seat[player], at = S.at[player][i];
    if (at == YARD) return squares(t, (float)CORNER[seat][1] + (i & 1 ? 4.25f : .75f), (float)CORNER[seat][0] + (i & 2 ? 4.2f : .7f), 1.05f, 1.05f);
    if (at == HOME) { /* in the middle, each player at his side */
        static const float SIDE[4][4] = {{6.25f, 8.15f, .62f, 0}, {6.05f, 6.25f, 0, .62f}, {6.25f, 6.05f, .62f, 0}, {8.15f, 6.25f, 0, .62f}};
        const float *q = SIDE[seat];
        return squares(t, q[0] + q[2] * (float)i, q[1] + q[3] * (float)i, .68f, .68f);
    }
    int r, c, here = 0, before = 0;
    on_way(seat, at, &r, &c);
    for (int o = 0; o < S.n; o++) for (int k = 0; k < 4; k++) if (S.at[o][k] != YARD && S.at[o][k] != HOME) { int r2, c2; on_way(S.seat[o], S.at[o][k], &r2, &c2); if (r2 == r && c2 == c) here++, before += o * 4 + k < player * 4 + i; }
    if (here == 1) return squares(t, (float)c + .1f, (float)r + .08f, .84f, .84f);
    return here <= 4 ? squares(t, (float)c + .02f + .48f * (float)(before % 2), (float)r + .02f + .48f * (float)(before / 2), .5f, .5f) : squares(t, (float)c + .02f + .32f * (float)(before % 3), (float)r + .02f + .32f * (float)(before / 3 % 3), .36f, .36f);
}
static void die_draw(table *t, paper *p) {
    static const signed char SPOT[7][6] = {{-1}, {4, -1}, {2, 6, -1}, {2, 4, 6, -1}, {0, 2, 6, 8, -1}, {0, 2, 4, 6, 8, -1}, {0, 2, 3, 5, 6, 8}};
    const box b = die_box(t), f = kit_front(b, b.w / 7);
    kit_pen k = kit_take(p, 9);
    k.calm = 1;
    kit_block(&k, b, b.w / 7, 4, 0);
    if (!S.die) { kit_hand(p, "Roll", (float)f.x + (float)f.w / 2, (float)f.y + (float)f.h / 2 + 11, (float)f.w * .22f, KIT_MIDDLE); return; }
    for (int i = 0; i < 6 && SPOT[S.die][i] >= 0; i++) kit_disc(&k, (float)f.x + (float)f.w * (.22f + .28f * (float)(SPOT[S.die][i] % 3)), (float)f.y + (float)f.h * (.22f + .28f * (float)(SPOT[S.die][i] / 3)), (float)f.w * .085f, 1);
}
static void one(kit_pen *k, box b, float w) { kit_shape(k, KIT_P({(float)b.x, (float)b.y}, {(float)(b.x + b.w), (float)b.y}, {(float)(b.x + b.w), (float)(b.y + b.h)}, {(float)b.x, (float)(b.y + b.h)}), w, 0); }
static void sign(kit_pen *k, box b, int who) { /* whose square it is */
    const float x = (float)b.x, y = (float)b.y, s = (float)b.w;
    if (who < STRIPES && kit_now()->board < 128) who ^= WHITE ^ BLACK; /* white stays white in the dark look */
    if (who == BLACK) kit_shape(k, KIT_P({x + s * .3f, y + s * .3f}, {x + s * .7f, y + s * .3f}, {x + s * .7f, y + s * .7f}, {x + s * .3f, y + s * .7f}), 1, 1);
    if (who == WHITE) kit_shape(k, KIT_P({x + s * .3f, y + s * .3f}, {x + s * .7f, y + s * .3f}, {x + s * .7f, y + s * .7f}, {x + s * .3f, y + s * .7f}), 3, 0);
    if (who == STRIPES) for (int i = 0; i < 3; i++) kit_lines(k, KIT_P({x + s * (.28f + .14f * (float)i), y + s * .72f}, {x + s * (.46f + .14f * (float)i), y + s * .28f}), 3, 0, 1);
    if (who == DOTS) for (int i = 0; i < 4; i++) kit_disc(k, x + s * (i & 1 ? .64f : .36f), y + s * (i & 2 ? .64f : .36f), s * .075f, 1);
}
static int look_of(int player) { static const int SEEN[4] = {WHITE, STRIPES, BLACK, DOTS}; return SEEN[S.seat[player]]; }
static void draw(table *t, paper *p) {
    char line[96], right[40] = "";
    const int alone = S.people == 1, his = S.who < S.people;
    const char *name = TABLE_NAME[look_of(over() ? S.won : S.who)];
    int one_way;
    if (over()) snprintf(line, sizeof line, "%s", alone && !S.won ? "You win!" : ""); else snprintf(line, sizeof line, "%s", alone && his ? S.die ? "Your move" : "Your roll" : "");
    if (!*line) snprintf(line, sizeof line, !his || (over() && S.computers) ? S.computers == 1 ? over() ? "The Kindle wins" : "The Kindle plays" : over() ? "%s: the Kindle wins" : "%s: the Kindle plays" : over() ? "%s: you win!" : S.die ? "%s: your move" : "%s: your roll", name);
    if (!over() && S.sixes == 3) snprintf(right, sizeof right, "Three sixes"); else if (!over() && S.die && !ways(S.who, S.die, &one_way)) snprintf(right, sizeof right, "No move with %d", S.die);
    table_says(t, p, line, *right ? right : 0);
    const box all = squares(t, 0, 0, 15, 15);
    kit_bare(p, (box){all.x - 6, all.y - 6, all.w + 12, all.h + 12});
    kit_pen k = kit_take(p, 21);
    k.calm = 1;
    static const int SEEN[4] = {WHITE, STRIPES, BLACK, DOTS};
    for (int seat = 0; seat < 4; seat++) {
        const box yard = squares(t, (float)CORNER[seat][1], (float)CORNER[seat][0], 6, 6);
        int r, c, here = -1;
        for (int i = 0; i < S.n; i++) if (S.seat[i] == seat) here = i;
        one(&k, (box){yard.x + 4, yard.y + 4, yard.w - 8, yard.h - 8}, here >= 0 ? 4 : 2);
        if (here >= 0) for (int i = 0; i < 4; i++) { const box b = squares(t, (float)CORNER[seat][1] + (i & 1 ? 4.25f : .75f), (float)CORNER[seat][0] + (i & 2 ? 4.2f : .7f), 1.05f, 1.05f); kit_oval(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, (float)b.w * .3f, (float)b.h * .3f, 2, 0); }
        for (int pos = 1; pos <= 13; pos++) {
            on_way(seat, pos, &r, &c);
            const box b = squares(t, (float)c, (float)r, 1, 1);
            one(&k, b, 1.8f);
            if (pos == 1 && here >= 0) sign(&k, b, SEEN[seat]);
            if (pos == 9 || (pos == 1 && here < 0)) kit_write(&k, "*", (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h * 1.02f, (float)b.h * .72f, KIT_MIDDLE, 3, 1);
        }
        for (int pos = LAST + 1; pos < HOME; pos++) { on_way(seat, pos, &r, &c); const box b = squares(t, (float)c, (float)r, 1, 1); one(&k, b, 1.8f); if (here >= 0) sign(&k, b, SEEN[seat]); }
    }
    const box m = squares(t, 6, 6, 3, 3);
    one(&k, m, 3);
    if (S.moved >= 0 && S.from != YARD) { int r, c; on_way(S.seat[S.moved / 4], S.from, &r, &c); const box b = squares(t, (float)c, (float)r, 1, 1); kit_oval(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, 8, 8, 3, 0); }
    for (int o = 0; o < S.n; o++) for (int i = 0; i < 4; i++) {
        const box b = piece_box(t, o, i);
        table_block(p, b, b.w / 6 + 2, look_of(o), 500 + (unsigned)(o * 4 + i));
        if (o == S.who && table_may(t) && S.die && can(o, i, S.die)) one(&k, (box){b.x - 5, b.y - 5, b.w + 10, b.h + 10}, 5); /* this one may go */
    }
    if (!over()) die_draw(t, p);
}
static int piece_at(const table *t, int x, int y) { /* the nearest one that may go */
    int best = -1, least = 70 * 70;
    for (int i = 0; i < 4; i++) if (can(S.who, i, S.die)) { const box b = piece_box(t, S.who, i); const int dx = b.x + b.w / 2 - x, dy = b.y + b.h / 2 - y; if (dx * dx + dy * dy < least) least = dx * dx + dy * dy, best = i; }
    return best;
}
static box thing(table *t, int x, int y) {
    if (!table_may(t)) return (box){0, 0, 0, 0};
    if (!S.die) return kit_hit(die_box(t), x, y) ? (box){0, 0, 0, 0} : die_box(t);
    const int i = piece_at(t, x, y);
    return i < 0 ? (box){0, 0, 0, 0} : piece_box(t, S.who, i);
}
static void tapped(table *t, int x, int y) {
    if (!table_may(t)) return;
    if (!S.die) { if (!kit_hit(die_box(t), x, y)) table_does(t, ROLL + 1 + (int)(table_dice() * 6)); return; }
    const int i = piece_at(t, x, y);
    if (i >= 0) table_does(t, i);
}
static void says(const int *opt, char out[96]) { snprintf(out, 96, "%s", opt[0] < 3 ? "A six brings a piece out. Tap the die to roll." : "You pass the Kindle around. Tap the die to roll."); }
const play PLAY = {.title = "Ludo", .file = "ludo", .group = {{"Against", {"1 Kindle", "2 Kindles", "3 Kindles", "2 players", "3 players", "4 players"}, 6, 0}},
    .says = says, .soon = 750, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { return S.won != 0; }
int as_ours(int level) { return level; }
#endif
