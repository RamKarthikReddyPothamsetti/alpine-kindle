/* boxes.c: Dots and Boxes. Whoever draws the fourth side of a box keeps it, and draws again. Against the Kindle in three levels, or two to four people. */
#include "table.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
enum { AGAINST, SIZE };
enum { EASY, MEDIUM, HARD, TWO };                       /* TWO, 3, 4: so many people */
enum { SIDE_MOST = 8, BOXES = SIDE_MOST * SIDE_MOST, LINES = 2 * SIDE_MOST * (SIDE_MOST + 1) };
/* Lines: first the level ones, n in each of n + 1 rows, then the upright ones, n + 1 in each of n rows. */
typedef struct { uint8_t line[LINES], sides[BOXES]; } net;
static struct { int n, against, people, next, last; net now; signed char owner[BOXES]; int score[4]; } S;

/* ---- the rules ---- */
static int lines(void) { return 2 * S.n * (S.n + 1); }
static int around(int l, int b[2]) { /* the boxes on both sides of a line */
    const int n = S.n, level = n * (n + 1);
    int k = 0;
    if (l < level) { const int r = l / n, c = l % n; if (r) b[k++] = (r - 1) * n + c; if (r < n) b[k++] = r * n + c; }
    else { const int r = (l - level) / (n + 1), c = (l - level) % (n + 1); if (c) b[k++] = r * n + c - 1; if (c < n) b[k++] = r * n + c; }
    return k;
}
static void sides_of(int b, int l[4]) { const int n = S.n, r = b / n, c = b % n, level = n * (n + 1); l[0] = r * n + c, l[1] = (r + 1) * n + c, l[2] = level + r * (n + 1) + c, l[3] = l[2] + 1; }
static int put(net *w, int l) { int b[2], got = 0; w->line[l] = 1; for (int i = 0, k = around(l, b); i < k; i++) got += ++w->sides[b[i]] == 4; return got; }
static void take(net *w, int l) { int b[2]; w->line[l] = 0; for (int i = 0, k = around(l, b); i < k; i++) w->sides[b[i]]--; }
static void start(const int *opt) { memset(&S, 0, sizeof S), S.against = opt[AGAINST], S.people = opt[AGAINST] < TWO ? 2 : opt[AGAINST] - 1, S.n = 4 + 2 * opt[SIZE], S.last = -1, memset(S.owner, -1, sizeof S.owner); }
static int over(void) { int s = 0; for (int i = 0; i < 4; i++) s += S.score[i]; return s == S.n * S.n; }
static int turn(void) { return S.against < TWO && S.next == 1 ? TURN_OURS : TURN_HIS; }
static int does(int l) {
    int b[2];
    if (l < 0 || l >= lines() || S.now.line[l]) return 0;
    const int got = put(&S.now, l);
    S.last = l;
    for (int i = 0, k = around(l, b); i < k; i++) if (S.now.sides[b[i]] == 4) S.owner[b[i]] = (signed char)S.next, S.score[S.next]++;
    if (!got) S.next = (S.next + 1) % S.people;
    return 1;
}

/* ---- how the Kindle plays ----
 * While there is a line that gives nothing away, it draws one. Afterwards only chains are left: rows of boxes that all fall once one of them is opened. Whoever has to open one gives it away;
 * but the other may leave its last two boxes (four of a ring), and then the first has to open the next one, too. What that is worth is counted exactly (`opens`). */
