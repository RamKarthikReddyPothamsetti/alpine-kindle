/* paper.c: see paper.h */
#include "paper.h"
#include <string.h>

static int least(int a, int b) { return a < b ? a : b; }
static int most(int a, int b) { return a > b ? a : b; }
static int within(int v, int lo, int hi) { return most(lo, least(v, hi)); }
static slot *at(paper *p, int row) { slot *s = &p->s[row % STORE]; return s->row == row ? s : 0; }

void paper_new(paper *p, int w, int view, int rows, int place) {
    p->edition++, p->bytes = (w + 7) / 8, p->view = view, p->rows = rows, p->place = within(place, 0, most(0, rows - view)), p->want = p->want_to = 0, p->flies = p->flying = 0, p->down = 1;
    for (int i = 0; i < STORE; i++) p->s[i] = (slot){.row = -1};
}
void paper_length(paper *p, int rows) {
    for (int i = 0; i < STORE; i++) if (p->s[i].row >= rows) p->s[i].row = -1;
    p->rows = rows, p->place = within(p->place, 0, most(0, rows - p->view));
}
void paper_paint(paper *p, int row, const uint8_t *bits, int clean) {
    slot *s = &p->s[row % STORE];
    uint8_t *px = p->px[row % STORE];
    if (row < 0 || row >= p->rows) return;
    if (s->row == row && s->clean && !clean) return;             /* what was seen whole is better */
    if (s->row != row || memcmp(px, bits, (size_t)p->bytes)) memcpy(px, bits, (size_t)p->bytes), *s = (slot){.row = row};
    s->clean |= (uint8_t)clean;
}
void paper_dirty(paper *p, int from, int to) { for (int r = most(0, from); r < least(to, p->rows) && r < from + 2 * STORE; r++) { slot *s = at(p, r); if (s) s->clean = 0; } }
void paper_moved(paper *p, int from, int by) {
    static uint8_t px[STORE][ROW];
    static slot s[STORE];
    for (int i = 0; i < STORE; i++) s[i].row = -1;
    for (int i = 0; i < STORE; i++) {
        const int row = p->s[i].row, to = row >= from ? row + by : row;
        if (row < 0 || to < 0 || (row < from && row >= from + by)) continue;
        s[to % STORE] = p->s[i], s[to % STORE].row = to, s[to % STORE].flies = 0, s[to % STORE].has &= !p->s[i].flies, memcpy(px[to % STORE], p->px[i], ROW);
    }
    memcpy(p->s, s, sizeof s), memcpy(p->px, px, sizeof px), p->edition++, p->flies = p->flying = 0, p->rows += by, p->place = within(p->place >= from ? p->place + by : p->place, 0, most(0, p->rows - p->view));
}

/* The rows that he may need, the most urgent first: the n-th span of them. 0: there are no more. */
static int span(const paper *p, int n, int *a, int *b, int *way) {
    const int v = p->view, below = p->place + v, room = most(0, p->rows - below);
    int after = least((p->down ? AHEAD : BEHIND) * v, room), before = least((AHEAD + BEHIND) * v - after, p->place);
    after = least((AHEAD + BEHIND) * v - before, room), *way = 1;
    if (n == 0) *a = p->want, *b = p->want_to;
    else if (n == 1) *a = p->place, *b = least(below, p->rows);
    else if (n > 3) return 0;
    else if ((n == 2) == p->down) *a = below, *b = below + after;
    else *a = p->place - before, *b = p->place, *way = -1;
    return 1;
}
int paper_due(const paper *p) {
    int a, b, way;
    for (int n = 0; span(p, n, &a, &b, &way); n++)
        for (int r = way > 0 ? a : b - 1; r >= a && r < b; r += way) if (p->s[r % STORE].row != r || !p->s[r % STORE].clean) return r;
    return -1;
}

static int goes(const paper *p, int r) { const slot *s = &p->s[r % STORE]; return s->row == r && !s->has && !s->flies; }
int paper_next(paper *p, double now, uint8_t *raw, int *first, int *many) {
    int a, b, way;
    (void)now;
    if (p->flying >= UNDER_WAY || p->flies == FLIES) return 0;
    for (int n = 0; span(p, n, &a, &b, &way); n++)
        for (int r = way > 0 ? a : b - 1; r >= a && r < b; r += way) {
            if (!goes(p, r)) continue;
            int from = r, to = r + 1;
            for (int i = to; i < p->rows && i - from < PIECE && i - to < GAP && p->s[i % STORE].row == i; i++) if (goes(p, i)) to = i + 1; /* a pale ground that changes a little changes in every second row: what lies between goes along */
            while (from > 0 && to - from < PIECE && goes(p, from - 1)) from--;
            for (int i = from; i < to; i++) memcpy(raw + (i - from) * p->bytes, p->px[i % STORE], (size_t)p->bytes);
            *first = from, *many = to - from;
            return 1;
        }
    return 0;
}
void paper_sent(paper *p, double now, int first, int many, int size) {
    for (int r = first; r < first + many; r++) { slot *s = at(p, r); if (s) s->flies = 1; }
    p->fly[p->flies].number = ++p->number, p->fly[p->flies].first = first, p->fly[p->flies].many = many, p->fly[p->flies].size = size, p->fly[p->flies].at = now, p->flies++, p->flying += size;
}
/* A row that was painted anew meanwhile does not fly any more (paper_paint made its slot new), so what arrives is not what it is now. */
static void ends(paper *p, int n, int came) {
    for (int i = 0; i < n; i++) {
        for (int r = p->fly[i].first; r < p->fly[i].first + p->fly[i].many; r++) { slot *s = at(p, r); if (s && s->flies) s->flies = 0, s->has = (uint8_t)came; }
        p->flying -= p->fly[i].size;
    }
    memmove(p->fly, p->fly + n, (size_t)(p->flies - n) * sizeof *p->fly), p->flies -= n;
}
void paper_got(paper *p, uint32_t number) {
    int n = 0;
    while (n < p->flies && p->fly[n].number != number) n++;
    if (n == p->flies) return;
    ends(p, n, 0), ends(p, 1, 1);                                /* they come one after the other: what is open before it got lost */
}
void paper_wants(paper *p, double now, int from, int to) {
    int late = 0;
    while (late < p->flies && p->fly[late].at < now - LATE) late++;
    ends(p, late, 0);
    from = most(0, from), to = least(to, least(p->rows, from + STORE));
    for (int r = from; r < to; r++) { slot *s = at(p, r); if (s && !s->flies) s->has = 0; }
    p->want = from, p->want_to = most(from, to);
}
void paper_here(paper *p, uint32_t edition) {
    ends(p, p->flies, 0);
    if (edition != p->edition) for (int i = 0; i < STORE; i++) p->s[i].has = 0;
}
