#define _POSIX_C_SOURCE 200809L
#include "text.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { NEWLINE = '\n', BROKEN = 0xFFFD, SPARE = 1024, PAUSE = 1500 }; /* PAUSE: after so long typing begins a new undo step (his Notes, 21 Dec) */

static int least(int a, int b) { return a < b ? a : b; }
static int most_of(int a, int b) { return a > b ? a : b; }

/* ---- letters ---------------------------------------------------------------------------------------------------------- */

static inline unsigned char byte(const text *t, int i) { return (unsigned char)t->b[i < t->gap ? i : i + t->room - t->len]; }

/* One letter of UTF-8 out of the first n of p. Gives its bytes; a broken one is one byte. */
static int decode(const unsigned char *p, int n, uint32_t *c) {
    int k = p[0] < 0x80 ? 1 : p[0] >= 0xC2 && p[0] <= 0xDF ? 2 : (p[0] & 0xF0) == 0xE0 ? 3 : p[0] >= 0xF0 && p[0] <= 0xF4 ? 4 : 0;
    *c = k == 1 ? p[0] : BROKEN;
    if (k < 2 || k > n) return 1;
    uint32_t v = p[0] & (0x7Fu >> k);
    for (int i = 1; i < k; i++) {
        if ((p[i] & 0xC0) != 0x80) return 1;
        v = v << 6 | (p[i] & 0x3F);
    }
    if ((k == 3 && (v < 0x800 || (v >= 0xD800 && v < 0xE000))) || (k == 4 && (v < 0x10000 || v > 0x10FFFF))) return 1;
    *c = v;
    return k;
}
static inline int sign(const text *t, int i, uint32_t *c) {
    unsigned char p[4] = {byte(t, i)};
    if (p[0] < 0x80) { *c = p[0]; return 1; }
    int n = least(4, t->len - i);
    for (int k = 1; k < n; k++) p[k] = byte(t, i + k);
    return decode(p, n, c);
}
static int sign_before(const text *t, int i, uint32_t *c) { /* i is at an edge; the lead byte of a good letter is never inside another one, so going back finds the same letters */
    for (int k = 1; k <= 4 && k <= i; k++) if (sign(t, i - k, c) == k && (k > 1 || byte(t, i - 1) < 0x80)) return k;
    *c = BROKEN;
    return 1;
}
/* Accents, vowel signs of the Indian scripts (all their blocks are laid out alike), variants, skin colours. */
static int mark(uint32_t c) {
    if (c < 0x300) return 0;
    if (c >= 0x900 && c < 0xD80) {
        uint32_t k = c & 0x7F;
        return k <= 3 || k == 0x3C || (k >= 0x3E && k <= 0x4D) || (k >= 0x55 && k <= 0x57) || k == 0x62 || k == 0x63;
    }
    return c < 0x370 || (c >= 0x1AB0 && c < 0x1B00) || (c >= 0x1DC0 && c < 0x1E00) || c == 0x200D || (c >= 0x20D0 && c < 0x2100) || (c >= 0xFE00 && c < 0xFE10) || (c >= 0xFE20 && c < 0xFE30) ||
           (c >= 0x1F3FB && c < 0x1F400) || (c >= 0xE0100 && c < 0xE01F0);
}
static int joins(uint32_t before, uint32_t c) {
    if (c == NEWLINE) return before == '\r';
    if (c < 0x300 || before == NEWLINE) return 0;
    return mark(c) || (before == 0x200D && c != BROKEN);
}
static int wide(text *t, uint32_t c) { /* the caller's fonts are asked once for a letter */
    if (c == NEWLINE || c == '\r') return 0;
    uint32_t k = (c ^ c >> 8) & 255;
    if (t->seen[k].c != c + 1) t->seen[k].c = c + 1, t->seen[k].w = most_of(0, t->wide(t->me, c));
    return t->seen[k].w;
}
int text_next(const text *t, int i) {
    if (i >= t->len) return t->len;
    uint32_t a, b;
    for (i += sign(t, i, &a); i < t->len; a = b) {
        int k = sign(t, i, &b);
        if (!joins(a, b)) break;
        i += k;
    }
    return i;
}
int text_prev(const text *t, int i) {
    if (i <= 0) return 0;
    uint32_t a, b;
    for (i -= sign_before(t, i, &b); i > 0; b = a) {
        int k = sign_before(t, i, &a);
        if (!joins(a, b)) break;
        i -= k;
    }
    return i;
}
static int edge(const text *t, int i) { /* the start of the letter that byte i is in */
    if (i <= 0) return 0;
    if (i >= t->len) return t->len;
    uint32_t a, b;
    for (int k = 1; k < 4 && k <= i; k++) if (sign(t, i - k, &a) > k) { i -= k; break; }
    sign(t, i, &b), sign_before(t, i, &a);
    return i && joins(a, b) ? text_prev(t, i) : i;
}
static int edge_up(const text *t, int i) { int e = edge(t, i); return e == i || i <= 0 || i >= t->len ? e : text_next(t, e); }
/* The next letter with its width. */
static inline int letter(text *t, int i, uint32_t *c, int *w) {
    unsigned char a = byte(t, i);
    if (a < 0x80 && a != '\r' && (i + 1 >= t->len || byte(t, i + 1) < 0x80)) { *c = a, *w = wide(t, a); return i + 1; }
    int n = text_next(t, i), k = sign(t, i, c);
    uint32_t m = *c;
    for (*w = wide(t, m), i += k; i < n; i += k) k = sign(t, i, &m), *w += wide(t, m);
    if (*c == '\r' && m == NEWLINE) *c = NEWLINE;
    return n;
}
static int blank(uint32_t c) { return c <= ' ' || c == 0xA0 || (c >= 0x2000 && c <= 0x200B) || c == 0x2028 || c == 0x2029 || c == 0x3000; }
static int gap_byte(char c) { return (unsigned char)c <= ' '; }
/* For the cursor, as on the Mac: letters and digits of any language, ' and _ (editkeys.h, 21 Dec). */
static int wordy(uint32_t c) {
    if (c < 0x80) return (c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z') || c == '\'' || c == '_';
    if (c < 0xC0) return c == 0xAA || c == 0xB5 || c == 0xBA;
    if (c == 0x2019) return 1;
    return !(c == 0xD7 || c == 0xF7 || (c >= 0x2000 && c <= 0x2BFF) || (c >= 0x3000 && c <= 0x303F) || (c >= 0xFE00 && c <= 0xFE6F) || (c >= 0xFF00 && c <= 0xFF0F) || c == BROKEN || c >= 0x1F000);
}

/* ---- rows ------------------------------------------------------------------------------------------------------------- */

int text_rows(const text *t) { return t->head + t->tail; }
static int starts(const text *t, int r) { return r < t->head ? t->row[r] : t->len - t->row[t->row_room - t->head - t->tail + r]; }

/* The end of the row that begins at i; *over: no row follows. Blanks never go to the next row, they hang over the edge. A word that is wider than a row is cut. */
static int row_end(text *t, int i, int *over) {
    int x = 0, cut = -1, from = i, limit = t->width ? t->width : 1 << 30;
    *over = 0;
    while (i < t->len) {
        uint32_t c;
        int w, n, end = (i < t->gap ? t->gap : t->len) - 1;
        const unsigned char *p = (const unsigned char *)t->b + (i < t->gap ? 0 : t->room - t->len);
        for (; i < end && p[i] >= ' ' && (p[i] | p[i + 1]) < 0x80; i++) { /* plain letters, four times as fast: a paragraph of 100 KB is laid anew for one letter */
            x += t->plain[p[i]];
            if (p[i] == ' ') cut = i + 1;
            else if (x > limit && i > from) return cut > 0 ? cut : i;
        }
        n = letter(t, i, &c, &w);
        if (c == NEWLINE) return n;
        x += w;
        if (c == ' ' || c == '\t') cut = n;
        else if (x > limit && i > from) return cut > 0 ? cut : i;
        i = n;
    }
    *over = 1;
    return i;
}
static void news(text *t, int from, int to, int shift) {
    if (from >= to && !shift) return;
    if (t->from >= t->to && !t->shift) { t->from = from, t->to = to, t->shift = shift; return; }
    int old = to - shift; /* where that change ended before it */
    t->to = t->to >= old ? t->to + shift : to;
    t->from = least(t->from, from), t->shift += shift;
}
int text_news(text *t, int *from, int *to, int *shift) {
    int any = t->from < t->to || t->shift;
    *from = t->from, *to = t->to, *shift = t->shift;
    t->from = t->to = t->shift = 0;
    return any;
}
/* Rows from r on, which begins where it did before; the text from byte `same` on is the old one, there `dist_old` bytes from the end. a: the first byte that is new. */
static void lay(text *t, int r, int a, int same, int len_old) {
    int rows = text_rows(t), first = -1, over, *end = t->row + t->row_room;
    while (t->head > r + 1) t->tail++, end[-t->tail] = len_old - t->row[--t->head];
    while (t->head < r + 1) t->row[t->head++] = len_old - end[-t->tail], t->tail--;
    for (int at = t->row[r];;) {
        int e = row_end(t, at, &over), old = t->tail ? len_old - end[-t->tail] : -1;
        if (first < 0) {
            if (over || old < 0 || e != old || e > a) first = t->head - 1;
            else { t->tail--, t->row[t->head++] = at = e; continue; } /* nothing new in it */
        }
        while (t->tail && (over || end[-t->tail] > t->len - same || t->len - end[-t->tail] < e)) t->tail--;
        if (over || (t->tail && t->len - end[-t->tail] == e)) break;
        t->row[t->head++] = at = e;
    }
    news(t, first, t->head, text_rows(t) - rows);
}
void text_shape(text *t, int width, int row_h, text_width *w, void *me) {
    int rows = text_rows(t);
    t->width = most_of(0, width), t->row_h = most_of(1, row_h), t->wide = w, t->me = me, t->goal = -1;
    memset(t->seen, 0, sizeof t->seen);
    for (uint32_t c = ' '; c < 0x80; c++) t->plain[c] = wide(t, c);
    t->head = 1, t->tail = 0, t->row[0] = 0;
    lay(t, 0, 0, t->len, t->len);
    t->from = 0, t->to = t->head, t->shift += t->head - rows;
}
int text_row_of(const text *t, int at) {
    int a = 0, b = text_rows(t);
    while (b - a > 1) {
        int m = (a + b) / 2;
        if (starts(t, m) <= at) a = m; else b = m;
    }
    return a;
}
void text_row(const text *t, int r, int *a, int *b) {
    *a = starts(t, r), *b = r + 1 < text_rows(t) ? starts(t, r + 1) : t->len;
    if (*b > *a && byte(t, *b - 1) == NEWLINE) --*b, *b -= *b > *a && byte(t, *b - 1) == '\r';
}
/* The last place of a row. Where a row goes on in the next one, its end is the start of that, so the place is one letter before. */
static int row_last(const text *t, int r) { return r + 1 < text_rows(t) ? text_prev(t, starts(t, r + 1)) : t->len; }
static int x_of(text *t, int from, int at) {
    int x = 0, w;
    uint32_t c;
    while (from < at) from = letter(t, from, &c, &w), x += w;
    return x;
}
void text_spot(text *t, int at, int *x, int *y) {
    int r = text_row_of(t, at = edge(t, at));
    *x = x_of(t, starts(t, r), at), *y = r * t->row_h;
    if (t->width) *x = least(*x, t->width); /* blanks that hang over */
}
static int in_row(text *t, int r, int x) {
    int i = starts(t, r), last = row_last(t, r), at = 0, w;
    uint32_t c;
    while (i < last) {
        int n = letter(t, i, &c, &w);
        if (x < at + w / 2 + (w & 1)) break;
        at += w, i = n;
    }
    return i;
}
static int row_at(const text *t, int y) { return y < 0 ? 0 : least(y / t->row_h, text_rows(t) - 1); }
int text_at(text *t, int x, int y) { return in_row(t, row_at(t, y), x); }

/* ---- the mark ------------------------------------------------------------------------------------------------------------ */

static void bytes_new(text *t, int a, int b) { if (a < b) { int r = text_row_of(t, a); news(t, r, text_row_of(t, b - 1) + 1, 0); } }
static void set_mark(text *t, int a, int b) {
    int a0 = t->mark_a, b0 = t->mark_b;
    if (a0 == b0 || a == b || b <= a0 || b0 <= a) bytes_new(t, a0, b0), bytes_new(t, a, b);
    else bytes_new(t, least(a0, a), most_of(a0, a)), bytes_new(t, least(b0, b), most_of(b0, b));
    t->mark_a = a, t->mark_b = b;
}
void text_unmark(text *t) { set_mark(t, t->cur, t->cur); t->hold = 0; }
void text_all(text *t) { t->hold = 0, t->fresh = 1; set_mark(t, 0, t->len); }
int text_row_mark(text *t, int r, int *x0, int *x1) {
    int a, b;
    text_row(t, r, &a, &b);
    int m = most_of(a, t->mark_a), n = least(b, t->mark_b);
    *x0 = *x1 = 0;
    if (t->mark_a == t->mark_b || m >= n) return 0;
    *x0 = x_of(t, a, m), *x1 = *x0 + x_of(t, m, n);
    if (t->width) *x0 = least(*x0, t->width), *x1 = least(*x1, t->width);
    return *x1 > *x0;
}
/* The word (whatever stands between blanks) nearest to a finger, none beyond `reach`: the rule of Books. */
static int word_near(text *t, int x, int y, int *a, int *b) {
    long best = (long)t->reach * t->reach + 1;
    int found = 0, w, far = t->reach / t->row_h + 1, mid = y < 0 ? -1 : y / t->row_h;
    uint32_t c;
    for (int r = most_of(0, mid - far); r <= mid + far && r < text_rows(t); r++) {
        int top = r * t->row_h, i = starts(t, r), end = r + 1 < text_rows(t) ? starts(t, r + 1) : t->len, at = 0;
        long dy = y < top ? top - y : y >= top + t->row_h ? y - (top + t->row_h - 1) : 0;
        while (i < end) {
            int from = i, x0 = at, n;
            for (; i < end && (n = letter(t, i, &c, &w), !blank(c)); i = n) at += w;
            if (i > from) {
                long dx = x < x0 ? x0 - x : x >= at ? x - (at - 1) : 0;
                if (dx * dx + dy * dy < best) best = dx * dx + dy * dy, found = 1, *a = from, *b = i;
            }
            if (i < end) i = letter(t, i, &c, &w), at += w;
        }
    }
    if (!found) return 0;
    while (*a > 0 && (sign(t, text_prev(t, *a), &c), !blank(c))) *a = text_prev(t, *a); /* a long word goes over several rows */
    while (*b < t->len && (sign(t, *b, &c), !blank(c))) *b = text_next(t, *b);
    return 1;
}
int text_hold(text *t, int x, int y) {
    if (!word_near(t, x, y, &t->word_a, &t->word_b)) return 0;
    t->hold = t->fresh = 1;
    set_mark(t, t->word_a, t->word_b);
    return 1;
}
int text_slide(text *t, int x, int y) {
    int a, b;
    if (!t->hold || !word_near(t, x, y, &a, &b)) return 0;
    a = least(a, t->word_a), b = most_of(b, t->word_b);
    if (a == t->mark_a && b == t->mark_b) return 0;
    set_mark(t, a, b);
    return 1;
}
int text_lift(text *t) {
    if (!t->hold) return 0;
    t->hold = 0, t->cur = t->mark_b, t->goal = -1;
    return 1;
}

/* ---- the cursor ----------------------------------------------------------------------------------------------------------- */

static void go(text *t, int at) { t->hold = 0; set_mark(t, at, at); t->cur = at, t->goal = -1, t->fresh = 1; }
void text_place(text *t, int at) { go(t, edge(t, at)); }
static void rows_on(text *t, int dy) {
    int r = text_row_of(t, t->cur), goal = t->goal;
    if (goal < 0) goal = x_of(t, starts(t, r), t->cur);
    r = most_of(0, least(r + dy, text_rows(t) - 1));
    go(t, in_row(t, r, goal));
    t->goal = goal;
}
static int leads(const text *t, int what) {
    int i = t->cur, r = text_row_of(t, i);
    uint32_t c;
    switch (what) {
    case TEXT_LEFT: return text_prev(t, i);
    case TEXT_RIGHT: return text_next(t, i);
    case TEXT_WORD_LEFT: /* signs and blanks first, then the letters */
        for (int in = 0, p; i > 0; i = p) { p = text_prev(t, i), sign(t, p, &c); if (wordy(c)) in = 1; else if (in) break; }
        return i;
    case TEXT_WORD_RIGHT:
        for (int in = 0; i < t->len; i = text_next(t, i)) { sign(t, i, &c); if (wordy(c)) in = 1; else if (in) break; }
        return i;
    case TEXT_ROW_START: return starts(t, r);
    case TEXT_ROW_END: return row_last(t, r);
    case TEXT_UP: case TEXT_START: return 0;
    default: return t->len;
    }
}
void text_go(text *t, int what) {
    int marked = t->mark_a < t->mark_b;
    if (marked) t->cur = what == TEXT_LEFT || what == TEXT_UP ? t->mark_a : t->mark_b;
    if (marked && (what == TEXT_LEFT || what == TEXT_RIGHT)) go(t, t->cur);
    else if (what == TEXT_UP && text_row_of(t, t->cur) > 0) rows_on(t, -1);
    else if (what == TEXT_DOWN && text_row_of(t, t->cur) + 1 < text_rows(t)) rows_on(t, 1);
    else go(t, leads(t, what));
}
/* Marks are not made from the keyboard yet, so Shift changes nothing. */
int text_key(text *t, double now, const char *name) {
    enum { CTRL = 1, ALT = 2, CMD = 4, SHIFT = 8, WIPE = 32, BACK = 64 };
    static const struct { const char *name; int bit; } with[] = {{"Ctrl+", CTRL}, {"Alt+", ALT}, {"Cmd+", CMD}, {"Shift+", SHIFT}};
    static const struct { const char *name; int with, does; } key[] = {
        {"Backspace", 0, BACK}, {"Backspace", ALT, WIPE | TEXT_WORD_LEFT}, {"Backspace", CMD, WIPE | TEXT_ROW_START},
        {"Delete", 0, WIPE | TEXT_RIGHT}, {"Delete", ALT, WIPE | TEXT_WORD_RIGHT}, {"Delete", CMD, WIPE | TEXT_ROW_END},
        {"Left", 0, TEXT_LEFT}, {"Left", ALT, TEXT_WORD_LEFT}, {"Left", CMD, TEXT_ROW_START}, {"Right", 0, TEXT_RIGHT}, {"Right", ALT, TEXT_WORD_RIGHT}, {"Right", CMD, TEXT_ROW_END},
        {"Up", 0, TEXT_UP}, {"Up", ALT, TEXT_ROW_START}, {"Up", CMD, TEXT_START}, {"Down", 0, TEXT_DOWN}, {"Down", ALT, TEXT_ROW_END}, {"Down", CMD, TEXT_END},
        {"Home", 0, TEXT_ROW_START}, {"Home", CTRL, TEXT_START}, {"Home", CMD, TEXT_START}, {"End", 0, TEXT_ROW_END}, {"End", CTRL, TEXT_END}, {"End", CMD, TEXT_END},
        {"a", CTRL, TEXT_ROW_START}, {"e", CTRL, TEXT_ROW_END}, {"b", CTRL, TEXT_LEFT}, {"f", CTRL, TEXT_RIGHT}, {"p", CTRL, TEXT_UP}, {"n", CTRL, TEXT_DOWN},
        {"h", CTRL, BACK}, {"d", CTRL, WIPE | TEXT_RIGHT}, {"w", CTRL, WIPE | TEXT_WORD_LEFT}, {"u", CTRL, WIPE | TEXT_ROW_START}, {"k", CTRL, WIPE | TEXT_ROW_END},
        {"b", ALT, TEXT_WORD_LEFT}, {"f", ALT, TEXT_WORD_RIGHT}, {"d", ALT, WIPE | TEXT_WORD_RIGHT}};
    int held = 0;
    for (int i = 0; i < 4; i++) { size_t n = strlen(with[i].name); if (!strncmp(name, with[i].name, n) && name[n]) held |= with[i].bit, name += n, i = -1; }
    if (!strcmp(name, "z") && (held & ~SHIFT) == CMD) { if (held & SHIFT) text_redo(t); else text_undo(t); return 1; }
    held &= ~SHIFT;
    if (!strcmp(name, "a") && held == CMD) { text_all(t); return 1; }
    for (size_t i = 0; i < sizeof key / sizeof *key; i++) {
        if (key[i].with != held || strcmp(key[i].name, name)) continue;
        if (key[i].does == BACK) text_back(t, now, 1);
        else if (key[i].does & WIPE) text_wipe(t, now, key[i].does & ~WIPE);
        else text_go(t, key[i].does);
        return 1;
    }
    return 0;
}
void text_step(text *t, int dx, int dy) {
    if (dy) rows_on(t, dy);
    if (!dx) return;
    int i = t->cur;
    for (; dx > 0 && i < t->len; dx--) i = text_next(t, i);
    for (; dx < 0 && i > 0; dx++) i = text_prev(t, i);
    go(t, i);
}

/* ---- undo ------------------------------------------------------------------------------------------------------------------
 * A step (undo.h, 21 Dec): a word as typed with the blank behind it, a run of Backspaces, or one larger change as a whole. A pause, or a cursor that
 * was moved, begins a new one. The bytes lie in a ring: what went, then what came. Backspaces grow to the left, so theirs lie backwards. */

static void pool_in(text *t, const char *s, int n) { for (int i = 0; i < n; i++) t->pool[t->pool_b++ & (t->pool_size - 1)] = s[i]; }
static text_step_kept *step(text *t, uint32_t i) { return &t->step[i % TEXT_STEPS]; }
static void oldest_goes(text *t) {
    do t->first++; while (t->first != t->last && step(t, t->first)->chain);
    t->pool_a = t->first == t->last ? t->pool_b : step(t, t->first)->off;
}
static void remember(text *t, double now, int kind, int a, int out, const char *s, int in, int cur1) {
    if (t->kind & TEXT_SECRET) return;
    if (t->at != t->last) t->last = t->at, t->pool_b = t->at == t->first ? t->pool_a : step(t, t->at)->off, t->fresh = 1; /* what was undone is gone for good */
    if (t->joined && t->lost) return;
    int on = 0;
    text_step_kept *p = t->last != t->first ? step(t, t->last - 1) : 0;
    if (p && !(t->joined ? t->begun : t->fresh) && (t->joined || now - t->when < PAUSE) && kind == p->kind) {
        if (kind == 'i') on = !out && p->at + p->in == a && (t->joined || !(p->in && gap_byte(t->pool[(t->pool_b - 1) & (t->pool_size - 1)]) && !gap_byte(s[0])));
        if (kind == 'b') on = a + out == p->at;
        if (kind == 'f') on = a == p->at;
    }
    int chain = t->joined && !t->begun;
    while (t->first != t->last && (t->pool_b - t->pool_a + (uint32_t)(out + in) > t->pool_size || (!on && t->last - t->first >= TEXT_STEPS))) oldest_goes(t);
    t->begun = 0, t->when = now, t->fresh = 0, t->at = t->last;
    if (t->first == t->last && (on || chain)) {
        if (t->joined) { t->lost = 1; return; } /* a paste larger than all we keep: half of it would be worse than nothing */
        on = 0;
    }
    if (!on) p = step(t, t->last++), *p = (text_step_kept){t->pool_b, a, 0, 0, t->cur, cur1, (char)kind, (char)chain};
    if (kind == 'b') for (int i = a + out; i > a;) t->pool[t->pool_b++ & (t->pool_size - 1)] = (char)byte(t, --i);
    else for (int i = a; i < a + out; i++) t->pool[t->pool_b++ & (t->pool_size - 1)] = (char)byte(t, i);
    pool_in(t, s, in);
    p->at = least(p->at, a), p->out += out, p->in += in, p->cur1 = cur1, t->at = t->last;
}
void text_join(text *t, int on) { if (on != t->joined) t->joined = t->begun = on, t->fresh = 1, t->lost = 0; }

/* ---- changing ---------------------------------------------------------------------------------------------------------------- */

static void gap_to(text *t, int at) {
    int hole = t->room - t->len;
    if (at < t->gap) memmove(t->b + at + hole, t->b + at, (size_t)(t->gap - at));
    else memmove(t->b + t->gap, t->b + t->gap + hole, (size_t)(at - t->gap));
    t->gap = at;
}
/* The one place where text changes. s 0: the bytes come out of the undo ring, backwards when `back`. */
static void splice(text *t, int a, int out, const char *s, int in, uint32_t off, int back) {
    int len = t->len, r = most_of(0, text_row_of(t, most_of(0, a - 3)) - 2); /* -3: broken bytes that become a letter now. -2: a row ends where the word behind it did not fit, and the
                                                                               letter that did not fit may be the first one of the row after that */
    gap_to(t, a);
    t->len -= out;
    char *to = t->b + a;
    for (int i = 0; !s && i < in; i++) to[i] = t->pool[(back ? off + (uint32_t)(in - 1 - i) : off + (uint32_t)i) & (t->pool_size - 1)];
    if (s && in) memcpy(to, s, (size_t)in);
    if (t->kind & TEXT_ONE_LINE) for (int i = 0; i < in; i++) if (to[i] == NEWLINE || to[i] == '\r' || to[i] == '\t') to[i] = ' ';
    t->len += in, t->gap += in, t->edits++;
    lay(t, r, a, a + in, len);
}
static int change(text *t, double now, int kind, int a, int out, const char *s, int in) {
    if (t->frozen || in < 0 || (in && !s) || (!out && !in) || t->len - out > t->most - in) return 0;
    set_mark(t, a, a);
    remember(t, now, kind, a, out, s, in, a + in);
    splice(t, a, out, s, in, 0, 0);
    t->cur = edge_up(t, a + in), t->goal = -1, t->hold = 0, t->mark_a = t->mark_b = t->cur;
    if (t->cur != a + in && !(t->kind & TEXT_SECRET) && t->last != t->first) step(t, t->last - 1)->cur1 = t->cur;
    return 1;
}
static int marked_goes(text *t, double now) { return change(t, now, 'x', t->mark_a, t->mark_b - t->mark_a, 0, 0); }
int text_put(text *t, double now, const char *s, int n) {
    int m = t->mark_a < t->mark_b, a = m ? t->mark_a : t->cur;
    if (n < 1) return 0;
    return change(t, now, n <= 4 || t->joined ? 'i' : 'x', a, m ? t->mark_b - a : 0, s, n); /* more than one letter: a slid word, a paste */
}
int text_back(text *t, double now, int letters) {
    if (t->mark_a < t->mark_b) return marked_goes(t, now);
    int a = t->cur;
    while (letters-- > 0 && a > 0) a = text_prev(t, a);
    return change(t, now, 'b', a, t->cur - a, 0, 0);
}
int text_swap(text *t, double now, int letters, const char *s, int n) {
    int a = t->cur;
    while (letters-- > 0 && a > 0) a = text_prev(t, a);
    return change(t, now, 'x', a, t->cur - a, s, n);
}
int text_wipe(text *t, double now, int what) {
    if (t->mark_a < t->mark_b) return marked_goes(t, now);
    int to = leads(t, what);
    if (to == t->cur && what == TEXT_ROW_START) to = text_prev(t, to);
    if (to == t->cur && what == TEXT_ROW_END) to = text_next(t, to);
    if (to < t->cur) return change(t, now, what == TEXT_LEFT ? 'b' : 'x', to, t->cur - to, 0, 0);
    return change(t, now, what == TEXT_RIGHT ? 'f' : 'x', t->cur, to - t->cur, 0, 0);
}
int text_change(text *t, double now, int a, int b, const char *s, int n) {
    a = edge(t, a), b = edge_up(t, b);
    return b < a ? 0 : change(t, now, 'x', a, b - a, s, n);
}
int text_undo(text *t) {
    if (t->frozen || t->at == t->first) return 0;
    const text_step_kept *p;
    set_mark(t, t->cur, t->cur);
    do p = step(t, --t->at), splice(t, p->at, p->in, 0, p->out, p->off, p->kind == 'b'); while (p->chain);
    t->cur = t->mark_a = t->mark_b = edge(t, p->cur0), t->goal = -1, t->hold = 0, t->fresh = 1;
    return 1;
}
int text_redo(text *t) {
    if (t->frozen || t->at == t->last) return 0;
    const text_step_kept *p;
    set_mark(t, t->cur, t->cur);
    do p = step(t, t->at++), splice(t, p->at, p->out, 0, p->in, p->off + (uint32_t)p->out, 0); while (t->at != t->last && step(t, t->at)->chain);
    t->cur = t->mark_a = t->mark_b = edge(t, p->cur1), t->goal = -1, t->hold = 0, t->fresh = 1;
    return 1;
}

/* ---- opening, reading ---------------------------------------------------------------------------------------------------------- */

static int all_same(void *me, uint32_t c) { (void)me; return !mark(c); }
int text_open(text *t, int most, int kind) {
    memset(t, 0, sizeof *t);
    if (most < 1 || most > TEXT_MOST) return 0;
    t->most = most, t->room = most + SPARE, t->row_room = t->room + 4, t->kind = kind, t->reach = 40;
    for (t->pool_size = 4096; t->pool_size < 4u * (uint32_t)most;) t->pool_size *= 2;
    if (kind & TEXT_SECRET) t->pool_size = 0;
    t->b = malloc((size_t)t->room), t->row = malloc((size_t)t->row_room * sizeof *t->row), t->pool = malloc(t->pool_size + 1); /* large, but the kernel gives only what is used */
    if (!t->b || !t->row || !t->pool) { text_close(t); return 0; }
    t->head = 1, t->row[0] = 0;
    text_shape(t, 0, 1, all_same, 0);
    return 1;
}
void text_close(text *t) {
    if (t->b && t->kind & TEXT_SECRET) for (volatile char *p = t->b; p < t->b + t->room; p++) *p = 0;
    free(t->b), free(t->row), free(t->pool);
    memset(t, 0, sizeof *t);
}
char *text_buffer(text *t, int *room) { *room = t->room; return t->b; }
void text_filled(text *t, int from, int n) {
    memmove(t->b, t->b + from, (size_t)n);
    t->len = t->gap = n, t->cur = t->mark_a = t->mark_b = n, t->hold = t->frozen = t->joined = t->lost = 0, t->fresh = 1, t->edits++;
    t->first = t->at = t->last = t->pool_a = t->pool_b = 0;
    text_shape(t, t->width, t->row_h, t->wide, t->me);
}
int text_set(text *t, const char *s, int n) {
    if (n < 0 || n > t->most) return 0;
    if (n) memcpy(t->b, s, (size_t)n);
    if (t->kind & TEXT_ONE_LINE) for (int i = 0; i < n; i++) if (t->b[i] == NEWLINE || t->b[i] == '\r' || t->b[i] == '\t') t->b[i] = ' ';
    text_filled(t, 0, n);
    return 1;
}
static void out_of(const text *t, int a, int b, char *out) {
    int m = most_of(0, least(b, t->gap) - a);
    if (m) memcpy(out, t->b + a, (size_t)m);
    if (b - a > m) memcpy(out + m, t->b + a + m + t->room - t->len, (size_t)(b - a - m));
}
int text_read(const text *t, int a, int b, char *out, int room) {
    if (room < 1) return 0;
    a = edge_up(t, a), b = most_of(a, edge(t, b));
    if (b - a >= room) b = most_of(a, edge(t, a + room - 1));
    out_of(t, a, b, out), out[b - a] = 0;
    return b - a;
}
void text_near(const text *t, char *before, char *after, int room) {
    text_read(t, t->cur - most_of(0, room - 1), t->cur, before, room), text_read(t, t->cur, t->len, after, room);
}
void text_parts(const text *t, const char *part[2], int n[2]) {
    part[0] = t->b, n[0] = t->gap, part[1] = t->b + t->gap + t->room - t->len, n[1] = t->len - t->gap;
}

/* ---- the clipboard --------------------------------------------------------------------------------------------------------------- */

int text_clean(char *out, int room, const char *s, int n, int lines) { /* out 0: only counts */
    int k = 0;
    uint32_t c;
    for (int i = 0, m; i < n; i += m) {
        m = decode((const unsigned char *)s + i, n - i, &c);
        if (c == '\r') { if (i + 1 < n && s[i + 1] == NEWLINE) continue; c = NEWLINE; }
        if (c < ' ' || (c >= 0x7F && c < 0xA0)) c = lines && (c == NEWLINE || c == '\t') ? c : ' ';
        int w = c < 0x80 ? 1 : c == BROKEN ? 3 : m;
        if (k > room - w) return -1;
        if (!out) { k += w; continue; }
        if (w == 1) out[k++] = (char)c;
        else memcpy(out + k, c == BROKEN ? "\xEF\xBF\xBD" : s + i, (size_t)w), k += w;
    }
    return k;
}
int clip_open(text_clip *c, int most) {
    memset(c, 0, sizeof *c);
    if (most < 1 || most > TEXT_MOST || !(c->text = malloc((size_t)most + 2 * CLIP_SIDE + 3))) return 0;
    c->room = most, c->before = c->text + most + 1, c->after = c->before + CLIP_SIDE + 1;
    c->text[0] = c->before[0] = c->after[0] = 0;
    return 1;
}
void clip_close(text_clip *c) { free(c->text); memset(c, 0, sizeof *c); }

static void field(char *out, int room, const char *s) {
    int k = 0, w;
    uint32_t c;
    for (int m; s && *s; s += m, k += w) {
        m = decode((const unsigned char *)s, (int)strnlen(s, 4), &c);
        if ((w = text_clean(out + k, room - 1 - k, s, m, 0)) < 0) break;
    }
    out[k] = 0;
}
static int back_one(const char *s, int i) { /* one sign back in good or broken UTF-8 */
    uint32_t c;
    for (int k = 1; k <= 4 && k <= i; k++) if (decode((const unsigned char *)s + i - k, k, &c) == k && (k > 1 || (unsigned char)s[i - 1] < 0x80)) return i - k;
    return i - 1;
}
/* Where the last `most` letters of s begin, and where the first ones end; *had: how many they are. */
static int last_ones(const char *s, int n, int most, int *had) { for (*had = 0; n > 0 && *had < most; ++*had) n = back_one(s, n); return n; }
static int first_ones(const char *s, int n, int most, int *had) {
    int i = 0;
    uint32_t c;
    for (*had = 0; i < n && *had < most; ++*had) i += decode((const unsigned char *)s + i, n - i, &c);
    return i;
}
int clip_set(text_clip *c, const char *app, const char *title, const char *from, long long time, const char *s, int n, const char *before, int before_n, const char *after, int after_n) {
    int k = n > 0 ? text_clean(0, c->room, s, n, 1) : 0, l, r;
    if (k < 1) return 0;
    before_n = before ? most_of(0, before_n) : 0, after_n = after ? most_of(0, after_n) : 0;
    /* half on each side, and what one side does not have goes to the other */
    last_ones(before, before_n, CLIP_AROUND, &l), first_ones(after, after_n, CLIP_AROUND, &r);
    int left = most_of(CLIP_AROUND / 2, CLIP_AROUND - r), right = most_of(CLIP_AROUND / 2, CLIP_AROUND - l);
    int a = last_ones(before, before_n, left, &l), b = first_ones(after, after_n, right, &r);
    /* a cut inside a word: without the piece of it, unless it is very long */
    if (a > 0 && !gap_byte(before[a - 1])) for (int i = a; i < before_n && i < a + 80; i++) if (gap_byte(before[i])) { a = i + 1; break; }
    if (b < after_n && !gap_byte(after[b])) for (int i = b; i > 0 && i > b - 80; i--) if (gap_byte(after[i - 1])) { b = i - 1; break; }
    c->n = text_clean(c->text, c->room, s, n, 1), c->text[c->n] = 0;
    c->before_n = before_n > a ? text_clean(c->before, CLIP_SIDE, before + a, before_n - a, 1) : 0, c->before[c->before_n] = 0;
    c->after_n = b > 0 ? text_clean(c->after, CLIP_SIDE, after, b, 1) : 0, c->after[c->after_n] = 0;
    c->time = time;
    field(c->app, sizeof c->app, app), field(c->title, sizeof c->title, title), field(c->from, sizeof c->from, from);
    return 1;
}
int clip_mark(text_clip *c, text *t, const char *app, const char *title, const char *from, long long time) {
    int a = t->mark_a, b = t->mark_b;
    if (a >= b || t->kind & TEXT_SECRET) return 0;
    gap_to(t, t->len); /* so that it lies in one piece */
    return clip_set(c, app, title, from, time, t->b + a, b - a, t->b, a, t->b + b, t->len - b);
}
int clip_write(const text_clip *c, char *out, int room) {
    char h[1600];
    int n = snprintf(h, sizeof h, "kind clip\napp %s\ntitle %s\nfrom %s\ntime %lld\ntext %d\nbefore %d\nafter %d\n\n", c->app, c->title, c->from, c->time, c->n, c->before_n, c->after_n);
    int all = n + c->n + c->before_n + c->after_n + 3;
    if (all > room) return all;
    memcpy(out, h, (size_t)n), out += n;
    memcpy(out, c->text, (size_t)c->n), out += c->n, *out++ = NEWLINE;
    memcpy(out, c->before, (size_t)c->before_n), out += c->before_n, *out++ = NEWLINE;
    memcpy(out, c->after, (size_t)c->after_n), out += c->after_n, *out++ = NEWLINE;
    return all;
}
static long long number(const char *s, int n) { /* -1: not one */
    long long v = 0;
    if (n < 1 || n > 15) return -1;
    for (int i = 0; i < n; i++) { if (s[i] < '0' || s[i] > '9') return -1; v = v * 10 + s[i] - '0'; }
    return v;
}
int clip_read(text_clip *c, const char *s, int n) {
    char f[3][1025] = {"", "", ""};
    long long v[4] = {0, -1, 0, 0};
    static const char *const name[] = {"app ", "title ", "from ", "time ", "text ", "before ", "after "};
    int i = 0, kind = 0;
    for (;;) {
        const char *l = s + i, *e = i < n ? memchr(l, NEWLINE, (size_t)(n - i)) : 0;
        if (!e) return 0;
        int k = (int)(e - l);
        i += k + 1;
        if (!k) break;
        if (k == 9 && !memcmp(l, "kind clip", 9)) kind = 1;
        for (int j = 0; j < 7; j++) {
            int w = (int)strlen(name[j]);
            if (k < w || memcmp(l, name[j], (size_t)w)) continue;
            if (j < 3) { int m = least(k - w, 1024); memcpy(f[j], l + w, (size_t)m), f[j][m] = 0; }
            else if ((v[j - 3] = number(l + w, k - w)) < 0) return 0;
        }
    }
    if (!kind || v[1] < 1 || v[1] > n || v[2] > n || v[3] > n || i + v[1] + v[2] + v[3] + 3 != n) return 0;
    const char *t = s + i, *b = t + v[1] + 1, *a = b + v[2] + 1;
    if (b[-1] != NEWLINE || a[-1] != NEWLINE || s[n - 1] != NEWLINE) return 0;
    return clip_set(c, f[0], f[1], f[2], v[0], t, (int)v[1], b, (int)v[2], a, (int)v[3]);
}
