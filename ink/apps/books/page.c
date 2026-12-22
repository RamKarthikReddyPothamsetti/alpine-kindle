/* page.c: the open book. MuPDF answers one question at a time; after each answer next() decides anew what is missing most: the page he wants, its words, the common cut, the
 * pages beside it. So there is no list of jobs that could be out of date, and a page is normally drawn before he turns to it. */
#include "books.h"
#include <errno.h>
#include <math.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { SAMPLES = 12, LETTER = 30, BLOCK = 16 }; /* LETTER: the size of letters in a file that flows */

int book_memory(books *n) {
    for (int i = 0; i < SHEETS_KEPT; i++) {
        sheet *s = &n->b.sheet[i];
        s->page = -1;
        if (!(s->dots = malloc(WIRE_W * WIRE_H)) || !(s->word = malloc(sizeof *s->word * WORDS_MOST)) || !(s->letters = malloc(LETTERS_MOST))) return 0;
    }
    return 1;
}

/* ---- what is printed on a page ---- */

static int in_page(const char *dir, const char *name, int *w, int *h, FILE **f) { /* the head of a picture; its dots come next */
    char at[260];
    snprintf(at, sizeof at, "%s/%s", dir, name);
    if (!(*f = fopen(at, "re"))) return 0;
    if (fscanf(*f, "P5 %d %d 255", w, h) == 2 && *w > 0 && *h > 0 && fgetc(*f) != EOF) return 1;
    fclose(*f);
    return 0;
}
/* From a small picture of the page. A ground that is not white belongs to the page, so then all of it counts. */
static area print_find(const uint8_t *dots, int w, int h, float pw, float ph) {
    enum { INK = 200, GROUND = 246 };
    int x0 = w, y0 = h, x1 = -1, y1 = -1, edge = 0;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        int v = dots[y * w + x];
        if (v < GROUND && (!x || !y || x == w - 1 || y == h - 1)) edge++;
        if (v >= INK) continue;
        x0 = x < x0 ? x : x0, x1 = x > x1 ? x : x1, y0 = y < y0 ? y : y0, y1 = y;
    }
    float k = pw / w, air = pw * .012f;
    if (edge > w + h) return (area){0, 0, pw, ph}; /* half of the way round */
    if (x1 < 0) return (area){0, 0, 0, 0};
    return (area){fmaxf(0, x0 * k - air), fmaxf(0, y0 * k - air), fminf(pw, (x1 + 1) * k + air), fminf(ph, (y1 + 1) * k + air)};
}
static int same_size(const printed *p, float w, float h) { return fabsf(p->w - w) < w * .01f && fabsf(p->h - h) < h * .01f; }
static int nothing(area a) { return a.x1 <= a.x0 || a.y1 <= a.y0; }
static int sample_page(int pages, int i) { return pages <= SAMPLES ? i : ((i / 2) * (pages - 2) / (SAMPLES / 2 - 1) & ~1) | (i & 1); } /* pairs, spread over the book */
static int up(const void *a, const void *b) { float x = *(const float *)a, y = *(const float *)b; return (x > y) - (x < y); }

/* One cut for the whole book, so that the letters are as large on every page. The most far-reaching page of every five does not count: it may have a figure in the margin, and
 * is shown with more around it (cut_for). Odd and even pages may lie further left or right, but are equally wide. */
