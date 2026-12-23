/* words.c: the words of a page. A passage is a run of words in the order MuPDF reads them, so in two columns it stays in its column. Carried over from v1.0 (apps/books/wordsel.h,
 * highlights.h): a finger still means a word 40 dots away; a word that a line end cuts in two is one; a passage is kept as its words and found again by them, because other
 * letters or margins move it to another page. New: spaces and hyphens do not count when it is looked for. */
#include "books.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

static const char *letters(const sheet *s, int i) { return s->letters + s->word[i].at; }
long finger_off(box b, int x, int y) {
    long dx = x < b.x ? b.x - x : x >= b.x + b.w ? x - b.x - b.w + 1 : 0, dy = y < b.y ? b.y - y : y >= b.y + b.h ? y - b.y - b.h + 1 : 0;
    return dx * dx + dy * dy;
}
int word_near(const sheet *s, int x, int y) {
    int best = -1;
    long near = (long)REACH * REACH + 1;
    for (int i = 0; i < s->words && near; i++) {
        long d = finger_off(book_box(s, s->word[i].a), x, y);
        if (d < near) near = d, best = i;
    }
    return best;
}
/* A finger is far wider than the "3" of a footnote. An area without any word in it is a decoration (the arrows some slides have at their foot), and a tap there turns the page. */
int link_near(const sheet *s, int x, int y, char *says, int room) {
    enum { MISS = 24 };
    int best = -1;
    long near = (long)MISS * MISS + 1;
    for (int i = 0; i < s->links; i++) {
        long d = finger_off(book_box(s, s->link[i]), x, y);
        if (d >= near) continue;
        run r = {0, -1};
        for (int w = 0; w < s->words; w++) {
            area a = s->word[w].a, l = s->link[i];
            if ((a.y0 + a.y1) / 2 < l.y0 || (a.y0 + a.y1) / 2 > l.y1 || a.x1 <= l.x0 + .5f || a.x0 >= l.x1 - .5f) continue;
            r = r.b < r.a ? (run){w, w} : (run){r.a, w};
        }
        if (r.b < r.a) continue;
        near = d, best = i, run_text(s, r, says, room);
        if (r.a == r.b && (s->link[i].x1 - s->link[i].x0) * 2 < s->word[r.a].a.x1 - s->word[r.a].a.x0) snprintf(says, (size_t)room, "%s", "1"); /* the sign of a footnote right behind a word */
    }
    return best;
}
static int hyphen(const char *s) { return *s == '-' ? 1 : !strncmp(s, "\u00AD", 2) ? 2 : !strncmp(s, "\u2010", 3) ? 3 : 0; } /* how long it is, or 0 */
static int hyphen_end(const char *s) { int n = (int)strlen(s); for (int k = 1; k <= 3 && k < n; k++) if (hyphen(s + n - k) == k) return k; return 0; }
static int cut_in_two(const sheet *s, int i) { return i + 1 < s->words && s->word[i + 1].line != s->word[i].line && hyphen_end(letters(s, i)); }
run word_whole(const sheet *s, int i) { return cut_in_two(s, i) ? (run){i, i + 1} : i > 0 && cut_in_two(s, i - 1) ? (run){i - 1, i} : (run){i, i}; }
void run_text(const sheet *s, run r, char *out, int room) { /* as much as fits, whole words */
    int k = 0;
    for (int i = r.a; i <= r.b && i < s->words; i++) {
        const char *t = letters(s, i);
        int joined = i < r.b && cut_in_two(s, i), n = (int)strlen(t) - (joined ? hyphen_end(t) : 0), space = i < r.b && !joined;
        if (k + n + space >= room) break;
        memcpy(out + k, t, (size_t)n), k += n;
        if (space) out[k++] = ' ';
    }
    while (k > 0 && out[k - 1] == ' ') k--;
    out[k] = 0;
}
int run_lines(const sheet *s, run r, box *out, int most) {
    int n = 0;
    for (int i = r.a; i <= r.b && i < s->words; i++) {
        box b = book_box(s, s->word[i].a);
        if (i > r.a && s->word[i].line == s->word[i - 1].line) out[n - 1] = box_join(out[n - 1], b);
        else if (n == most) break;
        else out[n++] = b;
    }
    return n;
}
box run_box(const sheet *s, run r) {
    box all = {0, 0, 0, 0};
    for (int i = r.a; i <= r.b && i < s->words; i++) all = box_join(all, book_box(s, s->word[i].a));
    return all;
}
double run_place(const books *n, const sheet *s, run r) { return (s->page + (r.a + .5) / (s->words + 1)) / n->b.pages; }

/* ---- finding a passage ---- */

static const char *next_letter(const char *t) { for (int h; *t == ' ' || (h = hyphen(t)); ) t += *t == ' ' ? 1 : h; return t; }
/* From word i on the page says the same as t. *last: the last word of it. Returns 2 when all of t was there, 1 when the page ended before, 0 when they differ. */
static int same(const sheet *s, int i, const char *t, int *last) {
    for (; i < s->words; i++) {
        const char *w = letters(s, i);
        for (w = next_letter(w), t = next_letter(t); *w && *w == *t; w = next_letter(w + 1), t = next_letter(t + 1)) {}
        if (*w) return 0;
        *last = i;
        if (!*t) return 2;
    }
    return 1;
}
int passage_find(const sheet *s, const char *t, double near, int pages, run *out) {
    double best = 1e9;
    int last;
    for (int i = 0; i < s->words; i++) {
        int got = same(s, i, t, &last);
        double d = fabs((s->page + (i + .5) / (s->words + 1)) - near * pages);
        if (!got || (got == 1 && last - i < 1) || d >= best) continue; /* it goes on on the next page: at least two words of it are here */
        best = d, *out = (run){i, last};
    }
    if (best < 1e9) return 1;
    for (const char *rest = strchr(t, ' '); rest; rest = strchr(rest + 1, ' ')) /* it began on the page before: its end, two words at least */
        if (strchr(rest + 1, ' ') && same(s, 0, rest, &last) == 2) return *out = (run){0, last}, 1;
    return 0;
}
/* In a file whose pages are fixed a passage is on its page. In one that flows it is looked for around its place: a chapter ends with a page that is not full, so places shift. */
run mark_run(const books *n, const sheet *s, int i) {
    const kept_mark *m = &n->k.mark[i];
    run r = {0, -1};
    double at = m->at * n->b.pages, reach = n->b.flows ? 2 + n->b.pages / 100. : .5;
    if (m->kind != MARK_PASSAGE || fabs(at - (s->page + .5)) > reach + 1e-6 || !s->read) return r;
    return passage_find(s, n->k.room + m->text, m->at, n->b.pages, &r) ? r : (run){0, -1};
}
