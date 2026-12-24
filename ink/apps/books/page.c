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

enum { SAMPLES = 12, BLOCK = 16, PARTS = 40, OVERLAP = 60, STRIP_MS = 100 }; /* OVERLAP: rows that two screens of a column have in common. STRIP_MS: so long the paper waits for a page */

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
/* Two columns: a white strip near the middle, almost half as high as what is printed, with ink at both sides nearly all along it. */
static area gap_find(const uint8_t *dots, int w, int h, area print, float k, float *foot) {
    enum { INK = 200, WIDE = 3, BAND = 8 };
    int x0 = (int)(print.x0 / k), x1 = (int)(print.x1 / k), y0 = (int)(print.y0 / k), y1 = (int)(print.y1 / k), best = 0, bx = 0, by = 0;
    x1 = x1 > w ? w : x1, y1 = y1 > h ? h : y1;
#define INKED(x, y) (dots[(y) * w + (x)] < INK)
    for (int x = x0 + (x1 - x0) * 3 / 10; x < x0 + (x1 - x0) * 7 / 10 - WIDE; x++) for (int y = y0, run = 0; y < y1; y++) {
        run = INKED(x, y) || INKED(x + 1, y) || INKED(x + 2, y) ? 0 : run + 1;
        if (run > best) best = run, bx = x, by = y - run + 1;
    }
    if (best * 20 < (y1 - y0) * 9 || y1 <= y0) return (area){0, 0, 0, 0};
    int both = 0, bands = 0, l = bx, r = bx + WIDE;
    for (int y = by; y + BAND <= by + best; y += BAND, bands++) {
        int left = 0, right = 0;
        for (int j = y; j < y + BAND; j++) { for (int x = x0; x < bx; x++) left |= INKED(x, j); for (int x = bx + WIDE; x < x1; x++) right |= INKED(x, j); }
        both += left && right;
    }
    if (!bands || both * 10 < bands * 7) return (area){0, 0, 0, 0};
    for (int more = 1; more && l > x0; l -= more) for (int y = by; more && y < by + best; y++) more = !INKED(l - 1, y);
    for (int more = 1; more && r < x1; r += more) for (int y = by; more && y < by + best; y++) more = !INKED(r, y);
    int end = by + best, below = 0;
    for (int blank = 1; blank && end > by; end -= blank) for (int x = x0; blank && x < x1; x++) blank = !INKED(x, end - 1);
    for (int y = end; y < y1; y++) { int inked = 0; for (int x = x0; x < x1; x++) inked |= INKED(x, y); below += inked; }
#undef INKED
    *foot = below * 30 > h ? print.y1 : (end + 1) * k; /* less than that is a page number */
    return (area){l * k, by * k, r * k, (end + 1) * k};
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

/* ---- the parts of a page ---- */

static int rows_of(const books *n, int page) { int gap = n->b.flows ? 0 : GAP; return n->b.slot[page + 1] - n->b.slot[page] - gap; } /* scrolling: of the page alone */
int page_of_row(const books *n, int row) {
    int a = 0, b = n->b.pages;
    while (b - a > 1) { int m = (a + b) / 2; if (n->b.slot[m] <= row) a = m; else b = m; }
    return a;
}
/* The screens of one column (or of a title above both), from top to foot. The last one ends where the column ends. */
static int screens(const books *n, area c, area *out, int many) {
    float w = c.x1 - c.x0, high = w * n->b.h / n->b.w, on = high - OVERLAP * w / n->b.w;
    if (w <= 0 || c.y1 <= c.y0) return many;
    for (float y = c.y0; many < PARTS; y += on) {
        int last = y + high >= c.y1 - 1;
        float from = last && y > c.y0 ? c.y1 - high : y;
        out[many++] = (area){c.x0, from, c.x1, last ? c.y1 : from + high};
        if (last) break;
    }
    return many;
}
static int parts_of(const books *n, int page, area out[PARTS]) { /* out in points of the page */
    const open_book *b = &n->b;
    const printed *p = &b->box[page];
    if (book_zoomed(n) && page == b->page) return out[0] = b->zoom, 1;
    if (b->flows) return out[0] = (area){0, 0, b->w, b->h}, 1;
    area a = cut_for(n, page), g = p->gap;
    if (!n->k.h.look.columns) return out[0] = a, 1;
    if (g.x1 <= g.x0) return screens(n, a, out, 0);
    float air = p->w * .008f, small = p->h * .05f;
    int many = 0;
    if (g.y0 - p->a.y0 > small) many = screens(n, (area){a.x0, a.y0, a.x1, g.y0 + air}, out, many); else g.y0 = a.y0;
    many = screens(n, (area){a.x0, g.y0, g.x0 + air, g.y1}, out, many), many = screens(n, (area){g.x1 - air, g.y0, a.x1, g.y1}, out, many);
    return p->foot > g.y1 ? screens(n, (area){a.x0, g.y1, a.x1, p->foot}, out, many) : many;
}
int book_parts(const books *n, int page) {
    area a[PARTS];
    return book_scrolls(n) ? (rows_of(n, page) + n->b.h - 1) / n->b.h : n->b.flows || n->b.box[page].known ? parts_of(n, page, a) : 1;
}
double book_part(const books *n) {
    const open_book *b = &n->b;
    if (book_scrolls(n)) { int page = page_of_row(n, b->top); return fmin(.999, (double)(b->top - b->slot[page]) / (b->slot[page + 1] - b->slot[page])); }
    return b->part > 0 ? (double)b->part / book_parts(n, b->page) : 0;
}
static void part_settle(books *n) { /* see LAST_PART */
    open_book *b = &n->b;
    if (!b->part || (!b->flows && !b->box[b->page].known)) return;
    int all = book_parts(n, b->page), was = b->part;
    if (was == KEPT_PART) b->part = (int)((n->k.h.share * b->pages - b->page) * all + .01);
    if (b->part < 0 || b->part >= all) b->part = all - 1;
    if (was != b->part) kept_share(&n->k.h, b->page, book_part(n), b->pages);
}
int book_next(const books *n, int way, int *page, int *part) {
    *page = n->b.page, *part = (n->b.part > 0 ? n->b.part : 0) + way;
    if (book_zoomed(n) || *part < 0 || *part >= book_parts(n, *page)) *page += way, *part = way > 0 ? 0 : LAST_PART;
    return *page >= 0 && *page < n->b.pages;
}

/* ---- sheets ---- */

/* What he sees stays as it is, also when a better cut is known now. */
static int here(const open_book *b, const sheet *s, int page, int part) { return s->page == page && s->part == part && s->drawn && s->view == b->view && (s->shape == b->shape || s == b->shown); }
sheet *book_sheet(books *n, int page, int part) {
    if (part < 0) part = book_parts(n, page) - 1;
    for (int i = 0; i < SHEETS_KEPT; i++) if (here(&n->b, &n->b.sheet[i], page, part)) return &n->b.sheet[i];
    return 0;
}
sheet *book_at(books *n, int row) {
    if (!n->b.slot || row < 0 || row >= n->b.slot[n->b.pages]) return 0;
    int page = page_of_row(n, row), part = (row - n->b.slot[page]) / n->b.h;
    return part < book_parts(n, page) ? book_sheet(n, page, part) : 0;
}
static int distance(const books *n, const sheet *s) { /* from what he sees. What lies ahead of him is nearer */
    const open_book *b = &n->b;
    if (book_scrolls(n) && s->at.y < b->to && s->at.y + s->at.h > b->from) return 0;
    int d = book_scrolls(n) ? (s->at.y + s->at.h / 2 - (b->from + b->to) / 2) / 64 : 64 * (s->page - b->page) + s->part - b->part;
    return d * b->way >= 0 ? abs(d) : 4 * abs(d);
}
static sheet *sheet_free(books *n, const sheet *new) { /* the one that is furthest from where he is; 0: all are as near as the new one. Without that two that do not both fit would push each other out for ever */
    open_book *b = &n->b;
    sheet *best = 0;
    int far = -1;
    for (int i = 0; i < SHEETS_KEPT; i++) {
        sheet *s = &b->sheet[i];
        int d = s->page < 0 || !here(b, s, s->page, s->part) ? 1 << 30 : distance(n, s);
        if (s != b->shown && d > far) best = s, far = d;
    }
    if (new && far <= distance(n, new)) return 0;
    best->page = -1, best->drawn = best->bad = best->read = best->words = best->pictures = best->links = 0, best->rich = (box){0, 0, 0, 0};
    return best;
}
static void lay(const books *n, sheet *s, int page, int part) {
    const open_book *b = &n->b;
    area all[PARTS];
    int high = b->h, top = 0;
    s->part = part, s->view = b->view;
    if (book_scrolls(n)) all[0] = b->flows ? (area){0, 0, b->w, b->h} : cut_for(n, page), high = b->flows ? b->h : rows_of(n, page), top = b->slot[page], part = 0;
    else parts_of(n, page, all);
    area a = all[part];
    float w = a.x1 - a.x0, h = a.y1 - a.y0;
    s->s = b->flows ? 1 : fminf(b->w / w, high / h);
    int pw = (int)lroundf(w * s->s), ph = (int)lroundf(h * s->s);
    if (pw > b->w) pw = b->w;
    if (ph > high) ph = high;
    s->at = (box){(b->w - pw) / 2, top + (high - ph) / 2, pw, ph};
    if (book_scrolls(n) && b->flows) s->at.y -= b->edge;
    s->x = s->at.x - (int)lroundf(a.x0 * s->s), s->y = s->at.y - (int)lroundf(a.y0 * s->s);
    if (book_scrolls(n)) { int from = b->slot[page] + s->part * b->h, end = b->slot[page] + rows_of(n, page); s->at = box_cut(s->at, (box){0, from, b->w, (from + b->h < end ? from + b->h : end) - from}); }
}
static void top_to(open_book *b, int row) { int last = b->slot[b->pages] - b->h; row = row > last ? last : row, b->top = b->from = row < 0 ? 0 : row, b->to = b->top + b->h; } /* where he will see the paper first */
/* He turns a paper: what stands at its top stays there. A page of a PDF only gets larger or smaller, so the same part of it does. A text breaks anew, and MuPDF looks for the first
 * words he saw. As long as he does not scroll these stay the same, so turning to and fro leads back to the same row. */
static void place_keep(books *n) {
    open_book *b = &n->b;
    if (!b->slot || b->laid || b->top == b->kept_top) return;
    int page = page_of_row(n, b->top);
    b->kept_top = b->top, b->deep = (double)(b->top - b->slot[page]) / rows_of(n, page), b->again[0] = 0;
    for (int i = page; b->flows && i < b->pages && i < page + 2 && !b->again[0]; i++) {
        const sheet *s = book_sheet(n, i, 0);
        for (int k = 0; s && s->read && k < s->words && !b->again[0]; k++) {
            int y = book_box(s, s->word[k].a).y;
            if (y >= b->top) b->again_off = y - b->top, run_text(s, (run){k, k + AGAIN_WORDS - 1}, b->again, sizeof b->again);
        }
    }
}
static void place_found(books *n) { /* the hit nearest to where these words should be */
    open_book *b = &n->b;
    char at[260], line[1200];
    int best = -1;
    snprintf(at, sizeof at, "%s/find.txt", n->e.dir);
    FILE *f = fopen(at, "re");
    while (f && fgets(line, sizeof line, f)) if (best < 0 || abs(atoi(line) - b->page) < abs(best - b->page)) best = atoi(line);
    if (f) fclose(f);
    b->placing = best >= 0 && best < b->pages ? 2 : 0;
    if (b->placing) b->page = best, top_to(b, b->slot[best]);
}
/* Scrolling: every page gets the height of the common cut at the full width, so nothing moves later. A page with a figure in the margin is laid into its place a little smaller. */
static void slots_make(books *n) {
    open_book *b = &n->b;
    const kept_cut *c = &n->k.h.cut;
    int *slot = realloc(b->slot, sizeof *slot * ((size_t)b->pages + 1));
    if (!slot) { b->open = 0, book_fails(n, "There isn't enough memory for this file."); return; }
    b->slot = slot, slot[0] = 0;
    for (int i = 0; i < b->pages; i++) {
        const printed *p = &b->box[i];
        float h = b->flows ? b->h - 2 * b->edge : c->w > 0 && same_size(p, c->w, c->h) ? b->w * (c->side[0].y1 - c->side[0].y0) / (c->side[0].x1 - c->side[0].x0) : b->w * p->h / p->w;
        slot[i + 1] = slot[i] + (int)fmaxf(8, fminf(h, 20.f * WIRE_H * b->w / WIRE_W)) + (b->flows ? 0 : GAP);
    }
    b->laid = 1, b->want_lo = b->want_hi = 0;
    top_to(b, slot[b->page] + (int)(n->k.h.share * b->pages > b->page ? (n->k.h.share * b->pages - b->page) * (slot[b->page + 1] - slot[b->page]) : 0));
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
    s->words = s->pictures = s->links = 0, s->read = 1;
    while (f && fgets(line, sizeof line, f)) {
        page_word w = {.at = used};
        int from = 0;
        if (sscanf(line, "i %f %f %f %f", &w.a.x0, &w.a.y0, &w.a.x1, &w.a.y1) == 4) { if (s->pictures < PICTURES_MOST) s->picture[s->pictures++] = w.a; continue; }
        if (sscanf(line, "l %f %f %f %f", &w.a.x0, &w.a.y0, &w.a.x1, &w.a.y1) == 4) { if (s->links < LINKS_MOST) s->link[s->links++] = w.a; continue; }
        if (sscanf(line, "w %d %f %f %f %f%n", &w.line, &w.a.x0, &w.a.y0, &w.a.x1, &w.a.y1, &from) != 5 || line[from] != '\t') continue;
        int len = (int)strcspn(line + ++from, "\n");
        if (s->words == WORDS_MOST || used + len + 1 > LETTERS_MOST) break;
        memcpy(s->letters + used, line + from, (size_t)len), s->letters[used + len] = 0, used += len + 1;
        s->word[s->words++] = w;
    }
    if (f) fclose(f);
}
static int words_copied(books *n, sheet *s) { /* another part of the same page has them already */
    for (int i = 0; i < SHEETS_KEPT; i++) {
        const sheet *o = &n->b.sheet[i];
        if (o == s || o->page != s->page || !o->read || o->bad || !o->drawn) continue;
        if (n->b.flows && o->view != s->view) continue;
        s->words = o->words, s->pictures = o->pictures, s->links = o->links, s->read = 1;
        memcpy(s->word, o->word, sizeof *s->word * (size_t)o->words), memcpy(s->letters, o->letters, LETTERS_MOST), memcpy(s->picture, o->picture, sizeof s->picture), memcpy(s->link, o->link, sizeof s->link);
        return 1;
    }
    return 0;
}

/* ---- questions and answers ---- */

static void screen_shape(books *n) { open_book *b = &n->b; box all = wire_page(n->k.h.look.turned); b->w = all.w, b->h = all.h; }

static void watch(books *n) { if (n->watched == n->e.from) return; if (n->watched >= 0) ink_watch(n->a, n->watched, 0); if ((n->watched = n->e.from) >= 0) ink_watch(n->a, n->watched, 1); }
static void job(books *n, int what, int page, sheet *s, const char *question) {
    open_book *b = &n->b;
    b->job = what, b->job_page = page, b->job_sheet = s, b->job_shape = b->shape;
    if (!engine_ask(&n->e, now_ms(), question)) engine_stop(&n->e); /* then book_answers() hears that it has gone */
}
/* How a file that flows looks. A web page or a novel brings its own style; what he chose goes over it. MuPDF hyphenates when the file says its language. */
static void style_write(books *n) {
    static const char *const spacing[] = {"", "1.2", "1.4", "1.6", "1.8"};
    static const float edge[][2] = {{3, 2}, {1.5f, 1}, {3, 3.5f}}; /* normal, narrow, wide: above and below, at the sides, in letters */
    const kept_look *l = &n->k.h.look;
    const float *e = edge[l->margins % 3];
    char at[260];
    snprintf(at, sizeof at, "%s/style.css", n->e.dir);
    n->b.edge = (int)(e[0] * kept_sizes[SIZE_USUAL + l->size]);
    FILE *f = fopen(at, "we");
    if (!f) return; /* then it looks as the file wants it */
    fprintf(f, "@page { margin: %gem %gem !important; }\np { hyphens: auto; }\n", (double)e[0], (double)e[1]);
    if (l->spacing) fprintf(f, "* { line-height: %s !important; }\n", spacing[l->spacing % 5]);
    if (l->font == 2) { const char *dir = getenv("INK_FONTS"); for (int bold = 0; bold < 2; bold++) fprintf(f, "@font-face { font-family: chosen; font-weight: %s; src: url(\"%s/Inter-%s.ttf\"); }\n", bold ? "bold" : "normal", dir && *dir ? dir : "/usr/share/fonts/inkwell", bold ? "SemiBold" : "Regular"); }
    if (l->font) fprintf(f, "* { font-family: %s !important; }\npre, code, tt, kbd, samp { font-family: monospace !important; }\n", l->font == 2 ? "chosen" : "serif");
    fclose(f);
}
static void ask_open(books *n) {
    char q[200], at[260];
    if (!engine_start(&n->e)) { n->b.open = 0, book_fails(n, "Books can't start its reader."); return; }
    watch(n);
    const char *end = file_end(n->k.h.path);
    snprintf(at, sizeof at, "%s/book.%s", n->e.dir, end), unlink(at);
    if (symlink(n->k.h.path, at)) { n->b.open = 0, book_fails(n, "Storage is full. This file can't be opened."); return; }
    style_write(n), snprintf(q, sizeof q, "open\tbook.%s\t%d\t%d\t%d\t%d", end, n->b.w, n->b.h, kept_sizes[SIZE_USUAL + n->k.h.look.size], n->b.edge);
    n->b.open = 1, job(n, JOB_OPEN, -1, 0, q);
}
static int want_dots(books *n, int page, int part) { /* 1: asked, because they are missing */
    open_book *b = &n->b;
    char q[200];
    if (page < 0 || page >= b->pages) return 0;
    if (!b->flows && !b->box[page].known) return snprintf(q, sizeof q, "box\t%d", page), job(n, JOB_BOX, page, 0, q), 1;
    if (part < 0) part = book_parts(n, page) - 1;
    if (book_sheet(n, page, part)) return 0;
    sheet new = {.page = page}, *s;
    lay(n, &new, page, part);
    if (!(s = sheet_free(n, &new))) return 0;
    lay(n, s, page, part);
    if (box_empty(s->at)) return s->page = page, s->drawn = s->read = 1, s->shape = b->shape, 0; /* the page is smaller than its place */
    snprintf(q, sizeof q, "draw\t%d\t%.5f\t%d\t%d\t%d\t%d", page, (double)s->s, s->at.x - s->x, s->at.y - s->y, s->at.w, s->at.h);
    return job(n, JOB_DRAW, page, s, q), 1;
}
static int want_words(books *n, sheet *s) {
    char q[40];
    if (!s || s->read || words_copied(n, s)) return 0;
    return snprintf(q, sizeof q, "words\t%d", s->page), job(n, JOB_WORDS, s->page, s, q), 1;
}
static int want(books *n, int page, int part) { return want_dots(n, page, part) || (page >= 0 && page < n->b.pages && want_words(n, book_sheet(n, page, part))); }
static int marked_page(const books *n, int page) { /* its words are needed to show his highlights */
    for (int i = 0; i < n->k.marks; i++) if (n->k.mark[i].kind == MARK_PASSAGE && abs(kept_page(&n->k.h, n->k.mark[i].at) - page) <= (n->b.flows ? 2 : 0)) return 1;
    return n->sought && page == n->b.page;
}
static int want_rows(books *n) { /* first what Ink wants, then two screens on, half a screen back; and the words when all dots are there */
    const open_book *b = &n->b;
    int from[] = {b->from, b->way > 0 ? b->to : b->from - 2 * b->h, b->way > 0 ? b->from - b->h / 2 : b->to}, to[] = {b->to, b->way > 0 ? b->to + 2 * b->h : b->from, b->way > 0 ? b->from : b->to + b->h / 2};
    for (int words = 0; words < 2; words++) for (int i = 0; i < 3; i++) {
        if (words && b->shown && want_words(n, b->shown)) return 1; /* he holds a word there */
        for (int row = from[i] < 0 ? 0 : from[i], end = to[i] < b->slot[b->pages] ? to[i] : b->slot[b->pages]; row < end;) {
            int page = page_of_row(n, row), part = (row - b->slot[page]) / b->h, parts = book_parts(n, page);
            if (part < parts && !words && want_dots(n, page, part)) return 1;
            if (part < parts && (words || marked_page(n, page)) && want_words(n, book_sheet(n, page, part))) return 1;
            row = part + 1 < parts ? b->slot[page] + (part + 1) * b->h : b->slot[page + 1];
        }
    }
    return 0;
}
static int want_lists(books *n) {
    open_book *b = &n->b;
    char q[250];
    if (b->todo & ASK_LINK && b->shown) return snprintf(q, sizeof q, "link\t%d\t%d\t%d", b->shown->page, b->link, b->link_note), job(n, JOB_LINK, b->shown->page, 0, q), 1;
    if (b->todo & ASK_FIND) return snprintf(q, sizeof q, "find\t%d\t%s", n->find.next, n->find.text), job(n, JOB_FIND, n->find.next, 0, q), 1;
    if (b->todo & ASK_TEXT && !n->sends.to && !(b->todo & ASK_CHAPTERS)) sends_range(n);
    if (b->todo & ASK_TEXT && n->sends.to) return snprintf(q, sizeof q, "text\t%d\t%d", n->sends.next, n->sends.to), job(n, JOB_TEXT, n->sends.next, 0, q), 1;
    return 0;
}
static void next(books *n) {
    open_book *b = &n->b;
    char q[60], at[250];
    int page, part;
    if (b->open != 2 || b->job) return;
    if (b->placing == 1 && b->slot) { snprintf(at, sizeof at, "find\t%d\t%s", b->page > 4 ? b->page - 4 : 0, b->again), job(n, JOB_PLACE, b->page, 0, at); return; }
    if (b->placing == 2 && want(n, b->page, 0)) return;
    int samples = !b->flows && !(n->k.h.cut.w > 0);
    if (!book_scrolls(n)) { part_settle(n); if (want(n, b->page, b->part)) return; }
    else if (n->kind && !samples && !b->slot && b->todo & ASK_SIZES) { job(n, JOB_SIZES, -1, 0, "sizes"); return; }
    else if (b->slot && !b->laid && n->waits && want_words(n, b->shown)) return;
    else if (b->slot && want_rows(n)) return;
    else if (!n->kind && want(n, b->page, 0)) return; /* its size says what kind of file it is */
    if (want_lists(n)) return;
    if (samples) {
        for (int all = b->pages < SAMPLES ? b->pages : SAMPLES; b->sample < all; b->sample++) {
            page = sample_page(b->pages, b->sample);
            if (!b->box[page].known) { snprintf(q, sizeof q, "box\t%d", page), job(n, JOB_BOX, page, 0, q); return; }
        }
        cut_find(n), next(n);
        return;
    }
    if (!book_scrolls(n)) for (int i = 0; i < 2; i++) if (book_next(n, i ? -b->way : b->way, &page, &part) && want(n, page, part)) return;
    if (b->todo & ASK_CHAPTERS) job(n, JOB_CHAPTERS, -1, 0, "chapters");
}
static void bad_page(books *n, int page, sheet *s) { /* it is shown as such; the others are not harmed */
    if (book_scrolls(n) && !n->b.slot) return;
    if (!s) s = sheet_free(n, 0), lay(n, s, page, page == n->b.page && n->b.part > 0 && !book_scrolls(n) ? n->b.part : 0);
    s->page = page, s->drawn = s->bad = s->read = 1, s->shape = n->b.shape;
    if (!book_scrolls(n)) s->at = (box){0, 0, 0, 0};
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
    kept_fit(&n->k.h, b->pages), b->page = n->k.h.page, b->part = 0, b->open = 2, n->unsaved |= 1;
    if (n->k.h.look.columns) b->part = KEPT_PART;
    if (b->flows && n->kind && book_scrolls(n)) slots_make(n);
    n->contents.chapters = n->contents.used = 0, b->todo |= ASK_SIZES | ASK_CHAPTERS;
}
/* chapters.txt, find.txt: fields split by tabs; texts go into `room`. */
static int text_keep(char *room, int most, int *used, const char *t) {
    int k = (int)strlen(t) + 1, at = *used;
    if (at + k > most) return -1;
    return memcpy(room + at, t, (size_t)k), *used += k, at;
}
static void list_read(books *n, const char *name, int what) {
    char at[260], line[1200], *f[4];
    snprintf(at, sizeof at, "%s/%s", n->e.dir, name);
    FILE *in = fopen(at, "re");
    contents *c = &n->contents;
    search *s = &n->find;
    while (in && fgets(line, sizeof line, in)) {
        int k = 0;
        line[strcspn(line, "\n")] = 0;
        for (char *p = line; p && k < 4; k++) { f[k] = p, p = strchr(p, '\t'); if (p) *p++ = 0; }
        if (what == JOB_CHAPTERS && k == 3 && c->chapters < CHAPTERS_MOST) { int t = text_keep(c->room, sizeof c->room, &c->used, f[2]); if (t >= 0) c->chapter[c->chapters++] = (chapter){atoi(f[0]), atoi(f[1]), t}; }
        if (what == JOB_FIND && k == 4 && s->hits < HITS_MOST) {
            int was = s->used, w = text_keep(s->room, sizeof s->room, &s->used, f[2]), a = text_keep(s->room, sizeof s->room, &s->used, f[3]);
            if (w < 0 || a < 0) { s->used = was; break; }
            s->hit[s->hits++] = (hit){atoi(f[0]), w, a, (atoi(f[0]) + atof(f[1])) / n->b.pages};
        }
    }
    if (in) fclose(in);
}
static int sizes_read(books *n) {
    char at[260];
    int i = 0;
    snprintf(at, sizeof at, "%s/sizes.txt", n->e.dir);
    FILE *f = fopen(at, "re");
    for (; f && i < n->b.pages; i++) { printed *p = &n->b.box[i]; if (fscanf(f, "%f %f", &p->w, &p->h) != 2 || !(p->w > 0) || !(p->h > 0)) break; }
    if (f) fclose(f);
    return i == n->b.pages;
}
static void list_come(books *n, int what, const char *line, int good) {
    open_book *b = &n->b;
    if (what == JOB_CHAPTERS) { b->todo &= ~ASK_CHAPTERS; if (good) list_read(n, "chapters.txt", what); }
    if (what == JOB_FIND) {
        int next = -1, letters = 0;
        if (!(b->todo & ASK_FIND)) return; /* he has looked for something else meanwhile */
        if (good && sscanf(line, "ok %d %d", &next, &letters) == 2) list_read(n, "find.txt", what);
        n->find.next = n->find.hits < HITS_MOST ? next : -1, n->find.letters |= letters;
        if (n->find.next < 0) b->todo &= ~ASK_FIND;
    }
    if (what == JOB_LINK) {
        char how[8] = "", at[260];
        b->todo &= ~ASK_LINK, n->note_page = -1, n->note_at = 0, n->passage[0] = 0;
        if (!good || sscanf(line, "ok %7s %d %lf", how, &n->note_page, &n->note_at) < 1) return;
        snprintf(at, sizeof at, "%s/link.txt", n->e.dir);
        FILE *f = fopen(at, "re");
        if (f && !fgets(n->passage, sizeof n->passage, f)) n->passage[0] = 0;
        if (f) fclose(f);
        n->passage[strcspn(n->passage, "\n")] = 0, n->note_out = !strcmp(how, "out");
        if (!strcmp(how, "go")) n->passage[0] = 0;
    }
    list_there(n, what);
}
static void looks(books *n) { /* the kind of the file is known now, and with it what he chose for the last one like it */
    const printed *p = &n->b.box[n->b.page];
    n->kind = n->b.flows ? "text" : p->w > p->h ? "slides" : "pages";
    kept_look *l = &n->k.h.look;
    if (!n->k.h.looked) {
        kept_kind_load(n->own, n->kind, l), n->k.h.looked = 1, screen_shape(n);
        if (n->b.flows && (l->turned || l->size || l->spacing || l->margins || l->font)) { ask_open(n); return; } /* it was opened with the usual look */
    }
    if (n->b.flows && book_scrolls(n)) slots_make(n);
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
        if (there && in_page(n->e.dir, "box.pgm", &w, &h, &f)) { if ((size_t)w * (size_t)h <= sizeof small && fread(small, 1, (size_t)w * (size_t)h, f) == (size_t)w * (size_t)h) p->a = print_find(small, w, h, p->w, p->h), p->gap = nothing(p->a) ? p->a : gap_find(small, w, h, p->a, p->w / w, &p->foot); fclose(f); }
        if (!there) p->w = b->w, p->h = b->h; /* it will not be drawn either */
        p->known = 1;
    }
    if (what == JOB_DRAW && b->job_shape == b->shape) {
        if (s->view != b->view) return;
        if (good && dots_read(n, s)) s->page = page, s->shape = b->shape, s->drawn = 1;
        else bad_page(n, page, s);
        if (book_scrolls(n) && !b->laid && s->at.y < b->want_hi && s->at.y + s->at.h > b->want_lo) rows_there(n, s->at.y > b->want_lo ? s->at.y : b->want_lo, s->at.y + s->at.h < b->want_hi ? s->at.y + s->at.h : b->want_hi);
    }
    if (what == JOB_WORDS && s->page == page) {
        if (good) words_read(n, s); else s->read = 1;
        if (book_scrolls(n) && !b->laid && marked_page(n, page)) rows_there(n, s->at.y, s->at.y + s->at.h);
    }
    if (what == JOB_SIZES) { b->todo &= ~ASK_SIZES; if (good && sizes_read(n)) slots_make(n); else n->k.h.look.scroll = 0, b->view++; } /* then page by page */
    if (what == JOB_TEXT) sends_come(n, line);
    if (what == JOB_PLACE) place_found(n);
    if (what == JOB_CHAPTERS || what == JOB_FIND || what == JOB_LINK) list_come(n, what, line, good);
    if (b->open == 2 && !n->kind && (b->flows || b->box[b->page].known)) looks(n);
}
static void gone(books *n) { /* MuPDF broke, or was stopped because it took too long. Once more; then the page is given up, not the book */
    open_book *b = &n->b;
    int what = b->job, page = b->job_page;
    b->job = JOB_NONE, b->placing = 0;
    if (what == JOB_TEXT) { sends_end(n), ask_open(n); return; }
    b->fails = b->fail_page == page ? b->fails + 1 : 1, b->fail_page = page;
    if (what == JOB_OPEN && b->fails > 1) { b->open = 0, book_fails(n, "This file can't be opened. It may be damaged."); return; }
    ask_open(n);
    if (b->fails < 2 || page < 0) return;
    if (what == JOB_WORDS && b->job_sheet) for (int i = 0; i < SHEETS_KEPT; i++) if (b->sheet[i].page == page) b->sheet[i].read = 1;
    if (what == JOB_SIZES) n->k.h.look.scroll = 0;
    if (what > JOB_SIZES) b->todo &= ~(ASK_LINK | ASK_FIND | ASK_CHAPTERS), list_there(n, what);
    if (what == JOB_BOX || what == JOB_DRAW) b->box[page].known = 1, b->box[page].w = b->box[page].w > 0 ? b->box[page].w : b->w, b->box[page].h = b->box[page].h > 0 ? b->box[page].h : b->h, bad_page(n, page, what == JOB_DRAW ? b->job_sheet : 0);
}
static void shows(books *n) { /* the page he wants is there: from now on he sees it */
    open_book *b = &n->b;
    if (b->open != 2 || !n->kind) return;
    if (book_scrolls(n)) {
        if (!b->slot || !b->laid || b->placing == 1) return;
        if (b->placing) {
            run r;
            const sheet *at = book_sheet(n, b->page, 0);
            if (!at || !at->read) return;
            if (passage_find(at, b->again, (b->page + .5) / b->pages, b->pages, &r)) top_to(b, run_box(at, r).y - b->again_off);
            b->placing = 0, b->kept_top = b->top, b->page = page_of_row(n, b->top);
        }
        int page = page_of_row(n, b->top);
        sheet *s = book_sheet(n, page, (b->top - b->slot[page]) / b->h < book_parts(n, page) ? (b->top - b->slot[page]) / b->h : 0);
        if (s) b->shown = s, book_there(n), b->laid = 0;
        return;
    }
    sheet *s = b->part >= 0 ? book_sheet(n, b->page, b->part) : 0;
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
    sends_end(n);
    open_book *b = &n->b;
    if (n->e.asked) engine_stop(&n->e), watch(n);
    free(b->box), free(b->slot);
    for (int i = 0; i < SHEETS_KEPT; i++) b->sheet[i].page = -1;
    b->open = b->pages = b->job = b->sample = b->fails = 0, b->box = 0, b->slot = 0, b->shown = 0, b->zoom = (area){0, 0, 0, 0}, b->part = b->laid = b->todo = b->top = b->from = b->to = 0, n->contents.chapters = n->contents.used = n->find.hits = n->find.used = b->placing = 0, b->kept_top = -1, b->fail_page = -2, n->kind = 0;
}
void book_open(books *n, const char *path) {
    struct stat s;
    book_close(n);
    n->b.way = 1, n->b.shape++, n->b.view++;
    kept_load(&n->k, n->own, n->before, path), n->k.h.look.turned = n->a->turned, screen_shape(n); /* how it lies, says Rotate, and no file for itself */
    n->unsaved = 0, n->k.h.opened = time(0), n->k.h.size = n->disk_size = stat(path, &s) ? 0 : s.st_size, n->disk_time = n->disk_size ? s.st_mtime : 0, n->k.h.print = kept_print(path);
    if (!n->k.h.print) { book_fails(n, "This file can't be read."); return; }
    ask_open(n);
}
void book_ask(books *n, int what) { n->b.todo |= what, next(n), watch(n); }
void book_go(books *n, int page, int part) {
    open_book *b = &n->b;
    if (b->open != 2 || page < 0 || page >= b->pages || (page == b->page && part == b->part && !book_zoomed(n))) return;
    b->way = page > b->page || (page == b->page && part > b->part) ? 1 : -1, b->page = page, b->part = part;
    if (book_zoomed(n)) b->zoom = (area){0, 0, 0, 0}, b->view++;
    part_settle(n), kept_share(&n->k.h, page, b->part > 0 ? book_part(n) : 0, b->pages), n->unsaved |= 1;
    shows(n), next(n);
}
void book_view(books *n) {
    open_book *b = &n->b;
    int was = b->w;
    place_keep(n);
    screen_shape(n), b->zoom = (area){0, 0, 0, 0}, b->view++, b->part = 0, b->laid = 0;
    if (was != b->w || book_scrolls(n)) b->shown = 0;
    if (!book_scrolls(n)) free(b->slot), b->slot = 0;
    if (was == b->w || !b->slot) b->kept_top = -1; /* other letters: he comes to the same share of the book */
    b->placing = b->kept_top >= 0 && b->flows && b->again[0];
    if (b->flows) { sends_end(n); /* its pages are others now */ if (b->job) engine_stop(&n->e); b->job = JOB_NONE; if (b->open == 2) ask_open(n), watch(n); return; }
    b->todo |= ASK_SIZES;
    if (book_scrolls(n) && b->slot) slots_make(n);
    if (b->slot && b->kept_top >= 0) top_to(b, b->slot[b->page] + (int)lround(b->deep * rows_of(n, b->page))), b->kept_top = b->top;
    next(n), watch(n);
}

