/* A slow and simple model against text.c, then the rules one by one. */
#include "../text.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static long checks, failed;
static int ok_at(int good, int line, const char *what) {
    checks++;
    if (!good && ++failed < 30) printf("FAILED line %d: %s\n", line, what);
    return good;
}
#define OK(x) ok_at(!!(x), __LINE__, #x)
static uint32_t seed = 7;
static int rnd(int n) { seed ^= seed << 13, seed ^= seed >> 17, seed ^= seed << 5; return (int)(seed % (uint32_t)n); }

static int is_mark(uint32_t c) { return (c >= 0x300 && c < 0x370) || (c >= 0xC3E && c <= 0xC4D) || c == 0x200D || c == 0xFE0F; } /* those in the pieces below */
static int width(void *me, uint32_t c) { (void)me; return is_mark(c) ? 0 : c == 'i' || c == 'l' ? 5 : c == 'm' ? 17 : c == ' ' ? 6 : c == '\t' ? 24 : c == 0xFFFD ? 13 : c > 0x2000 ? 19 : 10; }

/* ---- the model: one flat string, all letters and all rows made anew each time ---- */
enum { M = 6000 };
typedef struct { char s[M]; int n, at[M + 1], w[M + 1], letters; uint32_t c[M + 1]; int row[M + 2], rows; } model;
static int m_sign(const char *s, int n, uint32_t *c) {
    static const struct { unsigned char lo, hi; int k; uint32_t min, max; } f[] = {{0, 0x7F, 1, 0, 0x7F}, {0xC0, 0xDF, 2, 0x80, 0x7FF}, {0xE0, 0xEF, 3, 0x800, 0xFFFF}, {0xF0, 0xF7, 4, 0x10000, 0x10FFFF}};
    unsigned char b = (unsigned char)s[0];
    *c = 0xFFFD;
    for (int i = 0; i < 4; i++) if (b >= f[i].lo && b <= f[i].hi) {
        uint32_t v = b - f[i].lo;
        if (f[i].k > n) return 1;
        for (int j = 1; j < f[i].k; j++) { if ((unsigned char)s[j] >> 6 != 2) return 1; v = v * 64 + (unsigned char)s[j] % 64; }
        if (v < f[i].min || v > f[i].max || (v >> 11) == 27) return 1;
        *c = v;
        return f[i].k;
    }
    return 1;
}
static void m_make(model *m, int wide) {
    uint32_t before = '\n', c;
    m->letters = 0;
    for (int i = 0, k; i < m->n; i += k, before = c) {
        k = m_sign(m->s + i, m->n - i, &c);
        if ((before == '\r' && c == '\n') || (i && before != '\n' && (is_mark(c) || (before == 0x200D && c > 0x300 && c != 0xFFFD)))) { if (c == '\n') m->c[m->letters - 1] = c; else m->w[m->letters - 1] += width(0, c); continue; }
        m->at[m->letters] = i, m->c[m->letters] = c, m->w[m->letters++] = c == '\n' || c == '\r' ? 0 : width(0, c);
    }
    m->at[m->letters] = m->n;
    /* words: letters and the blanks behind them; a word goes to a new row when its letters do not fit any more */
    m->rows = 0, m->row[m->rows++] = 0;
    int x = 0, begun = 0;
    for (int i = 0; i < m->letters;) {
        if (m->c[i] == '\n') { m->row[m->rows++] = m->at[++i], x = begun = 0; continue; }
        int e = i, w = 0;
        while (e < m->letters && m->c[e] != ' ' && m->c[e] != '\t' && m->c[e] != '\n') w += m->w[e++];
        if (begun && x + w > wide) m->row[m->rows++] = m->at[i], x = 0, begun = 0;
        for (; i < e; i++) { if (begun && x + m->w[i] > wide) m->row[m->rows++] = m->at[i], x = 0; x += m->w[i], begun = 1; }
        for (; i < m->letters && (m->c[i] == ' ' || m->c[i] == '\t'); i++) x += m->w[i], begun = 1;
    }
}
static int m_index(const model *m, int at) { int i = 0; while (i < m->letters && m->at[i + 1] <= at) i++; return i; } /* the letter that byte is in */
static int m_row(const model *m, int at) { int r = 0; while (r + 1 < m->rows && m->row[r + 1] <= at) r++; return r; }

