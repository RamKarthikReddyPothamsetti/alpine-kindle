/* barrier.c: Barrier. Two pawns, each wants to reach the other side; in his turn a player steps, or puts up a wall two squares long. A way must always stay open for both. Against the Kindle in
 * three levels, or two people. The first tap in a gap shows the wall, the second puts it up. */
#include "table.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
enum { N = 9, WALLS = 10, LEVEL_AT = 100, UPRIGHT_AT = 200, EASY = 0, MEDIUM, HARD, PEOPLE };
/* A move: 0 to 80 a step to that square; 100 + 8 * row + column a level wall below that square and the one right of it; 200 + ... an upright wall right of it and the one below. */
typedef struct { uint16_t down[N], right[N]; uint8_t level[8], upright[8]; signed char at[2], left[2]; int next; } board; /* down[r], bit c: the way from row r to the next one is free there */
static struct { board b; int against, from, wall, trouble; } S;

/* ---- the rules ---- */
static int goal(int who) { return who ? N - 1 : 0; }
static void clear(board *b) { *b = (board){.at = {76, 4}, .left = {WALLS, WALLS}}; for (int r = 0; r < N; r++) b->down[r] = r < N - 1 ? 0x1ff : 0, b->right[r] = 0xff; }
static void start(const int *opt) { memset(&S, 0, sizeof S), clear(&S.b), S.against = opt[0], S.from = S.wall = -1; }
static int far(const board *b, int who) { /* so many steps to the other side; -1: there is no way */
    uint16_t f[N] = {0};
    const int r0 = b->at[who] / N, end = goal(who);
    f[r0] = (uint16_t)(1 << b->at[who] % N);
    if (r0 == end) return 0;
    for (int d = 1, low = r0, high = r0; ; d++) {
        uint16_t before = 0, any = 0;
        if (low > 0) low--;
        if (high < N - 1) high++;
        for (int r = low; r <= high; r++) {
            const uint16_t me = f[r], next = r < N - 1 ? f[r + 1] : 0;
            uint16_t to = (uint16_t)(me | (me & b->right[r]) << 1 | (me >> 1 & b->right[r]) | (next & b->down[r]));
            if (r) to = (uint16_t)(to | (before & b->down[r - 1]));
            before = me, any |= (uint16_t)(to ^ me), f[r] = to;
        }
        if (f[end]) return d;
        if (!any) return -1;
    }
}
static int open_to(const board *b, int q, int d) { /* 0 up, 1 down, 2 left, 3 right: the square there, or -1 */
    const int r = q / N, c = q % N;
    return d == 0 ? r && b->down[r - 1] >> c & 1 ? q - N : -1 : d == 1 ? b->down[r] >> c & 1 ? q + N : -1 : d == 2 ? c && b->right[r] >> (c - 1) & 1 ? q - 1 : -1 : b->right[r] >> c & 1 ? q + 1 : -1;
}
static int steps(const board *b, int out[8]) { /* over the other pawn; and beside it when a wall is behind it */
    const int me = b->at[b->next], you = b->at[b->next ^ 1];
    int n = 0;
    for (int d = 0; d < 4; d++) {
        const int to = open_to(b, me, d);
        if (to < 0) continue;
        if (to != you) { out[n++] = to; continue; }
        const int over = open_to(b, you, d);
        if (over >= 0) { out[n++] = over; continue; }
        for (int e = d < 2 ? 2 : 0, k = 0; k < 2; k++, e++) { const int side = open_to(b, you, e); if (side >= 0) out[n++] = side; }
    }
    return n;
}
static void wall_put(board *b, int m) {
    const int up = m >= UPRIGHT_AT, i = m - (up ? UPRIGHT_AT : LEVEL_AT), r = i / 8, c = i % 8;
    if (up) b->upright[r] |= (uint8_t)(1 << c), b->right[r] &= (uint16_t)~(1 << c), b->right[r + 1] &= (uint16_t)~(1 << c);
    else b->level[r] |= (uint8_t)(1 << c), b->down[r] &= (uint16_t)~(3 << c);
}
enum { GOOD, TAKEN, CLOSES, NO_WALLS };
static int wall_fits(const board *b, int m) {
    const int up = m >= UPRIGHT_AT, i = m - (up ? UPRIGHT_AT : LEVEL_AT), r = i / 8, c = i % 8;
    if (!b->left[b->next]) return NO_WALLS;
    if ((b->level[r] | b->upright[r]) >> c & 1) return TAKEN;
    if (up ? (r && b->upright[r - 1] >> c & 1) || (r < 7 && b->upright[r + 1] >> c & 1) : (c && b->level[r] >> (c - 1) & 1) || (c < 7 && b->level[r] >> (c + 1) & 1)) return TAKEN;
    board to = *b;
    wall_put(&to, m);
    return far(&to, 0) < 0 || far(&to, 1) < 0 ? CLOSES : GOOD;
}
static int is_wall(int m) { return (m >= LEVEL_AT && m < LEVEL_AT + 64) || (m >= UPRIGHT_AT && m < UPRIGHT_AT + 64); }
static int over(void) { return S.b.at[0] / N == goal(0) || S.b.at[1] / N == goal(1); }
static int turn(void) { return S.against != PEOPLE && S.b.next ? TURN_OURS : TURN_HIS; }
static void go(board *b, int m) { if (m < N * N) b->at[b->next] = (signed char)m; else wall_put(b, m), b->left[b->next]--; b->next ^= 1; }
static int does(int m) {
    int to[8], n, good = 0;
    if (over()) return 0;
    if (m >= 0 && m < N * N) { n = steps(&S.b, to); for (int i = 0; i < n; i++) good |= to[i] == m; if (!good) return 0; S.from = S.b.at[S.b.next], S.wall = -1; }
    else if (is_wall(m) && wall_fits(&S.b, m) == GOOD) S.from = -1, S.wall = m;
    else return 0;
    go(&S.b, m);
    return 1;
}