/* ---- closer and further away ---- */

static void zoom_to(books *n, float s, float px, float py, int x, int y) { /* s dots a point; the point px, py of the page lies at x, y of the screen */
    open_book *b = &n->b;
    const printed *p = &b->box[b->page];
    float w = b->w / s, h = b->h / s, x0 = px - x / s, y0 = py - y / s;
    x0 = w >= p->w ? (p->w - w) / 2 : fmaxf(0, fminf(x0, p->w - w)), y0 = h >= p->h ? (p->h - h) / 2 : fmaxf(0, fminf(y0, p->h - h));
    b->zoom = (area){x0, y0, x0 + w, y0 + h}, b->part = 0, b->view++;
    next(n), watch(n);
}
/* On a page with two columns: into the column under his fingers, and from now on this file is read column by column. On any other page: closer to that place. */
void book_pinch(books *n, int x, int y, int w, int h, float times) {
    open_book *b = &n->b;
    const sheet *s = b->shown;
    kept_look *l = &n->k.h.look;
    if (b->flows || !s || s->page != b->page || s->bad || (times > .87f && times < 1.15f)) return;
    const printed *p = &b->box[b->page];
    float px = (x - w - s->x) / s->s, py = (y - h - s->y) / s->s, whole = fminf(b->w / p->w, b->h / p->h);
    if (times > 1 && !l->columns && !book_zoomed(n) && p->gap.x1 > p->gap.x0) {
        area a[PARTS];
        l->columns = 1, b->view++, b->part = 0;
        for (int i = 0, many = parts_of(n, b->page, a); i < many; i++) if (px >= a[i].x0 && px < a[i].x1 && py >= a[i].y0 && py < a[i].y1) { b->part = i; break; }
        kept_share(&n->k.h, b->page, book_part(n), b->pages), n->unsaved |= 1, next(n), watch(n);
        return;
    }
    if (times > 1) { zoom_to(n, fminf(s->s * times, 8 * whole), px, py, x, y); return; }
    if (book_zoomed(n) && s->s * times > whole * 1.15f && !l->columns) { zoom_to(n, s->s * times, px, py, x, y); return; }
    if (!book_zoomed(n)) l->columns = 0, n->unsaved |= 1;
    b->zoom = (area){0, 0, 0, 0}, b->part = 0, b->view++, next(n), watch(n);
}
void book_drag(books *n, int dx, int dy) { const sheet *s = n->b.shown; if (s && book_zoomed(n) && s->view == n->b.view) zoom_to(n, s->s, -(float)s->x / s->s, -(float)s->y / s->s, dx, dy); }