static void cut_find(books *n) {
    open_book *b = &n->b;
    kept_cut *c = &n->k.h.cut;
    int all = b->pages < SAMPLES ? b->pages : SAMPLES, best = 0;
    printed size = {0};
    for (int i = 0; i < all; i++) {
        const printed *p = &b->box[sample_page(b->pages, i)];
        int like = 0;
        for (int j = 0; j < all; j++) like += same_size(&b->box[sample_page(b->pages, j)], p->w, p->h);
        if (like > best) best = like, size = *p;
    }
    kept_cut found = {size.w, size.h, {{0, 0, size.w, size.h}, {0, 0, size.w, size.h}}};
    for (int side = 0; side < 2; side++) {
        float v[4][SAMPLES];
        int m = 0;
        for (int both = 0; both < 2 && m < 3; both++) for (int i = m = 0; i < all; i++) { /* a side with fewer than three pages takes those of both */
            int page = sample_page(b->pages, i);
            const printed *p = &b->box[page];
            if ((!both && (page & 1) != side) || nothing(p->a) || !same_size(p, size.w, size.h)) continue;
            v[0][m] = p->a.x0, v[1][m] = p->a.y0, v[2][m] = -p->a.x1, v[3][m++] = -p->a.y1;
        }
        if (!m) continue;
        for (int k = 0; k < 4; k++) qsort(v[k], (size_t)m, sizeof(float), up);
        found.side[side] = (area){v[0][m / 5], v[1][m / 5], -v[2][m / 5], -v[3][m / 5]};
    }
    area *a = found.side, *o = a + 1;
    a->y0 = o->y0 = fminf(a->y0, o->y0), a->y1 = o->y1 = fmaxf(a->y1, o->y1);
    float wide = fmaxf(a->x1 - a->x0, o->x1 - o->x0);
    for (int side = 0; side < 2; side++) {
        area *s = &found.side[side];
        s->x0 = fmaxf(0, fminf((s->x0 + s->x1 - wide) / 2, size.w - wide)), s->x1 = s->x0 + wide;
    }
    *c = found, n->unsaved |= 1, b->shape++;
}
/* The part of this page that is shown. */
static area cut_for(const books *n, int page) {
    const printed *p = &n->b.box[page];
    const kept_cut *c = &n->k.h.cut;
    area own = nothing(p->a) ? (area){p->w / 2, p->h / 2, p->w / 2, p->h / 2} : p->a;
    if (c->w > 0 && same_size(p, c->w, c->h)) {
        area a = c->side[page & 1];
        float more = p->w * .01f;
        if (nothing(p->a) || (own.x0 > a.x0 - more && own.y0 > a.y0 - more && own.x1 < a.x1 + more && own.y1 < a.y1 + more)) return a;
        return (area){fminf(a.x0, own.x0), fminf(a.y0, own.y0), fmaxf(a.x1, own.x1), fmaxf(a.y1, own.y1)};
    }
    float w = fmaxf(0, p->w * .6f - (own.x1 - own.x0)) / 2, h = fmaxf(0, p->h * .6f - (own.y1 - own.y0)) / 2; /* a title alone on a page is not blown up */
    return (area){fmaxf(0, own.x0 - w), fmaxf(0, own.y0 - h), fminf(p->w, own.x1 + w), fminf(p->h, own.y1 + h)};
}

/* ---- sheets ---- */

