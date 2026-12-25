/* ludo.c: Ludo, against one to three players of the Kindle, or two to four people. The rules are those of the game on the phone: a six brings a piece out; a six, a piece sent back and a piece
 * that comes home give another roll; three sixes in a row end the turn. Nobody can be sent back from a square with a star, or from a square where a player begins. */
#include "table.h"
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
enum { ROLL = 100, PASSES = 200, YARD = 0, BEGIN = 1, LAST = 51, HOME = 57 }; /* where a piece is, seen by its player: 1 to 51 on the way around, 52 to 56 in his own lane, 57 home */
static struct { int people, computers, seat[4], n; signed char at[4][4]; int who, die, sixes, moved, from, won, was_who, was_die, rolled[4]; signed char was[4][4]; } S; /* seat[i]: 0 lower left (he), then with the clock. die 0: to be rolled. was...: before the last move, for the pictures; rolled: what each player had last */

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
    memcpy(S.was, S.at, sizeof S.was), S.was_who = S.who, S.was_die = S.die;
    if (!S.die) { if (m <= ROLL || m > ROLL + 6) return 0; S.rolled[S.who] = S.die = m - ROLL, S.sixes = S.die == 6 ? S.sixes + 1 : 0; return 1; }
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

/* ---- what he sees: it runs behind the game while something moves (his, 25 Dec 2026: "animate the pieces moving and add a few cues ... right now its very bland") ----
 * The die tumbles, a piece walks square by square, one that is sent back runs home, and what he may move hops a few times. In ultra nothing moves. */
enum { RESTS, TUMBLES, SHOWS, WALKS, STRIKES, RUNS, CHEERS, INVITES };
static struct { int does, who, die, step, piece, hit, slip, up; signed char at[4][4]; char news[40]; } V; /* piece: the one that walks; hit: the one that is sent back; slip: the die is off its place;
                                                                                                          * up: these pieces are in the air, a bit each */