static int safe(const net *w, int l) { int b[2]; for (int i = 0, k = around(l, b); i < k; i++) if (w->sides[b[i]] >= 2) return 0; return !w->line[l]; }
static int closing(const net *w) { int l[4]; for (int b = 0; b < S.n * S.n; b++) if (w->sides[b] == 3) { sides_of(b, l); for (int i = 0; i < 4; i++) if (!w->line[l[i]]) return l[i]; } return -1; }
typedef struct { int n, size[BOXES], ring[BOXES], line[BOXES]; } chains; /* line: the one to open it with */
static int other(int l, int b) { int q[2]; const int k = around(l, q); return k < 2 ? -1 : q[0] == b ? q[1] : q[0]; }
static void find(const net *w, chains *c) {
    uint8_t seen[BOXES] = {0};
    int l[4];
    c->n = 0;
    for (int b = 0; b < S.n * S.n; b++) {
        if (seen[b] || w->sides[b] != 2) continue;
        int size = 1, ring = 0, mid = -1, edge = -1;
        seen[b] = 1, sides_of(b, l);
        for (int d = 0; d < 4 && !ring; d++) {
            if (w->line[l[d]]) continue;
            int at = b, by = l[d];
            for (;;) { /* along the open sides until something else than a box with two sides comes */
                const int to = other(by, at);
                if (to == b && at != b) { ring = 1; break; }
                if (to < 0 || w->sides[to] != 2 || seen[to]) { edge = by; break; }
                seen[to] = 1, size++, mid = by, at = to;
                int m[4];
                sides_of(to, m);
                for (int i = 0; i < 4; i++) if (!w->line[m[i]] && m[i] != by) { by = m[i]; break; }
            }
        }
        c->size[c->n] = size, c->ring[c->n] = ring, c->line[c->n++] = size == 2 && !ring && mid >= 0 ? mid : edge >= 0 ? edge : mid; /* a chain of two is opened in its middle: then nothing of it can be left */
    }
}
/* What it is worth for the one who must open a chain now, if both go on well. which: the one to open. */
static struct { uint64_t key; int value; } MEMO[1 << 12];
static int worth(int size, int ring, int rest) { /* for the one who takes; rest: opens() of all the others */
    const int all = size + rest, left = ring ? 4 : 2;
    const int leaves = (ring ? size >= 4 : size >= 3) ? size - 2 * left - rest : -1000;
    return all > leaves ? all : leaves;
}
static int opens(int chain[], int ring[], int *which, int deep) { /* how many of each size there are */
    uint64_t key = 14695981039346656037u;
    int best = -10000, any = 0;
    for (int i = 1; i <= BOXES; i++) key = (key ^ (uint64_t)(chain[i] * 41 + ring[i] + 7 * i)) * 1099511628211u;
    if (!which && MEMO[key >> 52].key == key) return MEMO[key >> 52].value;
    for (int r = 0; r < 2; r++) for (int i = 1, tried = 0; i <= BOXES; i++) {
        int *of = r ? ring : chain;
        if (!of[i]) continue;
        any = 1;
        if (deep > 5 && tried) break; /* the smallest one is nearly always right */
        tried = 1, of[i]--;
        const int v = -worth(i, r, opens(chain, ring, 0, deep + 1));
        of[i]++;
        if (v > best) { best = v; if (which) *which = i + r * 100; }
    }
    if (!any) best = 0;
    MEMO[key >> 52].key = key, MEMO[key >> 52].value = best;
    return best;
}
static int must_open(const net *w, int *line) {
    chains c;
    int chain[BOXES + 1] = {0}, ring[BOXES + 1] = {0}, which = 0;
    find(w, &c);
    for (int i = 0; i < c.n; i++) (c.ring[i] ? ring : chain)[c.size[i]]++;
    const int v = opens(chain, ring, line ? &which : 0, 0);
    if (line) { *line = -1; for (int i = 0; i < c.n; i++) if (c.size[i] == which % 100 && c.ring[i] == which / 100) *line = c.line[i]; }
    return v;
}
static int any_safe(const net *w) { for (int l = 0; l < lines(); l++) if (safe(w, l)) return 1; return 0; }
/* Boxes lie open: take them, or leave the last ones? The value for the one whose turn it is. */
static int leaving(const net *w, int out[2]) { /* the line that leaves two boxes at the end of a chain, or four of a ring: when just these are open */
    int open[BOXES], n = 0, k = 0, l[4];
    for (int b = 0; b < S.n * S.n; b++) if (w->sides[b] == 3) open[n++] = b;
    if (n < 1 || n > 2) return 0;
    for (int i = 0; i < n; i++) { /* from an open box into the one beside it, and out of that one */
        sides_of(open[i], l);
        int by = -1;
        for (int d = 0; d < 4; d++) if (!w->line[l[d]]) by = l[d];
        const int next = other(by, open[i]);
        if (next < 0 || w->sides[next] != 2) return 0;
        sides_of(next, l);
        for (int d = 0; d < 4; d++) if (!w->line[l[d]] && l[d] != by) { const int far = other(l[d], next); if (n == 1 || (far >= 0 && w->sides[far] == 2)) out[k++] = l[d]; }
    }
    return n == 1 ? k == 1 : k == 2 && out[0] == out[1];
}
static int gathers(net *w, int *line) {
    int out[2], first = -1;
    const int l = closing(w);
    if (l < 0) return must_open(w, line);
    const int got = put(w, l);
    int best = got + gathers(w, 0);
    take(w, l), first = l;
    if (leaving(w, out)) { /* he gets these, and then he has to open */
        int n = 0;
        for (int b = 0; b < S.n * S.n; b++) n += w->sides[b] == 3;
        net rest = *w;
        put(&rest, out[0]);
        for (int c; (c = closing(&rest)) >= 0;) put(&rest, c);
        const int v = -(n == 1 ? 2 : 4) - must_open(&rest, 0);
        if (v > best) best = v, first = out[0];
    }
    if (line) *line = first;
    return best;
}
/* A few safe lines are left: who will have to open the first chain? Tried to the end, as long as that is quick. */
static int tries_left;
static int calm(net *w, int *line, int low, int high) {
    int best = -10000, any = 0;
    for (int l = 0; l < lines(); l++) {
        if (!safe(w, l)) continue;
        any = 1;
        if (--tries_left < 0) return 0;
        put(w, l);
        const int v = -calm(w, 0, -high, -low);
        take(w, l);
        if (v > best) { best = v; if (line) *line = l; }
        if (v > low) low = v;
        if (low >= high) break;
    }
    return any ? best : must_open(w, line);
}
static int one_of(const net *w, int (*good)(const net *, int)) { int n = 0, pick = -1; for (int l = 0; l < lines(); l++) if (!w->line[l] && (!good || good(w, l)) && table_dice() * ++n < 1) pick = l; return pick; }
static int thinks(int quick) {
    net w = S.now;
    const int l = closing(&w), some = any_safe(&w);
    int pick = -1, n = 0;
    if (S.against == EASY) { if (l >= 0 && table_dice() < .9) return l; return table_dice() < .6 && some ? one_of(&w, safe) : one_of(&w, 0); }
    if (l >= 0 && (some || S.against == MEDIUM)) return l;
    if (S.against == HARD && !some) { gathers(&w, &pick); return pick >= 0 && !w.line[pick] ? pick : one_of(&w, 0); }
    for (int i = 0; i < lines(); i++) n += safe(&w, i);
    if (some) {
        if (S.against == HARD && n <= 14) { tries_left = quick ? 4000 : 24000; calm(&w, &pick, -10000, 10000); if (tries_left >= 0 && pick >= 0) return pick; }
        return one_of(&w, safe);
    }
    chains c; /* the middle one opens the smallest chain, and never leaves anything */
    find(&w, &c);
    for (int i = 0, least = 1000; i < c.n; i++) if (c.size[i] < least) least = c.size[i], pick = c.line[i];
    return pick >= 0 && !w.line[pick] ? pick : one_of(&w, 0);
}