static int here(const open_book *b, const sheet *s, int page) { return s->page == page && s->drawn && (s->shape == b->shape || s == b->shown); } /* what he sees stays as it is, also when a better cut is known now */
sheet *book_sheet(books *n, int page) {
    for (int i = 0; i < SHEETS_KEPT; i++) if (here(&n->b, &n->b.sheet[i], page)) return &n->b.sheet[i];
    return 0;
}
static sheet *sheet_free(open_book *b) { /* the one that is furthest from where he is */
    sheet *best = 0;
    int far = -1;
    for (int i = 0; i < SHEETS_KEPT; i++) {
        sheet *s = &b->sheet[i];
        int d = s->page < 0 || !here(b, s, s->page) ? 1 << 30 : abs(2 * (s->page - b->page) - b->way);
        if (s != b->shown && d > far) best = s, far = d;
    }
    best->page = -1, best->drawn = best->bad = best->read = best->words = best->pictures = 0, best->rich = (box){0, 0, 0, 0};
    return best;
}
static void lay(const books *n, sheet *s, int page) {
    const open_book *b = &n->b;
    if (b->flows) { s->s = 1, s->x = s->y = 0, s->at = (box){0, 0, b->w, b->h}; return; }
    area a = cut_for(n, page);
    float w = a.x1 - a.x0, h = a.y1 - a.y0;
    s->s = fminf(b->w / w, b->h / h);
    int pw = (int)lroundf(w * s->s), ph = (int)lroundf(h * s->s);
    if (pw > b->w) pw = b->w;
    if (ph > b->h) ph = b->h;
    s->at = (box){(b->w - pw) / 2, (b->h - ph) / 2, pw, ph};
    s->x = s->at.x - (int)lroundf(a.x0 * s->s), s->y = s->at.y - (int)lroundf(a.y0 * s->s);
}
box book_box(const sheet *s, area a) {
    int x0 = (int)floorf(a.x0 * s->s) + s->x, y0 = (int)floorf(a.y0 * s->s) + s->y;
    return (box){x0, y0, (int)ceilf(a.x1 * s->s) + s->x - x0, (int)ceilf(a.y1 * s->s) + s->y - y0};
}
/* Letters have grey only at their edges. Where most dots of a small square are in between, there is a photo or a tinted ground. */
static box rich_find(const sheet *s) {
    box all = {0, 0, 0, 0};
    int many = 0;
    for (int y = 0; y + BLOCK <= s->at.h; y += BLOCK) for (int x = 0; x + BLOCK <= s->at.w; x += BLOCK) {
        int grey = 0;
        for (int j = 0; j < BLOCK; j += 2) for (int i = 0; i < BLOCK; i += 2) { int v = s->dots[(y + j) * s->at.w + x + i]; grey += v > 16 && v < 239; }
        if (grey * 5 >= BLOCK * BLOCK / 4 * 3) all = box_join(all, (box){s->at.x + x, s->at.y + y, BLOCK, BLOCK}), many++;
    }
    return many >= 4 ? all : (box){0, 0, 0, 0};
}
static int dots_read(books *n, sheet *s) {
    FILE *f;
    int w, h;
    if (!in_page(n->e.dir, "page.pgm", &w, &h, &f)) return 0;
    size_t all = (size_t)w * (size_t)h;
    int good = w == s->at.w && h == s->at.h && fread(s->dots, 1, all, f) == all;
    fclose(f);
    if (good) s->rich = rich_find(s);
    return good;
}
static void words_read(books *n, sheet *s) {
    char at[260], line[1200];
    int used = 0;
    snprintf(at, sizeof at, "%s/words.txt", n->e.dir);
    FILE *f = fopen(at, "re");
    s->words = s->pictures = 0, s->read = 1;
    while (f && fgets(line, sizeof line, f)) {
        page_word w = {.at = used};
        int from = 0;
        if (sscanf(line, "i %f %f %f %f", &w.a.x0, &w.a.y0, &w.a.x1, &w.a.y1) == 4) { if (s->pictures < PICTURES_MOST) s->picture[s->pictures++] = w.a; continue; }
        if (sscanf(line, "w %d %f %f %f %f%n", &w.line, &w.a.x0, &w.a.y0, &w.a.x1, &w.a.y1, &from) != 5 || line[from] != '\t') continue;
        int len = (int)strcspn(line + ++from, "\n");
        if (s->words == WORDS_MOST || used + len + 1 > LETTERS_MOST) break;
        memcpy(s->letters + used, line + from, (size_t)len), s->letters[used + len] = 0, used += len + 1;
        s->word[s->words++] = w;
    }
    if (f) fclose(f);
}

/* ---- questions and answers ---- */