static const char *const some[] = {"a", "b", "i", "m", "e", " ", " ", "  ", "\n", "\t", "the ", "word", " and", "\xC3\xA9", "e\xCC\x81", "\xCC\x81", "\xE0\xB0\x95\xE0\xB0\xBE", "\xE0\xB0\xBF", "\xF0\x9F\x98\x80", "\xE2\x80\x8D",
    "\xE2\x82\xAC", "\r\n", "\r", "\xC3", "\xA9", "\xE2\x82", "\xF0\x9F", "\x80", "\xED\xA0\x80", "\xC0\xAF", "\xFF", "llllllllllllllllllllllllllllllllllllllllllllllll", "mmm", "\n\n", "I said: well, no.", "\xEF\xB8\x8F", "x y z"};
static int piece(char *s) {
    int n = 0;
    for (int k = 1 + rnd(3); k--;) { const char *p = some[rnd((int)(sizeof some / sizeof *some))]; strcpy(s + n, p), n += (int)strlen(p); }
    return n;
}

static model m, old;
static int same_text(const text *t, const model *q) {
    const char *p[2];
    int n[2];
    text_parts(t, p, n);
    return t->len == q->n && n[0] + n[1] == q->n && !memcmp(p[0], q->s, (size_t)n[0]) && !memcmp(p[1], q->s + n[0], (size_t)n[1]);
}
static void m_change(int a, int b, const char *s, int n) {
    memmove(m.s + a + n, m.s + b, (size_t)(m.n - b)), memcpy(m.s + a, s, (size_t)n), m.n += n - (b - a);
}
enum { WIDE = 100, HIGH = 20 };
static void compare(text *t, int full, long *extra) {
    int from, to, shift;
    m_make(&m, WIDE);
    if (!OK(same_text(t, &m)) || !OK(text_rows(t) == m.rows)) return;
    int any = text_news(t, &from, &to, &shift), good = 1, a, b;
    OK(shift == m.rows - old.rows);
    OK(any || old.n == m.n);
    for (int r = 0; r < m.rows; r++) {
        int e = r + 1 < m.rows ? m.row[r + 1] : m.n, q = r < to || !any ? r : r - shift, e0;
        text_row(t, r, &a, &b);
        good &= a == m.row[r] && b <= e && e - b <= 2 && (e == b || m.s[b] == '\n' || m.s[b] == '\r') && (b == a || m.s[b - 1] != '\n');
        if (any && r >= from && r < to) continue;
        if (q < 0 || q >= old.rows) { good = 0; continue; }
        e0 = q + 1 < old.rows ? old.row[q + 1] : old.n;
        good &= e - m.row[r] == e0 - old.row[q] && !memcmp(m.s + m.row[r], old.s + old.row[q], (size_t)(e - m.row[r]));
    }
    OK(good);
    if (any) *extra += to - from;
    OK(m.at[m_index(&m, t->cur)] == t->cur);
    if (full) { /* every letter: its place, both ways; every edge */
        int x, y, p = 0;
        good = 1;
        for (int i = 0; i <= m.letters; i++) {
            int r = m_row(&m, m.at[i]), want = 0;
            for (int j = m_index(&m, m.row[r]); j < i; j++) want += m.w[j];
            text_spot(t, m.at[i], &x, &y);
            good &= x == (want > WIDE ? WIDE : want) && y == r * HIGH;
            if (want < WIDE && i < m.letters && m.w[i] > 0 && m.c[i] != '\n') good &= text_at(t, x, y + rnd(HIGH)) == m.at[i];
            good &= text_prev(t, m.at[i]) == m.at[i ? i - 1 : 0] && text_next(t, m.at[i]) == m.at[i < m.letters ? i + 1 : i];
        }
        OK(good);
        good = 1;
        for (int i = 0; i < 20; i++) { /* anywhere: a place of that row, and none of it is nearer */
            int X = rnd(WIDE + 40) - 20, r = rnd(m.rows), best = 1 << 30, wx = 0, end = r + 1 < m.rows ? m_index(&m, m.row[r + 1]) - 1 : m.letters;
            p = text_at(t, X, r * HIGH);
            for (int j = m_index(&m, m.row[r]); j <= end; wx += m.w[j], j++) if (abs(wx - X) < best) best = abs(wx - X);
            wx = 0;
            for (int j = m_index(&m, m.row[r]); m.at[j] < p; j++) wx += m.w[j];
            good &= m_row(&m, p) == r && abs(wx - X) == best;
        }
        OK(good);
    }
}
/* All states the text had, to see that undo only ever shows those. */
static uint32_t sum(const char *s, int n) { uint32_t h = 5; while (n--) h = h * 33 + (unsigned char)*s++; return h; }
static void take_over(const text *t) { const char *p[2]; int n[2]; text_parts(t, p, n), memcpy(m.s, p[0], (size_t)n[0]), memcpy(m.s + n[0], p[1], (size_t)n[1]), m.n = t->len; }

