/* sends.c: two fingers up: the page he reads goes to his computer with the text of its chapter. MuPDF reads that a few pages at a time (`text` in render.js), between what
 * he wants to see, so he can go on reading meanwhile. */
#include "books.h"
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

enum { MOST = 60, LONG_MS = 12000 }; /* pages of a chapter that is not split further; Ink waits 15 s, then the picture goes alone */

/* Sections lie in sections. The largest one around his page that is no longer than MOST; else the smallest, however long it is. A file without any is one section; of a long one
 * there are the pages around him. */
void sends_range(books *n) {
    const contents *c = &n->contents;
    int page = n->sends.page, all = n->b.pages, a = 0, b = all;
    for (int i = 0; all > MOST && i < c->chapters; i++) {
        int from = c->chapter[i].page, j = i + 1;
        while (j < c->chapters && c->chapter[j].level > c->chapter[i].level) j++;
        int to = j < c->chapters ? c->chapter[j].page : all;
        if (to <= from) to = from + 1; /* the next one begins on the same page */
        if (page < from || page >= to) continue;
        if (b - a > MOST ? to - from < b - a : to - from <= MOST && to - from > b - a) a = from, b = to;
    }
    if (all > MOST && b - a == all) a = page > MOST / 2 ? page - MOST / 2 : 0, b = a + MOST < all ? a + MOST : all;
    n->sends.next = a, n->sends.to = b;
}
/* The words that lie on the glass now, a line for each of theirs. */
static int seen_text(books *n, char *out, int room) {
    int top = book_scrolls(n) ? n->a->place : 0, k = 0;
    box glass = ink_all(n->a);
    glass.y += top;
    const sheet *last = 0;
    for (int row = top; row < top + glass.h; row += 16) { /* paper that scrolls: every sheet of it; a page: the one */
        const sheet *s = book_scrolls(n) ? book_at(n, row) : n->b.shown;
        if (!s || s == last) continue;
        last = s;
        box shown = box_cut(s->at, glass);
        for (int i = 0, a = -1; i <= s->words; i++) {
            box w = i < s->words ? book_box(s, s->word[i].a) : (box){0, 0, 0, 0};
            int in = i < s->words && box_has(shown, w.x + w.w / 2, w.y + w.h / 2), ends = a >= 0 && (!in || s->word[i].line != s->word[i - 1].line);
            if (ends && k < room - 1) run_text(s, (run){a, i - 1}, out + k, room - k), k += (int)strlen(out + k), out[k++] = '\n', a = -1;
            if (in && a < 0) a = i;
        }
    }
    while (k && out[k - 1] == '\n') k--;
    return k;
}
void sends_end(books *n) { /* with what there is */
    char from[KEEP_PATH + 60], missing[120] = "";
    if (!n->sends.id) return;
    n->b.todo &= ~ASK_TEXT;
    snprintf(from, sizeof from, "%s, page %d of %d", n->k.h.path, n->sends.page + 1, n->sends.pages);
    if (!n->sends.to) snprintf(missing, sizeof missing, "The text of the chapter is missing: there was no time to read it.");
    if (n->sends.next < n->sends.to) snprintf(missing, sizeof missing, "Pages %d to %d are missing: there was no time to read them.", n->sends.next + 1, n->sends.to);
    ink_send(n->a, n->sends.id, &(ink_seen){.title = n->k.h.title, .from = from, .seen = n->sends.seen, .seen_n = n->sends.seen_n, .text = n->sends.text, .text_n = n->sends.n, .missing = missing});
    free(n->sends.seen), free(n->sends.text), memset(&n->sends, 0, sizeof n->sends);
}
void sends_begin(ink_app *a, int id) {
    books *n = a->me;
    sends_end(n); /* the one before goes with what it has */
    if (n->where != READ || n->b.open != 2) { ink_send(a, id, &(ink_seen){0}); return; }
    n->sends.id = id, n->sends.page = book_scrolls(n) ? page_of_row(n, a->place) : n->b.page, n->sends.pages = n->b.pages, n->sends.until = now_ms() + LONG_MS;
    if ((n->sends.seen = malloc(2 * LETTERS_MOST))) n->sends.seen_n = seen_text(n, n->sends.seen, 2 * LETTERS_MOST);
    book_ask(n, ASK_TEXT);
}
void sends_come(books *n, const char *line) { /* some pages: text.txt */
    char at[260], *more;
    struct stat st;
    int next, fd;
    if (!n->sends.id) return;
    snprintf(at, sizeof at, "%s/text.txt", n->e.dir);
    if (sscanf(line, "ok %d", &next) != 1 || next <= n->sends.next || (fd = open(at, O_RDONLY | O_CLOEXEC)) < 0) { sends_end(n); return; }
    int good = !fstat(fd, &st) && (more = realloc(n->sends.text, (size_t)n->sends.n + (size_t)st.st_size + 1));
    if (good) n->sends.text = more, good = read(fd, more + n->sends.n, (size_t)st.st_size) == st.st_size;
    close(fd);
    if (good) n->sends.n += (int)st.st_size, n->sends.next = next;
    if (!good || next >= n->sends.to || now_ms() >= n->sends.until) sends_end(n);
}