static void watch(books *n) { if (n->watched == n->e.from) return; if (n->watched >= 0) ink_watch(n->a, n->watched, 0); if ((n->watched = n->e.from) >= 0) ink_watch(n->a, n->watched, 1); }
static void job(books *n, int what, int page, sheet *s, const char *question) {
    open_book *b = &n->b;
    b->job = what, b->job_page = page, b->job_sheet = s, b->job_shape = b->shape;
    if (!engine_ask(&n->e, now_ms(), question)) engine_stop(&n->e); /* then book_answers() hears that it has gone */
}
static void ask_open(books *n) {
    char q[200], at[260];
    if (!engine_start(&n->e)) { n->b.open = 0, book_fails(n, "Books can't start its reader."); return; }
    watch(n);
    const char *end = file_end(n->k.h.path);
    snprintf(at, sizeof at, "%s/book.%s", n->e.dir, end), unlink(at);
    if (symlink(n->k.h.path, at)) { n->b.open = 0, book_fails(n, "Storage is full. This file can't be opened."); return; }
    snprintf(q, sizeof q, "open\tbook.%s\t%d\t%d\t%d", end, n->b.w, n->b.h, LETTER);
    n->b.open = 1, job(n, JOB_OPEN, -1, 0, q);
}
static int want(books *n, int page) { /* what this page lacks. 1: asked */
    open_book *b = &n->b;
    char q[200];
    if (page < 0 || page >= b->pages) return 0;
    sheet *s = book_sheet(n, page);
    if (s && s->read) return 0;
    if (s) return snprintf(q, sizeof q, "words\t%d", page), job(n, JOB_WORDS, page, s, q), 1;
    if (!b->flows && !b->box[page].known) return snprintf(q, sizeof q, "box\t%d", page), job(n, JOB_BOX, page, 0, q), 1;
    s = sheet_free(b), lay(n, s, page);
    snprintf(q, sizeof q, "draw\t%d\t%.5f\t%d\t%d\t%d\t%d", page, (double)s->s, s->at.x - s->x, s->at.y - s->y, s->at.w, s->at.h);
    return job(n, JOB_DRAW, page, s, q), 1;
}
static void next(books *n) {
    open_book *b = &n->b;
    char q[60];
    if (b->open != 2 || b->job || want(n, b->page)) return;
    if (!b->flows && !(n->k.h.cut.w > 0)) {
        for (int all = b->pages < SAMPLES ? b->pages : SAMPLES; b->sample < all; b->sample++) {
            int page = sample_page(b->pages, b->sample);
            if (!b->box[page].known) { snprintf(q, sizeof q, "box\t%d", page), job(n, JOB_BOX, page, 0, q); return; }
        }
        cut_find(n);
    }
    if (!want(n, b->page + b->way)) want(n, b->page - b->way);
}
static void bad_page(books *n, int page, sheet *s) { /* it is shown as such; the others are not harmed */
    if (!s) s = sheet_free(&n->b);
    s->page = page, s->drawn = s->bad = s->read = 1, s->shape = n->b.shape, s->at = (box){0, 0, 0, 0};
}
static void opened(books *n, char *line) {
    open_book *b = &n->b;
    char *f[5] = {0};
    int again = b->pages;
    for (int i = 0; line && i < 5; i++) { f[i] = line, line = strchr(line, '\t'); if (line) *line++ = 0; }
    b->pages = f[1] ? atoi(f[1]) : 0, b->flows = f[2] && *f[2] == '1';
    if (b->pages < 1) { b->open = 0, book_fails(n, "This file can't be opened. It may be damaged."); return; }
    if (again != b->pages || !b->box) {
        free(b->box), b->sample = 0;
        if (!(b->box = calloc((size_t)b->pages, sizeof *b->box))) { b->open = 0, book_fails(n, "There isn't enough memory for this file."); return; }
    }
    if (b->flows && f[3] && *f[3]) snprintf(n->k.h.title, sizeof n->k.h.title, "%.199s", f[3]); /* a PDF's own title is mostly what some program left there; its name is what he knows */
    if (b->flows && f[4]) snprintf(n->k.h.author, sizeof n->k.h.author, "%.119s", f[4]);
    if (!n->k.h.title[0] || !b->flows) file_title(n->k.h.path, n->k.h.title, sizeof n->k.h.title);
    kept_fit(&n->k.h, b->pages), b->page = n->k.h.page, b->open = 2, n->unsaved |= 1;
}
static void looks(books *n) { /* the kind of the file is known now, and with it what he chose for the last one like it */
    const printed *p = &n->b.box[n->b.page];
    n->kind = n->b.flows ? "text" : p->w > p->h ? "slides" : "pages";
    if (!n->k.h.looked) kept_kind_load(n->own, n->kind, &n->k.h.look), n->k.h.looked = 1;
    if (n->k.h.look.turned && n->b.w < n->b.h) {
        n->b.w = WIRE_H, n->b.h = WIRE_W;
        if (n->b.flows) ask_open(n);
    }
}
static void answered(books *n, char *line) {
    open_book *b = &n->b;
    sheet *s = b->job_sheet;
    int what = b->job, page = b->job_page, good = !strncmp(line, "ok", 2);
    b->job = JOB_NONE;
    if (what == JOB_OPEN) {
        if (good) opened(n, line);
        else b->open = 0, book_fails(n, strstr(line, "password") ? "This file is locked with a password." : "This file can't be opened. It may be damaged.");
    }
    if (what == JOB_BOX) {
        printed *p = &b->box[page];
        uint8_t small[240 * 960];
        FILE *f;
        int w, h, there = good && sscanf(line, "ok %f %f", &p->w, &p->h) == 2 && p->w > 0 && p->h > 0;
        if (there && in_page(n->e.dir, "box.pgm", &w, &h, &f)) { if ((size_t)w * (size_t)h <= sizeof small && fread(small, 1, (size_t)w * (size_t)h, f) == (size_t)w * (size_t)h) p->a = print_find(small, w, h, p->w, p->h); fclose(f); }
        if (!there) p->w = WIRE_W, p->h = WIRE_H; /* it will not be drawn either */
        p->known = 1;
    }
    if (what == JOB_DRAW && b->job_shape == b->shape) {
        if (good && dots_read(n, s)) s->page = page, s->shape = b->shape, s->drawn = 1;
        else bad_page(n, page, s);
    }
    if (what == JOB_WORDS && s->page == page) { if (good) words_read(n, s); else s->read = 1; }
    if (b->open == 2 && !n->kind && (b->flows || b->box[b->page].known)) looks(n);
}
static void gone(books *n) { /* MuPDF broke, or was stopped because it took too long. Once more; then the page is given up, not the book */
    open_book *b = &n->b;
    int what = b->job, page = b->job_page;
    b->job = JOB_NONE;
    b->fails = b->fail_page == page ? b->fails + 1 : 1, b->fail_page = page;
    if (what == JOB_OPEN && b->fails > 1) { b->open = 0, book_fails(n, "This file can't be opened. It may be damaged."); return; }
    ask_open(n);
    if (b->fails < 2 || page < 0) return;
    if (what == JOB_WORDS && b->job_sheet) for (int i = 0; i < SHEETS_KEPT; i++) if (b->sheet[i].page == page) b->sheet[i].read = 1;
    if (what == JOB_BOX || what == JOB_DRAW) b->box[page].known = 1, b->box[page].w = b->box[page].h = 1, bad_page(n, page, 0);
}
static void shows(books *n) { /* the page he wants is there: from now on he sees it */
    open_book *b = &n->b;
    sheet *s = b->open == 2 && n->kind ? book_sheet(n, b->page) : 0;
    if (s && s != b->shown) b->shown = s, book_there(n);
}
void book_answers(books *n) {
    char line[2048];
    for (int got; n->b.job && (got = engine_answer(&n->e, line, sizeof line));) {
        sheet *s = n->b.job_sheet;
        int words = n->b.job == JOB_WORDS;
        if (got > 0) answered(n, line); else gone(n);
        shows(n);
        if (words && s == n->b.shown) book_there(n);
        next(n);
    }
    watch(n);
}