static void random_edits(int rounds) {
    static text t;
    static uint32_t states[100001];
    int many = 0;
    long extra = 0;
    char s[600];
    double now = 0;
    OK(text_open(&t, 5000, 0));
    text_shape(&t, WIDE, HIGH, width, 0);
    m.n = 0, m_make(&m, WIDE);
    states[many++] = sum(m.s, 0);
    for (int i = 0; i < rounds && failed < 20; i++) {
        int what = rnd(20), n, a, b, done;
        now += rnd(10) ? rnd(300) : 3000;
        if (i % 1000 == 0) { m.n = 0; n = rnd(3) ? piece(s) : 0; text_set(&t, s, n), m_change(0, 0, s, n), many = 0, states[many++] = sum(m.s, m.n), m_make(&m, WIDE); text_news(&t, &a, &b, &done); }
        old = m;
        if (rnd(3) == 0) { text_place(&t, rnd(t.len + 2)); OK(t.cur <= m.n && m.at[m_index(&m, t.cur)] == t.cur); }
        else text_unmark(&t);
        a = t.cur;
        if (what < 8) { n = piece(s), done = text_put(&t, now, s, n); OK(done == (m.n + n <= 5000)); if (done) m_change(a, a, s, n); }
        else if (what < 12) { n = 1 + rnd(3), b = m_index(&m, a), b = m.at[b > n ? b - n : 0], done = text_back(&t, now, n); OK(done == (b < a)); m_change(b, a, "", 0); }
        else if (what < 14) { a = m.at[rnd(m.letters + 1)], b = m.at[rnd(m.letters + 1)]; if (a > b) n = a, a = b, b = n; if (b - a > 200) b = m.at[m_index(&m, a + 200)]; n = piece(s), done = text_change(&t, now, a, b, s, n); if (done) m_change(a, b, s, n); }
        else if (what < 15) { n = 1 + rnd(4), b = m_index(&m, a), b = m.at[b > n ? b - n : 0], done = piece(s); if (text_swap(&t, now, n, s, done)) m_change(b, a, s, done); }
        else if (what < 18) {
            static model before;
            before = m;
            if (text_undo(&t)) {
                take_over(&t);
                uint32_t h = sum(m.s, m.n);
                int found = 0;
                for (int k = many; k-- && !found;) found = states[k] == h;
                OK(found);
                compare(&t, 0, &extra), old = m;
                if (rnd(2)) { OK(text_redo(&t)); m = before; }
            } else OK(t.at == t.first);
        } else if (what < 19) { /* marking: only the marked rows are news */
            text_hold(&t, rnd(WIDE), rnd(m.rows) * HIGH);
            for (int k = 0; k < 5; k++) text_slide(&t, rnd(WIDE), rnd(m.rows) * HIGH);
            text_lift(&t);
            a = t.mark_a, b = t.mark_b;
            if (rnd(2) && b > a) { n = piece(s); if (text_put(&t, now, s, n)) m_change(a, b, s, n); }
        } else {
            int k = rnd(3);
            text_join(&t, 1);
            for (int j = 0; j < 3; j++) { if (k == 0) n = piece(s), a = t.cur, done = text_put(&t, now, s, n), n = done ? n : 0, m_change(a, a, s, n); else text_back(&t, now, 1), take_over(&t); }
            text_join(&t, 0);
        }
        states[many++] = sum(m.s, m.n);
        compare(&t, i % 16 == 0, &extra);
    }
    /* all the way back and forth */
    static model end;
    end = m;
    int steps = 0;
    while (text_undo(&t)) steps++;
    for (int k = steps; k--;) OK(text_redo(&t));
    OK(!text_redo(&t));
    OK(same_text(&t, &end));
    printf("%d random edits; %.2f rows to draw anew for each\n", rounds, (double)extra / rounds);
    OK(extra < 3L * rounds);
    text_close(&t);
}

static int is(const text *t, const char *s) { const char *p[2]; int n[2], k = (int)strlen(s); text_parts(t, p, n); return t->len == k && !memcmp(p[0], s, (size_t)n[0]) && !memcmp(p[1], s + n[0], (size_t)n[1]); }
static void type(text *t, double *now, const char *s) { for (; *s; s++) text_put(t, *now += 100, s, 1); }
static void open_with(text *t, const char *s, int wide) { OK(text_open(t, 1000, 0)); text_shape(t, wide, HIGH, width, 0), text_set(t, s, (int)strlen(s)); }