/* ---- how the Kindle plays: it looks some moves ahead, and counts who is nearer. Of the walls only those come into question that lie across the other one's shortest way ---- */
static double stop_at;
static int nodes, late;
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (double)t.tv_sec * 1000 + (double)t.tv_nsec / 1e6; }
static int counts(const board *b) { const int me = b->next, own = far(b, me), his = far(b, me ^ 1); return (his - own) * 16 + 8 + (b->left[me] - b->left[me ^ 1]) * (his + own > 8 ? 4 : 2); }
static int across(const board *b, int out[96]) { /* walls that lie across his shortest way */
    board w = *b;
    const int who = b->next ^ 1;
    int n = 0, left = far(b, who);
    while (left > 0) {
        const int q = w.at[who], r = q / N, c = q % N;
        int d = 0;
        for (; d < 4; d++) { const int to = open_to(b, q, d); if (to < 0) continue; w.at[who] = (signed char)to; if (far(&w, who) == left - 1) break; }
        if (d == 4) break;
        const int up = d >= 2, wr = d == 0 ? r - 1 : r, wc = d == 2 ? c - 1 : c;
        for (int k = 0; k < 2; k++) {
            const int a = up ? wr - k : wr, e = up ? wc : wc - k, m = (up ? UPRIGHT_AT : LEVEL_AT) + a * 8 + e;
            if (a < 0 || e < 0 || a > 7 || e > 7) continue;
            int had = 0;
            for (int i = 0; i < n; i++) had |= out[i] == m;
            if (!had && wall_fits(b, m) == GOOD) out[n++] = m;
        }
        left--;
    }
    return n;
}
static int look(const board *b, int deep, int low, int high) {
    if (b->at[b->next ^ 1] / N == goal(b->next ^ 1)) return -5000 - deep;
    if (!deep) return counts(b);
    if (!(++nodes & 63) && ms() > stop_at) late = 1;
    if (late) return 0;
    int m[110], n = steps(b, m), best = -100000;
    if (b->left[b->next]) n += across(b, m + n);
    for (int i = 0; i < n && !late; i++) {
        board to = *b;
        go(&to, m[i]);
        const int v = -look(&to, deep - 1, -high, -low);
        if (v > best) best = v;
        if (v > low) low = v;
        if (low >= high) break;
    }
    return best;
}
static int thinks(int quick) {
    int m[110], worth[110], n = steps(&S.b, m), best = m[0];
    const int noise = S.against == EASY ? 44 : S.against == MEDIUM ? 14 : 3, deepest = S.against == EASY ? 1 : S.against == MEDIUM ? 2 : 12;
    if (S.b.left[S.b.next]) n += across(&S.b, m + n);
    stop_at = ms() + (S.against == HARD ? quick ? 250 : 900 : 3000), nodes = late = 0;
    for (int i = 0; i < n; i++) worth[i] = (int)(table_dice() * noise);
    for (int deep = 1; deep <= deepest && !late; deep++) {
        int v[110], top = -100000, at = 0;
        for (int i = 0; i < n && !late; i++) {
            board to = S.b;
            go(&to, m[i]);
            v[i] = -look(&to, deep - 1, -100000, 100000 < -top + 60 ? 100000 : -top + 60) + worth[i];
            if (!late && v[i] > top) top = v[i], at = i;
        }
        if (late) break;
        best = m[at];
        if (top > 4000) break;
        const int a = m[at], b = worth[at]; /* the best one first: then the next round is quicker */
        memmove(m + 1, m, sizeof *m * (size_t)at), memmove(worth + 1, worth, sizeof *worth * (size_t)at), m[0] = a, worth[0] = b;
    }
    return best;
}