static void rests(void) { V.does = RESTS, V.who = S.who, V.die = S.die, V.slip = V.up = 0, *V.news = 0, memcpy(V.at, S.at, sizeof V.at); }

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
static box die_box(const table *t) { const signed char *q = CORNER[S.seat[V.who]]; return squares(t, (float)q[1] + 2.1f, (float)q[0] + 2.1f, 1.9f, 1.9f); }
static box piece_place(const table *t, int player, int i) {
    const int seat = S.seat[player], at = V.at[player][i];
    if (at == YARD) return squares(t, (float)CORNER[seat][1] + (i & 1 ? 4.25f : .75f), (float)CORNER[seat][0] + (i & 2 ? 4.2f : .7f), 1.05f, 1.05f);
    if (at == HOME) { /* in the middle, each player at his side */
        static const float SIDE[4][4] = {{6.25f, 8.15f, .62f, 0}, {6.05f, 6.25f, 0, .62f}, {6.25f, 6.05f, .62f, 0}, {8.15f, 6.25f, 0, .62f}};
        const float *q = SIDE[seat];
        return squares(t, q[0] + q[2] * (float)i, q[1] + q[3] * (float)i, .68f, .68f);
    }
    int r, c, here = 0, before = 0, others = 0;
    const int thrown = V.does == STRIKES || V.does == RUNS ? V.hit : 0; /* these have no place there any more: nobody makes room for them */
    on_way(seat, at, &r, &c);
    if (thrown >> (player * 4 + i) & 1) here = 1;
    else for (int o = 0; o < S.n; o++) for (int k = 0; k < 4; k++) if (!(thrown >> (o * 4 + k) & 1) && V.at[o][k] != YARD && V.at[o][k] != HOME) { int r2, c2; on_way(S.seat[o], V.at[o][k], &r2, &c2); if (r2 == r && c2 == c) here++, others += o != player, before += o * 4 + k < player * 4 + i; }
    if (!others) return squares(t, (float)c + .1f, (float)r + .08f - .24f * (float)before, .84f, .84f); /* one player's pieces stand on each other */
    return here <= 4 ? squares(t, (float)c + .02f + .48f * (float)(before % 2), (float)r + .02f + .48f * (float)(before / 2), .5f, .5f) : squares(t, (float)c + .02f + .32f * (float)(before % 3), (float)r + .02f + .32f * (float)(before / 3 % 3), .36f, .36f);
}
static box piece_box(const table *t, int player, int i) { box b = piece_place(t, player, i); if (V.up >> (player * 4 + i) & 1) b.y -= cell(t) / 4; return b; }
static void die_draw(table *t, paper *p) {
    static const signed char SPOT[7][6] = {{-1}, {4, -1}, {2, 6, -1}, {2, 4, 6, -1}, {0, 2, 6, 8, -1}, {0, 2, 4, 6, 8, -1}, {0, 2, 3, 5, 6, 8}};
    box b = die_box(t);
    b.x += V.slip * cell(t) / 7, b.y -= abs(V.slip) * cell(t) / 7;
    const box f = kit_front(b, b.w / 7);
    kit_pen k = kit_take(p, 9);
    k.calm = 1;
    kit_block(&k, b, b.w / 7, 4, 0);
    if (!V.die) { kit_hand(p, "Roll", (float)f.x + (float)f.w / 2, (float)f.y + (float)f.h / 2 + 11, (float)f.w * .22f, KIT_MIDDLE); return; }
    for (int i = 0; i < 6 && SPOT[V.die][i] >= 0; i++) kit_disc(&k, (float)f.x + (float)f.w * (.22f + .28f * (float)(SPOT[V.die][i] % 3)), (float)f.y + (float)f.h * (.22f + .28f * (float)(SPOT[V.die][i] / 3)), (float)f.w * .085f, 1);
}
static void one(kit_pen *k, box b, float w) { kit_shape(k, KIT_P({(float)b.x, (float)b.y}, {(float)(b.x + b.w), (float)b.y}, {(float)(b.x + b.w), (float)(b.y + b.h)}, {(float)b.x, (float)(b.y + b.h)}), w, 0); }
static void around(kit_pen *k, box b, float w) { const float x = (float)b.x, y = (float)b.y, r = x + (float)b.w, d = y + (float)b.h; kit_lines(k, KIT_P({x, y}, {r, y}, {r, d}, {x, d}, {x, y}), w, 0, 1); } /* what lies in it stays */
static void sign(kit_pen *k, box b, int who) { /* whose square it is */
    const float x = (float)b.x, y = (float)b.y, s = (float)b.w;
    if (who < STRIPES && kit_now()->board < 128) who ^= WHITE ^ BLACK; /* white stays white in the dark look */
    if (who == BLACK) kit_shape(k, KIT_P({x + s * .3f, y + s * .3f}, {x + s * .7f, y + s * .3f}, {x + s * .7f, y + s * .7f}, {x + s * .3f, y + s * .7f}), 1, 1);
    if (who == WHITE) kit_shape(k, KIT_P({x + s * .3f, y + s * .3f}, {x + s * .7f, y + s * .3f}, {x + s * .7f, y + s * .7f}, {x + s * .3f, y + s * .7f}), 3, 0);
    if (who == STRIPES) for (int i = 0; i < 3; i++) kit_lines(k, KIT_P({x + s * (.28f + .14f * (float)i), y + s * .72f}, {x + s * (.46f + .14f * (float)i), y + s * .28f}), 3, 0, 1);
    if (who == DOTS) for (int i = 0; i < 4; i++) kit_disc(k, x + s * (i & 1 ? .64f : .36f), y + s * (i & 2 ? .64f : .36f), s * .075f, 1);
}
static int look_of(int player) { static const int SEEN[4] = {WHITE, STRIPES, BLACK, DOTS}; return SEEN[S.seat[player]]; }
static int stack(int player, int from, int to, int at) { int n = 0; for (int k = from; k < to; k++) n += at >= BEGIN && at < HOME && S.at[player][k] == at; return n; } /* how many of his pieces from..to stand there */
static void words(const table *t, char line[96], char right[40]) { /* on top: whose turn it is, and what has just happened */
    const int alone = S.people == 1, end = over() && V.does == RESTS, who = end ? S.won : V.who, his = who < S.people;
    const char *name = TABLE_NAME[look_of(who)];
    int one_way;
    (void)t, *right = 0;
    if (end) snprintf(line, 96, his ? alone ? "You win!" : "%s: you win!" : S.computers == 1 ? "The Kindle wins" : "%s: the Kindle wins", name);
    else if (his) snprintf(line, 96, alone ? V.die ? "Your move" : "Your roll" : V.die ? "%s: your move" : "%s: your roll", name);
    else snprintf(line, 96, S.computers == 1 ? "The Kindle plays" : "%s: the Kindle plays", name);
    if (*V.news) snprintf(right, 40, "%s", V.news);
    else if (!over() && V.does == RESTS && S.die && S.sixes == 3) snprintf(right, 40, "Three sixes");
    else if (!over() && V.does == RESTS && S.die && !ways(S.who, S.die, &one_way)) snprintf(right, 40, "No move with %d", S.die);
}
static void draw(table *t, paper *p) {
    char line[96], right[40];
    words(t, line, right);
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
        if (here == V.who && !(over() && V.does == RESTS)) one(&k, (box){yard.x + 14, yard.y + 14, yard.w - 28, yard.h - 28}, 9); /* it is his turn */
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
    for (int i = 0; i < 2; i++) kit_lines(&k, KIT_P({(float)m.x, (float)(i ? m.y + m.h : m.y)}, {(float)(m.x + m.w), (float)(i ? m.y : m.y + m.h)}), 2, 0, 1); /* each one's side of the home */
    if (table_may(t) && S.die) for (int i = 0; i < 4; i++) if (can(S.who, i, S.die)) { /* where it would come to */
        const int to = S.at[S.who][i] == YARD ? BEGIN : S.at[S.who][i] + S.die;
        int r, c;
        if (to == HOME) continue;
        on_way(S.seat[S.who], to, &r, &c);
        const box b = squares(t, (float)c, (float)r, 1, 1);
        kit_oval(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, (float)b.w * .38f, (float)b.h * .38f, 4, 0);
    }
    if (V.does == RESTS && S.moved >= 0 && S.from != YARD) { int r, c; on_way(S.seat[S.moved / 4], S.from, &r, &c); const box b = squares(t, (float)c, (float)r, 1, 1); kit_oval(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, 8, 8, 3, 0); }
    const int runs = V.does == STRIKES || V.does == RUNS ? V.hit : 0;
    for (int pass = 0; pass < 2; pass++) for (int o = 0; o < S.n; o++) for (int i = 0; i < 4; i++) {
        const box b = piece_box(t, o, i);
        if ((runs >> (o * 4 + i) & 1) != pass) continue; /* who is sent home runs in front of the others */
        table_block(p, b, b.w / 6 + 2, look_of(o), 500 + (unsigned)(o * 4 + i));
        if (o == S.who && table_may(t) && S.die && can(o, i, S.die) && !stack(o, i + 1, 4, S.at[o][i])) around(&k, (box){b.x - 7, b.y - 7, b.w + 14, b.h + 14 + stack(o, 0, i, S.at[o][i]) * cell(t) / 4}, 5); /* this one may go; a tower has one frame */
    }
    if (!over() || V.does != RESTS) die_draw(t, p);
    if (V.does != RESTS) ink_look(t->a, INK_FILM, (box){all.x - 6, all.y - 6, all.w + 12, all.h + 12});
}
static box box_both(box a, box b) { const int x = a.x < b.x ? a.x : b.x, y = a.y < b.y ? a.y : b.y, r = a.x + a.w > b.x + b.w ? a.x + a.w : b.x + b.w, d = a.y + a.h > b.y + b.h ? a.y + a.h : b.y + b.h; return (box){x, y, r - x, d - y}; }
/* The next picture of what moves: only what differs from the last one is painted. */
static void differs(table *t, box was[4][4], box die, int words_too) {
    const int s = cell(t);
    box now = die_box(t), all = {0, 0, 0, 0};
    for (int o = 0; o < S.n; o++) for (int i = 0; i < 4; i++) { const box b = piece_box(t, o, i); if (memcmp(&b, &was[o][i], sizeof b)) all = box_empty(all) ? b : box_both(all, b), all = box_both(all, was[o][i]); }
    if (!box_empty(all)) ink_change(t->a, (box){all.x - 8, all.y - 8, all.w + 18, all.h + 18});
    if (!box_empty(die)) die = box_both(die, now), ink_change(t->a, (box){die.x - s / 2, die.y - s / 2, die.w + s, die.h + s});
    if (words_too) table_all(t);
}
static int steps(int from, int to) { return from == YARD ? 1 : to - from; }
static int walks(table *t) { /* a move of a piece begins */
    V.does = WALKS, V.step = 0, V.piece = S.moved, V.hit = 0;
    for (int o = 0; o < S.n; o++) for (int i = 0; i < 4; i++) if (o * 4 + i != S.moved && S.was[o][i] != S.at[o][i]) V.hit |= 1 << (o * 4 + i);
    memcpy(V.at, S.was, sizeof V.at), V.who = S.was_who, V.die = S.was_die, V.slip = V.up = 0, *V.news = 0;
    table_all(t);
    return 160;
}
static int invites(table *t) { /* it is his turn: the die rocks, or the pieces that may go hop, and he need not wait for the end of it */
    int one_way;
    rests(), table_all(t);
    if (over() || turn() != TURN_HIS || (S.die && !ways(S.who, S.die, &one_way))) return 0;
    V.does = INVITES, V.step = 0;
    return -350;
}
static int moves(table *t, int first) {
    enum { FACES = 7, HOPS = 6, ROCKS = 6, CHEER = 10 };
    static const signed char ROLLS[FACES] = {3, 5, 1, 6, 2, 4, 1}, SLIPS[FACES] = {-3, 2, 3, -2, -3, 2, 1};
    if (ink_saver(t->a) == 2) { rests(); if (first) table_all(t); return 0; } /* ultra: nothing moves */
    if (first == 2) return invites(t);
    if (first) {
        if (S.moved >= 0 && S.was_die && memcmp(S.was, S.at, sizeof S.at)) return walks(t);
        if (S.was_die) return invites(t); /* he had no way to go */
        memcpy(V.at, S.at, sizeof V.at), V.does = TUMBLES, V.step = S.was_who < S.people ? 0 : FACES - 4, /* the Kindle rolls a bit faster */ V.who = S.was_who, V.up = 0, *V.news = 0, table_all(t);
    }
    box was[4][4];
    const box die = die_box(t), none = {0, 0, 0, 0};
    for (int o = 0; o < S.n; o++) for (int i = 0; i < 4; i++) was[o][i] = piece_box(t, o, i);
    const int k = V.step++, who = V.piece / 4, i = V.piece % 4;
    int one_way;
    switch (V.does) {
    case TUMBLES:
        if (k < FACES) { V.die = ROLLS[(k + S.was_who * 3 + S.rolled[S.was_who]) % FACES], V.slip = SLIPS[k], differs(t, was, die, 0); return 110; }
        V.die = S.rolled[S.was_who], V.slip = 0, V.does = SHOWS;
        if (V.die == 6 && S.sixes < 3) snprintf(V.news, sizeof V.news, "A six!");
        differs(t, was, die, *V.news != 0);
        return S.was_who < S.people ? 450 : 350;
    case SHOWS: return invites(t);
    case WALKS: {
        const int from = S.was[who][i], to = S.at[who][i], n = steps(from, to);
        if (k < 2 * n) { /* up, and down on the next square */
            if (k & 1) V.up = 0; else V.up = 1 << V.piece, V.at[who][i] = (signed char)(from == YARD ? 1 : from + k / 2 + 1);
            differs(t, was, none, 0);
            return k & 1 ? 90 : 110;
        }
        if (V.hit) { V.does = STRIKES, V.step = 0, snprintf(V.news, sizeof V.news, "Sent home!"), table_all(t); return 60; }
        if (to == HOME) { V.does = CHEERS, V.step = 0, snprintf(V.news, sizeof V.news, over() ? "All four are home!" : "One more is home!"), table_all(t); return 60; }
        return invites(t);
    }
    case STRIKES: /* it is thrown up twice, then it runs all the way back */
        if (k < 4) { V.up = k & 1 ? 0 : V.hit, differs(t, was, none, 0); return 120; }
        V.does = RUNS;
        return 60;
    case RUNS: {
        int left = 0;
        for (int o = 0; o < S.n; o++) for (int q = 0; q < 4; q++) if (V.hit >> (o * 4 + q) & 1 && V.at[o][q] != YARD) { const int at = V.at[o][q] - 4; V.at[o][q] = (signed char)(at < 1 ? YARD : at), left |= at >= 1; }
        differs(t, was, none, 0);
        return left ? 80 : (V.does = SHOWS, 500);
    }
    case CHEERS: /* those who are home are glad: all four at the end, else the new one */
        if (k < CHEER) { V.up = 0; if (!(k & 1)) for (int q = 0; q < 4; q++) if (over() ? (q + k / 2) & 1 : q == i) V.up |= 1 << (who * 4 + q); differs(t, was, none, 0); return 130; }
        return invites(t);
    case INVITES:
        if (!S.die && k < ROCKS) { V.slip = k == ROCKS - 1 ? 0 : k & 1 ? 1 : -1, differs(t, was, die, 0); return -140; }
        if (S.die && k < HOPS && ways(S.who, S.die, &one_way) > 1) { V.up = 0; if (!(k & 1)) for (int q = 0; q < 4; q++) if (can(S.who, q, S.die)) V.up |= 1 << (S.who * 4 + q); differs(t, was, none, 0); return -170; }
        rests(), ink_change(t->a, squares(t, -.1f, -.1f, 15.2f, 15.2f));
        return 0;
    }
    return 0;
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
    .says = says, .soon = 350, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped, .rests = rests, .moves = moves};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { return S.won != 0; }
int as_ours(int level) { return level; }
#endif