static void undo_steps(void) {
    text t;
    double now = 0;
    char s[32];
    OK(text_open(&t, 20000, 0));
    type(&t, &now, "one two\nthree");
    text_undo(&t), OK(is(&t, "one two\n")), text_undo(&t), OK(is(&t, "one ")), text_undo(&t), OK(is(&t, "") && t.cur == 0), OK(!text_undo(&t));
    text_redo(&t), OK(is(&t, "one ") && t.cur == 4), text_redo(&t), text_redo(&t), OK(is(&t, "one two\nthree") && t.cur == 13);
    for (int i = 0; i < 9; i++) text_back(&t, now += 80, 1);
    OK(is(&t, "one ")), text_undo(&t), OK(is(&t, "one two\nthree") && t.cur == 13); /* a run of Backspaces is one step */
    text_put(&t, now += 100, " pasted words here", 18), type(&t, &now, "!"), text_undo(&t), OK(is(&t, "one two\nthree pasted words here")), text_undo(&t), OK(is(&t, "one two\nthree"));
    type(&t, &now, "ab"), now += 2000, type(&t, &now, "cd"), text_undo(&t), OK(is(&t, "one two\nthreeab")), text_undo(&t); /* a pause */
    type(&t, &now, "ab"), text_go(&t, TEXT_LEFT), text_go(&t, TEXT_RIGHT), type(&t, &now, "c"), text_undo(&t), OK(is(&t, "one two\nthreeab")), text_undo(&t); /* he moved */
    type(&t, &now, "teh"), text_swap(&t, now, 3, "the", 3), OK(is(&t, "one two\nthreethe")), type(&t, &now, " "), text_undo(&t), text_undo(&t), OK(is(&t, "one two\nthreeteh")), text_undo(&t);
    text_all(&t), type(&t, &now, "new"), OK(is(&t, "new")), text_undo(&t), OK(is(&t, "one two\nthree")); /* over a mark: letters and what they replaced are one step */
    text_redo(&t), OK(is(&t, "new")), type(&t, &now, "x"), OK(!text_redo(&t));
    text_join(&t, 1), text_put(&t, now, "aaaaaa ", 7), text_put(&t, now += 5000, "bbbbbb\n", 7), text_back(&t, now, 1), text_put(&t, now, "cc", 2), text_join(&t, 0);
    OK(is(&t, "newxaaaaaa bbbbbbcc")), text_undo(&t), OK(is(&t, "newx")), text_redo(&t), OK(is(&t, "newxaaaaaa bbbbbbcc"));
    text_wipe(&t, now, TEXT_WORD_LEFT), OK(is(&t, "newxaaaaaa ")), text_wipe(&t, now, TEXT_ROW_START), OK(is(&t, "")), text_undo(&t), text_undo(&t), OK(is(&t, "newxaaaaaa bbbbbbcc"));
    text_set(&t, "", 0);
    for (int i = 0; i < 400; i++) snprintf(s, sizeof s, "word%d ", i), type(&t, &now, s);
    int n = 0;
    while (text_undo(&t)) n++;
    OK(n == 400 && is(&t, ""));
    for (int i = 0; i < 3000; i++) text_put(&t, now += 2000, "z", 1); /* more steps than are kept: the oldest go */
    for (n = 0; text_undo(&t);) n++;
    OK(n == TEXT_STEPS && t.len == 3000 - TEXT_STEPS);
    /* large pastes: 100 steps at least when they fit, and never a half one */
    static char big[20000];
    memset(big, 'q', sizeof big);
    text_set(&t, "", 0);
    for (int i = 0; i < 40; i++) { OK(text_put(&t, now, big, 20000)); text_all(&t), OK(text_back(&t, now, 1)); }
    for (n = 0; text_undo(&t);) n++, OK(t.len == 0 || t.len == 20000);
    OK(n >= 4);
    text_join(&t, 1);
    text_all(&t), text_back(&t, now, 1);
    for (int i = 0; i < 40; i++) text_put(&t, now, big, 20000), text_back(&t, now, 20000);
    text_put(&t, now, "end", 3), text_join(&t, 0), OK(!text_undo(&t) && is(&t, "end")); /* larger than all that is kept: not at all */
    type(&t, &now, "a"), text_undo(&t), OK(is(&t, "end"));
    OK(!text_put(&t, now, big, 19998) && is(&t, "end")), OK(text_put(&t, now, big, 19997) && t.len == 20000);
    text_close(&t);
}