/* ---- the page ---- */
static int ghost = -1; /* the wall he has shown, and not put up yet */
static void rests(void) { ghost = -1, S.trouble = 0; }
typedef struct { int x, y, s, g; } place;
static place at(const table *t) { return t->a->turned ? (place){60, 252, 74, 14} : (place){69, 372, 88, 18}; }
static box square(const place *l, int q) { const int a = l->s + l->g; return (box){l->x + q % N * a, l->y + q / N * a, l->s, l->s}; }
static box wall_box(const place *l, int m) {
    const int up = m >= UPRIGHT_AT, i = m - (up ? UPRIGHT_AT : LEVEL_AT), r = i / 8, c = i % 8, a = l->s + l->g, whole = 2 * l->s + l->g;
    return up ? (box){l->x + c * a + l->s - 1, l->y + r * a, l->g + 5, whole} : (box){l->x + c * a, l->y + r * a + l->s - 3, whole + 3, l->g + 5};
}
static void pawn(paper *p, box b, int who) {
    const float u = (float)b.w / 100;
#define PART(a, c, d, e) (box){b.x + (int)((a) * u), b.y + (int)((c) * u), (int)((d) * u), (int)((e) * u)}
    table_block(p, PART(9, 54, 86, 42), (int)(11 * u), who, 41), table_block(p, PART(26, 4, 56, 56), (int)(11 * u), who, 42);
#undef PART
}
static void draw(table *t, paper *p) {
    char line[96];
    const place l = at(t);
    const int alone = S.against != PEOPLE, wide = t->a->turned, white_won = S.b.at[0] / N == goal(0);
    int to[8];
    if (over()) snprintf(line, sizeof line, "%s", alone ? white_won ? "You win!" : "The Kindle wins" : white_won ? "White: you win!" : "Black: you win!");
    else snprintf(line, sizeof line, "%s", alone ? S.b.next ? "The Kindle is thinking" : "Your turn" : S.b.next ? "Black: your turn" : "White: your turn");
    table_says(t, p, line, 0);
    static const char *const WHY[] = {"", "There is a wall in the way.", "A way must stay open for both.", "You have no walls left."};
    snprintf(line, sizeof line, "%s", over() ? "" : ghost >= 0 ? "Tap the wall again to put it up." : S.trouble ? WHY[S.trouble] : table_may(t) && t->n < 6 ? "Tap a dot to step, or a gap for a wall." : "");
    if (wide) kit_type(p, KIT_PLAIN, 28, 940, 990, line, kit_now()->text); else kit_type(p, KIT_PLAIN, 31, 536 - kit_width(KIT_PLAIN, 31, line) / 2, 1418, line, kit_now()->text);
    for (int who = 0; who < 2; who++) for (int i = 0; i < S.b.left[who]; i++) /* the walls that are left: his below, the other one's above */
        table_block(p, wide ? (box){940 + i % 5 * 88, (who ? 440 : 820) + i / 5 * 38, 76, 24} : (box){69 + i * 94, who ? 330 : 1340, 84, 24}, 6, who, 300 + (unsigned)i);
    if (wide) kit_hand(p, alone ? "The Kindle" : "Black", 940, 418, 30, KIT_LEFT), kit_hand(p, alone ? "You" : "White", 940, 798, 30, KIT_LEFT);
    const int all = N * l.s + (N - 1) * l.g;
    kit_bare(p, (box){l.x - 8, l.y - 8, all + 16, all + 16});
    kit_pen k = kit_take(p, 55);
    k.calm = 1;
    for (int q = 0; q < N * N; q++) {
        const box b = square(&l, q);
        if (box_empty(box_cut(b, p->clip))) continue;
        kit_shape(&k, KIT_P({(float)b.x + 1, (float)b.y + 1}, {(float)(b.x + b.w) - 1, (float)b.y + 1}, {(float)(b.x + b.w) - 1, (float)(b.y + b.h) - 1}, {(float)b.x + 1, (float)(b.y + b.h) - 1}), 1.8f, 0);
        if (q == S.from) kit_oval(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, 13, 13, 3, 0);
    }
    if (table_may(t)) for (int i = 0, n = steps(&S.b, to); i < n; i++) { const box b = square(&l, to[i]); kit_disc(&k, (float)b.x + (float)b.w / 2, (float)b.y + (float)b.h / 2, 10, 1); }
    pawn(p, square(&l, S.b.at[0]), WHITE), pawn(p, square(&l, S.b.at[1]), BLACK);
    for (int i = 0; i < 64; i++) for (int up = 0; up < 2; up++) if ((up ? S.b.upright : S.b.level)[i / 8] >> i % 8 & 1) table_block(p, wall_box(&l, (up ? UPRIGHT_AT : LEVEL_AT) + i), 6, BLACK, 400 + (unsigned)i);
    if (ghost >= 0) table_block(p, wall_box(&l, ghost), 6, WHITE, 399);
}
static int finger(const table *t, int x, int y) { /* what he means: a square he may go to, or the wall in the gap that is nearest. -1: beside the board */
    const place l = at(t);
    const int a = l.s + l.g, all = N * a - l.g, may = l.s / 7;
    int to[8];
    if (x < l.x - 20 || y < l.y - 20 || x > l.x + all + 20 || y > l.y + all + 20) return -1;
    if (ghost >= 0) { const box b = wall_box(&l, ghost); if (box_has((box){b.x - 26, b.y - 26, b.w + 52, b.h + 52}, x, y)) return ghost; }
    for (int i = 0, n = steps(&S.b, to); i < n; i++) { const box b = square(&l, to[i]); if (box_has((box){b.x + may, b.y + may, b.w - 2 * may, b.h - 2 * may}, x, y)) return to[i]; }
    const float u = (float)(x - l.x + l.g / 2) / (float)a, v = (float)(y - l.y + l.g / 2) / (float)a, du = fabsf(u - roundf(u)), dv = fabsf(v - roundf(v)); /* how far to the gap beside, and to the one below */
    const int up = du < dv;
    int c = up ? (int)roundf(u) - 1 : (int)roundf(u - 1), r = up ? (int)roundf(v - 1) : (int)roundf(v) - 1;
    c = c < 0 ? 0 : c > 7 ? 7 : c, r = r < 0 ? 0 : r > 7 ? 7 : r;
    return (up ? UPRIGHT_AT : LEVEL_AT) + r * 8 + c;
}
static box thing(table *t, int x, int y) {
    const int m = table_may(t) ? finger(t, x, y) : -1;
    const place l = at(t);
    return m < 0 ? (box){0, 0, 0, 0} : m < N * N ? square(&l, m) : wall_box(&l, m);
}
static void tapped(table *t, int x, int y) {
    const int m = table_may(t) ? finger(t, x, y) : -1;
    if (m < 0) return;
    if (m < N * N || m == ghost) { table_does(t, m); return; }
    S.trouble = wall_fits(&S.b, m), ghost = S.trouble == GOOD ? m : -1, table_all(t);
}
static void says(const int *opt, char out[96]) {
    static const char *const LINE[4] = {"It takes the short way, and rarely minds yours.", "It thinks about your next move.", "It looks as far ahead as it can.", "You take turns on this Kindle."};
    snprintf(out, 96, "%s", LINE[opt[0]]);
}
const play PLAY = {.title = "Barrier", .file = "barrier", .group = {{"Against", {"Easy", "Medium", "Hard", "Two players"}, 4, 1}},
    .says = says, .back = 1, .soon = 400, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped, .rests = rests};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { return S.b.at[1] / N == goal(1); }
int as_ours(int level) { static int kept; if (level >= 0) kept = S.against, S.against = level; else S.against = kept; return 0; }
#endif