/* ---- the page ---- */
static int step(const table *t) { return (t->a->turned ? 780 : 920) / S.n; }
static void dot_at(const table *t, int i, int j, int *x, int *y) { const int s = step(t), all = s * S.n; *x = (t->a->turned ? 60 : (1072 - all) / 2) + i * s, *y = (t->a->turned ? 252 : 400) + j * s; }
static void ends(const table *t, int l, int p[4]) { /* where a line begins and ends */
    const int n = S.n, level = n * (n + 1), up = l >= level, r = up ? (l - level) / (n + 1) : l / n, c = up ? (l - level) % (n + 1) : l % n;
    dot_at(t, c, r, p, p + 1), dot_at(t, c + !up, r + up, p + 2, p + 3);
}
static box line_box(const table *t, int l) { int p[4]; ends(t, l, p); return p[1] == p[3] ? (box){p[0] + 14, p[1] - 9, p[2] - p[0] - 28, 18} : (box){p[0] - 9, p[1] + 14, 18, p[3] - p[1] - 28}; }
static int nearest(const table *t, int x, int y) { /* the line under his finger that is still free */
    int best = -1, p[4], x0, y0;
    const int s = step(t);
    float least = (float)s * .5f;
    dot_at(t, 0, 0, &x0, &y0);
    if (x < x0 - s / 2 || y < y0 - s / 2 || x > x0 + S.n * s + s / 2 || y > y0 + S.n * s + s / 2) return -1;
    for (int l = 0; l < lines(); l++) {
        if (S.now.line[l]) continue;
        ends(t, l, p);
        const float mx = (float)(p[0] + p[2]) / 2, my = (float)(p[1] + p[3]) / 2, d = fabsf((float)x - mx) + fabsf((float)y - my);
        if (d < least) least = d, best = l;
    }
    return best;
}
static void draw(table *t, paper *p) {
    char line[96];
    int best = 0, same = 0, x, y, p4[4];
    const int s = step(t), alone = S.against < TWO, wide = t->a->turned;
    for (int i = 1; i < S.people; i++) if (S.score[i] > S.score[best]) best = i;
    for (int i = 0; i < S.people; i++) same += S.score[i] == S.score[best];
    if (over()) snprintf(line, sizeof line, "%s", same > 1 ? "A draw" : alone ? best ? "The Kindle wins" : "You win!" : ""); else snprintf(line, sizeof line, "%s", alone ? S.next ? "The Kindle is thinking" : "Your turn" : "");
    if (!*line) snprintf(line, sizeof line, over() ? "%s: you win!" : "%s: your turn", TABLE_NAME[over() ? best : S.next]);
    table_says(t, p, line, 0);
    for (int i = 0; i < S.people; i++) { /* who has how many */
        char n[12];
        const box b = wide ? (box){940, 380 + i * 96, 60, 64} : (box){1016 - (S.people - i) * 124, 246, 52, 56};
        snprintf(n, sizeof n, "%d", S.score[i]), table_block(p, b, 8, i, 70 + (unsigned)i), kit_hand(p, n, (float)(b.x + b.w + 14), (float)(b.y + b.h) - 12, 36, KIT_LEFT);
        if (wide) kit_hand(p, alone ? i ? "The Kindle" : "You" : TABLE_NAME[i], (float)(b.x + b.w + 110), (float)(b.y + b.h) - 14, 30, KIT_LEFT);
    }
    dot_at(t, 0, 0, &x, &y), kit_bare(p, (box){x - 24, y - 24, S.n * s + 48, S.n * s + 48});
    for (int b = 0; b < S.n * S.n; b++) if (S.owner[b] >= 0) dot_at(t, b % S.n, b / S.n, &x, &y), table_block(p, (box){x + 13, y + 9, s - 20, s - 20}, s / 9, S.owner[b], 100 + (unsigned)b);
    kit_pen k = kit_take(p, 77);
    for (int l = 0; l < lines(); l++) if (S.now.line[l]) {
        ends(t, l, p4), k.seed = 200 + (unsigned)l;
        kit_lines(&k, KIT_P({(float)p4[0], (float)p4[1]}, {(float)p4[2], (float)p4[3]}), l == S.last ? 10 : 5, .8f, 1);
    }
    for (int j = 0; j <= S.n; j++) for (int i = 0; i <= S.n; i++) dot_at(t, i, j, &x, &y), kit_disc(&k, (float)x, (float)y, S.n > 6 ? 8 : 9, 1);
}
static box thing(table *t, int x, int y) { const int l = table_may(t) ? nearest(t, x, y) : -1; return l < 0 ? (box){0, 0, 0, 0} : line_box(t, l); }
static void tapped(table *t, int x, int y) { const int l = table_may(t) ? nearest(t, x, y) : -1; if (l >= 0) table_does(t, l); }
static void says(const int *opt, char out[96]) {
    static const char *const LINE[6] = {"It often gives a box away.", "It takes every box you leave it.", "It counts the boxes ahead, up to the last one.", "You take turns on this Kindle.", "You take turns on this Kindle.", "You take turns on this Kindle."};
    snprintf(out, 96, "%s", LINE[opt[AGAINST]]);
}
const play PLAY = {.title = "Dots and Boxes", .file = "boxes", .group = {{"Against", {"Easy", "Medium", "Hard", "2 players", "3 players", "4 players"}, 6, 1}, {"Board", {"4 x 4", "6 x 6", "8 x 8"}, 3, 1}},
    .says = says, .back = 1, .soon = 500, .start = start, .does = does, .over = over, .turn = turn, .thinks = thinks, .draw = draw, .thing = thing, .tapped = tapped};
#ifndef PLAY_TEST
int main(void) { return table_run(&PLAY); }
#else /* test/play_test.c */
int result(void) { return S.score[0] == S.score[1] ? 2 : S.score[1] > S.score[0]; }
int as_ours(int level) { static int kept; if (level >= 0) kept = S.against, S.against = level; else S.against = kept; return 0; }
#endif