static void cursor(void) {
    text t;
    open_with(&t, "abcdefgh\nxy\nabcdefgh", 0);
    text_place(&t, 6), text_go(&t, TEXT_DOWN), OK(t.cur == 11), text_go(&t, TEXT_DOWN), OK(t.cur == 18); /* keeps its column over a short row */
    text_go(&t, TEXT_DOWN), OK(t.cur == 20), text_go(&t, TEXT_UP), OK(t.cur == 11), text_go(&t, TEXT_ROW_START), OK(t.cur == 9), text_go(&t, TEXT_UP), OK(t.cur == 0);
    text_place(&t, 3), text_go(&t, TEXT_UP), OK(t.cur == 0);
    text_place(&t, 6), text_step(&t, 0, 5), OK(t.cur == 18), text_step(&t, -100, 0), OK(t.cur == 0), text_step(&t, 9, 0), OK(t.cur == 9), text_step(&t, 1, -1), OK(t.cur == 1), text_step(&t, 0, -3), OK(t.cur == 1);
    text_close(&t);
    open_with(&t, "It's \"fine\", na\xC3\xAFve_1 (ok)", 0);
    static const int stops[] = {4, 10, 21, 25};
    text_go(&t, TEXT_START);
    for (int i = 0; i < 4; i++) text_go(&t, TEXT_WORD_RIGHT), OK(t.cur == stops[i]);
    static const int back[] = {23, 13, 6, 0};
    for (int i = 0; i < 4; i++) text_go(&t, TEXT_WORD_LEFT), OK(t.cur == back[i]);
    text_close(&t);
    /* a row that goes on: its end is before the blank, or before its last letter when a word is cut */
    open_with(&t, "aaaa bbbb cccc", 100);
    OK(text_rows(&t) == 2), text_place(&t, 0), text_go(&t, TEXT_ROW_END), OK(t.cur == 9), text_go(&t, TEXT_ROW_END), OK(t.cur == 9);
    text_close(&t);
    open_with(&t, "aaaaaaaaaaaaaaaaaaaaaaaaa", 100);
    OK(text_rows(&t) == 3), text_place(&t, 0), text_go(&t, TEXT_ROW_END), OK(t.cur == 9);
    OK(text_at(&t, 5000, 0) == 9 && text_at(&t, 5000, HIGH) == 19 && text_at(&t, 5000, 5000) == 25 && text_at(&t, -5, -5) == 0);
    text_close(&t);
}

static void marking(void) {
    text t;
    int x0, x1, a, b, s;
    /*              0    5    10     17   22 */
    open_with(&t, "aaaa bbbb (cc,,) dddd eeee", 100); /* rows: "aaaa bbbb ", "(cc,,) ", "dddd eeee" */
    OK(text_rows(&t) == 3), text_news(&t, &a, &b, &s);
    OK(!text_slide(&t, 20, 5) && !text_lift(&t));
    OK(text_hold(&t, 20, HIGH + 5) && t.mark_a == 10 && t.mark_b == 16); /* the word with its signs, as in Books */
    OK(text_news(&t, &a, &b, &s) && a == 1 && b == 2 && s == 0);
    OK(text_slide(&t, 70, 2 * HIGH + 5) && t.mark_a == 10 && t.mark_b == 26);
    OK(text_news(&t, &a, &b, &s) && a == 1 && b == 3); /* the row where it ends now, and that of before */
    OK(text_slide(&t, 10, 2 * HIGH + 5) && t.mark_a == 10 && t.mark_b == 21), OK(!text_slide(&t, 12, 2 * HIGH + 6));
    OK(text_slide(&t, 60, 5) && t.mark_a == 5 && t.mark_b == 16); /* the other way: the first word stays marked */
    OK(!text_slide(&t, 60, -500) && t.mark_a == 5), OK(!text_slide(&t, 400, 2 * HIGH + 5)); /* far from every word: as it was */
    OK(text_row_mark(&t, 0, &x0, &x1) && x0 == 46 && x1 == 92 && text_row_mark(&t, 1, &x0, &x1) && x0 == 0 && x1 == 60 && !text_row_mark(&t, 2, &x0, &x1));
    OK(text_lift(&t) && !text_slide(&t, 10, 5) && t.mark_a == 5 && t.mark_b == 16 && t.cur == 16);
    text_go(&t, TEXT_LEFT), OK(t.cur == 5 && t.mark_a == t.mark_b);
    text_all(&t), OK(t.mark_a == 0 && t.mark_b == 26), text_unmark(&t), OK(t.mark_a == t.mark_b);
    text_hold(&t, 20, 5), text_put(&t, 0, "x", 1), OK(!text_slide(&t, 60, 5) && is(&t, "x bbbb (cc,,) dddd eeee"));
    text_close(&t);
    open_with(&t, "hi aaaaaaaaaaaaaaaaaaaaaaaaa yo", 100); /* a word over several rows is one */
    OK(text_hold(&t, 50, 2 * HIGH + 5) && t.mark_a == 3 && t.mark_b == 28);
    text_close(&t);
    open_with(&t, "", 100), OK(!text_hold(&t, 5, 5)), text_all(&t), OK(t.mark_a == t.mark_b && !text_back(&t, 0, 1)), OK(text_rows(&t) == 1), text_close(&t);
}

