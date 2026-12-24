#include "talk.h"
#include <string.h>
enum { OUT = 23, PAD = 34, OVER = 13, UNDER = 17, TIP = 28 }; /* the bubble: v1.0. OUT: so far it reaches out of the text at the right */

static int wide(void *me, uint32_t letter) { (void)me; return text_letter(KIT_PLAIN, TALK_PX, letter); } /* one width for all, also for what is bold: so rows are found and laid the same way */
int talk_open(talk *k, int most) {
    k->runs = k->all = k->answer = 0;
    if (!text_open(&k->t, most, TEXT_SECRET)) return 0; /* nothing here can be undone */
    talk_shape(k, TALK_WIDE);
    return 1;
}
void talk_shape(talk *k, int w) { text_shape(&k->t, w, TALK_ROW, wide, 0); }
void talk_close(talk *k) { text_close(&k->t); }
void talk_clear(talk *k) { k->runs = k->all = k->answer = 0, text_set(&k->t, "", 0); }
int talk_rows(const talk *k) { return text_rows(&k->t); }

static int in_bubble(int look) { return look == TALK_QUOTE || look == TALK_ASKED; }
static int put(talk *k, const char *s, int n) { int at = k->t.len; return text_change(&k->t, 0, at, at, s, n); }
static int begins(talk *k, int look) { if (k->runs == TALK_RUNS) return 0; k->run[k->runs].from = k->t.len, k->run[k->runs++].look = look; return 1; }
/* An answer, line by line: a heading is a run of its own. */
static int says(talk *k, const char *s, int n) {
    for (const char *end = s + n, *next; s < end; s = next) {
        const char *stop = memchr(s, '\n', (size_t)(end - s));
        int mark = end - s > 2 && s[0] == '#' && s[1] == ' ', head = mark && k->runs < TALK_RUNS - TALK_TURNS;
        next = stop ? stop + 1 : end, s += mark ? 2 : 0;
        if (k->run[k->runs - 1].look != (head ? TALK_HEAD : TALK_SAYS)) begins(k, head ? TALK_HEAD : TALK_SAYS);
        if (next > s && !put(k, s, (int)(next - s))) return 0;
    }
    return 1;
}
int talk_add(talk *k, int look, const char *s, int n) {
    int near = k->runs && k->run[k->runs - 1].look == TALK_QUOTE && look == TALK_ASKED; /* in one bubble */
    if ((k->runs && !put(k, "\n\n", near ? 1 : 2)) || !begins(k, look)) return 0;
    k->answer = k->runs, k->all = k->t.len;
    return look == TALK_SAYS ? says(k, s, n) : !n || put(k, s, n);
}
int talk_answer(talk *k, const char *s, int n) {
    k->runs = k->answer;
    if (k->all < k->t.len) text_change(&k->t, 0, k->all, k->t.len, "", 0);
    return says(k, s, n);
}

/* ---- the look ---- */

static int run_of(const talk *k, int at) { int a = 0, b = k->runs; while (b - a > 1) { int m = (a + b) / 2; if (k->run[m].from <= at) a = m; else b = m; } return a; }
static int row_wide(const talk *k, int row) { int a, b, w; text_row(&k->t, row, &a, &b), w = text_line(0, &k->t, a, b, 0, 0, KIT_PLAIN, TALK_PX, 0); return w < k->t.width ? w : k->t.width; }
/* The bubble a row is in: its rows, and how wide its widest one is. 0: none. */
static int bubble(const talk *k, int row, int *first, int *last, int *w) {
    int a, b, r;
    if (!k->runs) return 0;
    text_row(&k->t, row, &a, &b), r = run_of(k, a);
    if (!in_bubble(k->run[r].look) || a == b) return 0;
    int from = r && k->run[r].look == TALK_ASKED && k->run[r - 1].look == TALK_QUOTE ? r - 1 : r, to = k->run[r].look == TALK_QUOTE && r + 1 < k->runs && k->run[r + 1].look == TALK_ASKED ? r + 1 : r;
    int end = to + 1 < k->runs ? k->run[to + 1].from - 2 : k->t.len;
    *first = text_row_of(&k->t, k->run[from].from), *last = text_row_of(&k->t, end), *w = 0;
    for (int i = *first; i <= *last && *w < k->t.width; i++) { int v = row_wide(k, i); if (v > *w) *w = v; }
    return row <= *last;
}
int talk_aside(const talk *k, int row) { int a, b, w; return row >= 0 && row < talk_rows(k) && bubble(k, row, &a, &b, &w) ? k->t.width + OUT - PAD - w : 0; }
static void bubble_draw(paper *p, float x, float y, float w, float h) {
    kit_pen pen = kit_take(p, 640 + (unsigned)w % 50);
    kit_shape(&pen, KIT_P({x, y + 2}, {x + w - 3, y}, {x + w, y + h - 4}, {x + w - 18, y + h - 3}, {x + w - 4, y + h + TIP}, {x + w - 58, y + h - 1}, {x + 2, y + h}), KIT.pen_hold, 0);
}
void talk_draw(talk *k, paper *p, int x, int top, int from, int to) {
    const kit_look *l = kit_now();
    int r = from / TALK_ROW - 1, all = talk_rows(k), done = -1; /* one before: a bubble reaches out of its rows */
    for (int i = r < 0 ? 0 : r; i < all && i <= to / TALK_ROW + 1; i++) {
        int a, b, first, last, w;
        if (i <= done || !bubble(k, i, &a, &b, &w)) continue;
        first = a, last = done = b;
        bubble_draw(p, x + k->t.width + OUT - 2 * PAD - w, top + first * TALK_ROW - OVER, w + 2 * PAD, (last - first + 1) * TALK_ROW + OVER + UNDER - 12);
    }
    for (int i = r < 0 ? 0 : r; i < all && i * TALK_ROW < to; i++) {
        int a, b, x0, x1, y = top + i * TALK_ROW, left = x + talk_aside(k, i);
        text_row(&k->t, i, &a, &b);
        if (text_row_mark(&k->t, i, &x0, &x1)) kit_mark(p, (box){left + x0, y + 1, x1 - x0, TALK_ROW - 6});
        if (!k->runs || a == b) continue;
        int look = k->run[run_of(k, a)].look, bold = look == TALK_HEAD;
        for (int twice = 0; twice <= bold; twice++) text_line(p, &k->t, a, b, left + twice, y + 6, KIT_PLAIN, TALK_PX, look == TALK_QUOTE || look == TALK_NOTE ? l->hint : l->text); /* bold: the same letters twice, so they are as wide as they were measured */
    }
}