/* ---- what the app asks for ---- */

void book_close(books *n) {
    open_book *b = &n->b;
    if (n->e.asked) engine_stop(&n->e), watch(n);
    free(b->box);
    for (int i = 0; i < SHEETS_KEPT; i++) b->sheet[i].page = -1;
    b->open = b->pages = b->job = b->sample = b->fails = 0, b->box = 0, b->shown = 0, b->fail_page = -2, n->kind = 0;
}
void book_open(books *n, const char *path) {
    struct stat s;
    book_close(n);
    n->b.w = WIRE_W, n->b.h = WIRE_H, n->b.way = 1, n->b.shape++;
    kept_load(&n->k, n->own, n->before, path);
    n->unsaved = 0, n->k.h.opened = time(0), n->k.h.size = n->disk_size = stat(path, &s) ? 0 : s.st_size, n->disk_time = n->disk_size ? s.st_mtime : 0, n->k.h.print = kept_print(path);
    if (!n->k.h.print) { book_fails(n, "This file can't be read."); return; }
    ask_open(n);
}
void book_go(books *n, int page) {
    open_book *b = &n->b;
    if (b->open != 2 || page < 0 || page >= b->pages || page == b->page) return;
    b->way = page > b->page ? 1 : -1, b->page = page;
    kept_share(&n->k.h, page, b->pages), n->unsaved |= 1;
    shows(n), next(n);
}
void book_shape(books *n) {
    open_book *b = &n->b;
    int w = n->k.h.look.turned ? WIRE_H : WIRE_W;
    if (b->w == w) return;
    b->w = w, b->h = WIRE_W + WIRE_H - w, b->shape++, b->shown = 0;
    if (b->flows) { if (b->job) engine_stop(&n->e); b->job = JOB_NONE, ask_open(n), watch(n); }
    else next(n);
}
void book_waits(books *n, double ms) {
    for (double end = now_ms() + ms, left; n->b.open && !(n->b.shown && n->b.shown->page == n->b.page && n->b.shown->read) && (left = end - now_ms()) > 0;) {
        struct pollfd p = {n->e.from, POLLIN, 0};
        if (n->b.job && n->e.from >= 0 && poll(&p, 1, (int)left + 1) <= 0) return;
        if (!n->b.job) { next(n); if (!n->b.job) return; }
        book_answers(n);
    }
}