static void rows(void) {
    text t;
    int a, b, s;
    open_with(&t, "i aaaaaaaalmaaa", 100); /* "i " + 85 dots, then 17: the letter that did not fit in row 0 begins row 2 */
    OK(text_rows(&t) == 3), text_news(&t, &a, &b, &s);
    text_place(&t, 11), text_put(&t, 0, " ", 1), OK(text_rows(&t) == 2 && text_row_of(&t, 10) == 0 && text_news(&t, &a, &b, &s) && a == 0 && b == 1 && s == -1);
    text_close(&t);
    open_with(&t, "aa\nbb\ncc\ndd", 100), text_news(&t, &a, &b, &s);
    text_place(&t, 4), text_put(&t, 0, "x", 1), OK(text_news(&t, &a, &b, &s) && a == 1 && b == 2 && s == 0), OK(!text_news(&t, &a, &b, &s));
    text_put(&t, 0, "\n", 1), OK(text_news(&t, &a, &b, &s) && a == 1 && b == 3 && s == 1);
    text_back(&t, 0, 1), text_place(&t, t.len), text_put(&t, 0, "e", 1), OK(text_news(&t, &a, &b, &s) && a == 1 && b == 4 && s == -1);
    text_shape(&t, 0, HIGH, width, 0), OK(text_news(&t, &a, &b, &s) && a == 0 && b == 4);
    text_close(&t);
}