/* ---- the paper ---- */

static int rows_missing(books *n, int from, int to) {
    const open_book *b = &n->b;
    for (int row = from; row < to && row < b->slot[b->pages];) {
        int page = page_of_row(n, row), part = (row - b->slot[page]) / b->h, parts = book_parts(n, page);
        if (part < parts && !book_sheet(n, page, part)) return 1;
        row = part + 1 < parts ? b->slot[page] + (part + 1) * b->h : b->slot[page + 1];
    }
    return 0;
}
void book_rows(books *n, int from, int to) {
    open_book *b = &n->b;
    if (from != b->from) b->way = from > b->from ? 1 : -1;
    b->from = from, b->to = to;
    for (double end = now_ms() + STRIP_MS, left; b->open == 2 && rows_missing(n, from, to) && (left = end - now_ms()) > 0;) {
        struct pollfd p = {n->e.from, POLLIN, 0};
        next(n), watch(n);
        if (!b->job || n->e.from < 0 || poll(&p, 1, (int)left + 1) <= 0) break;
        book_answers(n);
    }
    if (rows_missing(n, from, to)) b->want_lo = b->want_hi > b->want_lo && b->want_lo < from ? b->want_lo : from, b->want_hi = b->want_hi > to ? b->want_hi : to;
    next(n), watch(n);
}
void book_top(books *n, int row) {
    open_book *b = &n->b;
    if (!b->slot) return;
    b->top = row, b->page = page_of_row(n, row), kept_share(&n->k.h, b->page, book_part(n), b->pages), n->unsaved |= 1;
}
void book_waits(books *n, double ms) {
    for (double end = now_ms() + ms, left; n->b.open && !(n->b.shown && (book_scrolls(n) ? !n->b.laid : n->b.shown->page == n->b.page && n->b.shown->part == n->b.part && n->b.shown->view == n->b.view && n->b.shown->read)) && (left = end - now_ms()) > 0;) {
        struct pollfd p = {n->e.from, POLLIN, 0};
        if (n->b.job && n->e.from >= 0 && poll(&p, 1, (int)left + 1) <= 0) return;
        if (!n->b.job) { next(n); if (!n->b.job) return; }
        book_answers(n);
    }
}