static void keyboard(void) { /* the keys of a real keyboard, on two rows */
    static const struct { const char *key; int cur; const char *is; } k[] = { /* every time from "one two\nthree four five", the cursor behind "thr" */
        {"Left", 10, 0}, {"Right", 12, 0}, {"Alt+Left", 8, 0}, {"Alt+b", 8, 0}, {"Alt+Right", 13, 0}, {"Cmd+Left", 8, 0}, {"Cmd+Right", 23, 0}, {"Up", 3, 0}, {"Down", 23, 0}, {"Cmd+Up", 0, 0}, {"Cmd+Down", 23, 0}, {"Alt+Up", 8, 0},
        {"Home", 8, 0}, {"End", 23, 0}, {"Ctrl+Home", 0, 0}, {"Cmd+End", 23, 0}, {"Ctrl+a", 8, 0}, {"Ctrl+e", 23, 0}, {"Ctrl+p", 3, 0}, {"Shift+Left", 10, 0}, {"Alt+Shift+Left", 8, 0}, {"Shift+Cmd+Right", 23, 0},
        {"Backspace", 10, "one two\nthee four five"}, {"Shift+Backspace", 10, "one two\nthee four five"}, {"Ctrl+h", 10, "one two\nthee four five"}, {"Delete", 11, "one two\nthre four five"}, {"Ctrl+d", 11, "one two\nthre four five"},
        {"Alt+Backspace", 8, "one two\nee four five"}, {"Ctrl+w", 8, "one two\nee four five"}, {"Alt+Delete", 11, "one two\nthr four five"}, {"Alt+d", 11, "one two\nthr four five"}, {"Cmd+Backspace", 8, "one two\nee four five"},
        {"Ctrl+u", 8, "one two\nee four five"}, {"Cmd+Delete", 11, "one two\nthr"}, {"Ctrl+k", 11, "one two\nthr"}};
    static const char *const others[] = {"Tab", "Esc", "Enter", "PageUp", "F5", "Cmd+c", "Cmd+v", "Cmd+x", "Ctrl+c", "Alt+x", "Cmd+b", "a", "", "Cmd+", "Ctrl+Left", "Ctrl+Alt+Left", "z", "Ctrl+z"};
    text t;
    for (size_t i = 0; i < sizeof k / sizeof *k; i++) {
        open_with(&t, "one two\nthree four five", 0), text_place(&t, 11);
        if (!OK(text_key(&t, 0, k[i].key) && t.cur == k[i].cur && is(&t, k[i].is ? k[i].is : "one two\nthree four five"))) printf("  %s: %d\n", k[i].key, t.cur);
        if (k[i].is) OK(text_key(&t, 0, "Cmd+z") && is(&t, "one two\nthree four five")), OK(text_key(&t, 0, i % 2 ? "Cmd+Shift+z" : "Shift+Cmd+z") && is(&t, k[i].is));
        text_close(&t);
    }
    open_with(&t, "one two", 0), OK(text_key(&t, 0, "Cmd+a") && t.mark_a == 0 && t.mark_b == 7), OK(text_key(&t, 0, "Alt+Backspace") && t.len == 0); /* what is marked goes as a whole */
    text_put(&t, 0, "abc", 3);
    for (size_t i = 0; i < sizeof others / sizeof *others; i++) OK(!text_key(&t, 0, others[i]) && t.cur == 3 && is(&t, "abc"));
    text_close(&t);
}
static void kinds(void) {
    text t;
    text_clip c;
    OK(clip_open(&c, 100));
    OK(text_open(&t, 50, TEXT_ONE_LINE)), text_put(&t, 0, "a\nb\r\nc\td", 8), OK(is(&t, "a b  c d") && text_rows(&t) == 1), text_undo(&t), text_redo(&t), OK(is(&t, "a b  c d")), text_close(&t);
    OK(text_open(&t, 50, TEXT_SECRET)), text_put(&t, 0, "secret", 6), OK(!text_undo(&t)), text_all(&t), OK(!clip_mark(&c, &t, "", "", "", 0) && c.n == 0), text_close(&t);
    OK(text_open(&t, 50, 0)), text_put(&t, 0, "abc def", 7), t.frozen = 1;
    OK(!text_put(&t, 0, "x", 1) && !text_back(&t, 0, 1) && !text_undo(&t) && !text_change(&t, 0, 0, 1, "", 0) && is(&t, "abc def") && text_hold(&t, 1, 0) && clip_mark(&c, &t, "", "", "", 0) && !strcmp(c.text, "abc"));
    text_close(&t);
    OK(!text_open(&t, TEXT_MOST + 1, 0) && !text_open(&t, 0, 0));
    char s[8], b[8], a[8];
    open_with(&t, "\xC3\xA9\xC3\xA9\xC3\xA9", 0);
    OK(text_read(&t, 0, 6, s, 4) == 2 && !strcmp(s, "\xC3\xA9") && text_read(&t, 1, 6, s, 8) == 4 && text_read(&t, 5, 2, s, 8) == 0);
    text_place(&t, 3), OK(t.cur == 2), text_near(&t, b, a, 8), OK(!strcmp(b, "\xC3\xA9") && !strcmp(a, "\xC3\xA9\xC3\xA9"));
    text_close(&t), clip_close(&c);
}

static void clipboard(void) {
    static char s[60000], out[80000], again[80000];
    text t;
    text_clip c, d;
    int n = 0, k;
    OK(clip_open(&c, 50000) && clip_open(&d, 50000) && text_open(&t, 60000, 0));
    for (int i = 0; i < 6000; i++) n += snprintf(s + n, sizeof s - (size_t)n, "w%d ", i);
    text_set(&t, s, n), text_place(&t, 5), text_put(&t, 0, "x", 1); /* the gap is at the front */
    const char *p = strstr(s, "w3000");
    k = (int)(p - s) + 1, t.mark_a = k, t.mark_b = k + 11;
    OK(clip_mark(&c, &t, "Notes", "A\ntitle", "https://example.org/a", 1766400000));
    OK(!strcmp(c.text, "w3000 w3001") && c.n == 11 && !strcmp(c.title, "A title"));
    OK(c.before_n <= 1000 && c.before_n > 980 && c.after_n <= 1000 && c.after_n > 980 && c.before[0] == 'w' && !strncmp(c.after, " w3002", 6));
    OK(!strcmp(c.before + c.before_n - 6, "w2999 ") && c.after[c.after_n - 1] != ' ' && s[(int)(strstr(s, " w3002") - s) + c.after_n] == ' '); /* whole words at both ends */
    t.mark_a = 0, t.mark_b = 5, OK(clip_mark(&c, &t, "", "", "", 0) && c.before_n == 0 && c.after_n > 1980 && c.after_n <= 2000);
    t.mark_a = 0, t.mark_b = t.len, OK(clip_mark(&c, &t, "", "", "", 0) && c.after_n == 0 && c.n == t.len);
    /* broken bytes, control letters, line ends */
    OK(clip_set(&c, "Books", "T\xC3", "page 3", 5, "a\r\nb\rc\x01\xFF\x00z", 10, "\xE0\xB0\x95\xE0\xB0\xBE b\xA9", 9, 0, 0));
    OK(c.n == 11 && !memcmp(c.text, "a\nb\nc \xEF\xBF\xBD z", 11) && !strcmp(c.title, "T\xEF\xBF\xBD") && !strcmp(c.before, "\xE0\xB0\x95\xE0\xB0\xBE b\xEF\xBF\xBD"));
    n = clip_write(&c, out, sizeof out), OK(n < (int)sizeof out && !strncmp(out, "kind clip\napp Books\ntitle T", 26)), OK(clip_write(&c, again, n - 1) == n);
    OK(clip_read(&d, out, n) && d.n == c.n && !memcmp(d.text, c.text, (size_t)c.n) && !strcmp(d.before, c.before) && d.after_n == 0 && !strcmp(d.from, "page 3") && d.time == 5 && clip_write(&d, again, sizeof again) == n && !memcmp(again, out, (size_t)n));
    for (int i = 0; i < n; i++) OK(!clip_read(&d, out, i)); /* cut anywhere: refused, and the old one stays */
    OK(d.n == c.n && !strcmp(d.text, c.text));
    for (int i = 0; i < 20000; i++) { memcpy(again, out, (size_t)n); for (int j = 0; j < 3; j++) again[rnd(n)] = (char)rnd(256); if (clip_read(&d, again, n)) OK(d.n > 0 && d.n <= 50000 && d.before_n <= CLIP_SIDE); }
    static const char more[] = "kind clip\nfuture yes\ntext 2\n\nhi\n\n\n", huge[] = "kind clip\ntext 999999999999999\n\nhi\n\n\n";
    OK(clip_read(&d, more, sizeof more - 1) && !strcmp(d.text, "hi")), OK(!clip_read(&d, huge, sizeof huge - 1));
    memset(s, 'x', 50001), OK(!clip_set(&c, "", "", "", 0, s, 50001, 0, 0, 0, 0) && c.n == 11), OK(clip_set(&c, "", "", "", 0, s, 50000, s, 9000, s, 9000) && c.before_n == 1000 && c.after_n == 1000);
    OK(!clip_set(&c, "", "", "", 0, "", 0, 0, 0, 0, 0));
    text_close(&t), clip_close(&c), clip_close(&d);
}

static void large(void) { /* 1 MB: one word, only line ends, only accents, blanks */
    static char s[TEXT_MOST];
    static const char fill[] = {'x', '\n', ' '};
    static text t;
    OK(text_open(&t, TEXT_MOST, 0));
    text_shape(&t, 1000, 50, width, 0);
    for (int i = 0; i < 3; i++) {
        memset(s, fill[i], sizeof s), OK(text_set(&t, s, TEXT_MOST));
        OK(text_rows(&t) == (i == 0 ? (TEXT_MOST + 99) / 100 : i == 1 ? TEXT_MOST + 1 : 1));
        text_place(&t, TEXT_MOST / 2), OK(!text_put(&t, 0, "a", 1)), OK(text_back(&t, 0, 1)), OK(text_put(&t, 0, "\n", 1)), OK(text_undo(&t) && text_undo(&t) && t.len == TEXT_MOST);
        text_all(&t), OK(text_back(&t, 0, 1) && t.len == 0 && text_rows(&t) == 1), OK(text_undo(&t) && t.len == TEXT_MOST);
    }
    for (int i = 0; i + 1 < TEXT_MOST; i += 2) s[i] = '\xCC', s[i + 1] = '\x81';
    text_set(&t, s, TEXT_MOST), OK(text_rows(&t) == 1), text_go(&t, TEXT_LEFT), OK(t.cur == 0);
    text_close(&t);
}

int main(int argc, char **argv) {
    undo_steps(), rows(), cursor(), marking(), keyboard(), kinds(), clipboard(), large();
    random_edits(argc > 2 ? atoi(argv[2]) : 100000);
    printf("%ld checks, %ld failed\n", checks, failed);
    return failed != 0;
}
