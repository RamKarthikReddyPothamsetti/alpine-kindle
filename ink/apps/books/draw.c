/* draw.c: what he sees of Books, and where each thing is. Places and sizes are those of v1.0; all looks come from kit/. */
#include "books.h"
#include "who.h"
#include <math.h>
#include <stdio.h>
#include <string.h>

enum { WHO_RIGHT = 128, MENU_H = 376, LETTERS_TOP = 150, LETTERS_ROW = 110, CARD_PX = 30, CARD_LINE = 42, CARD_TEXT = 212 };
static int page_w(const books *n) { return ink_all(n->a).w; }
static const float darker[] = {1, 1.4f, 1.8f};
static paper page_size(const books *n) { box all = ink_all(n->a); return (paper){0, all.w, all.h, wire_stride(n->a->turned), {0, 0, 0, 0}}; } /* for measuring */

/* ---- a longer text in lines ---- */

/* Draws what fits between y and foot, and gives where the rest begins; 0: that was all. p 0: only measured. */
static int lines(paper *p, int px, box at, int row, const char *text, int from) {
    const char *t = text + from;
    for (int y = at.y; *t; y += row) {
        if (y + row > at.y + at.h) return (int)(t - text);
        char line[400];
        int end = (int)strcspn(t, "\n"), n = kit_count(KIT_PLAIN, px, t, at.w);
        if (n >= (int)sizeof line) n = sizeof line - 1;
        if (n >= end) n = end;
        else { int k = n; while (k > 0 && t[k] != ' ') k--; if (k) n = k; else while (n > 1 && ((unsigned char)t[n] & 0xC0) == 0x80) n--; }
        memcpy(line, t, (size_t)n), line[n] = 0;
        if (p) kit_text(p, KIT_PLAIN, px, at.x, y, line, kit_now()->text);
        for (t += n ? n : *t != '\n'; *t == ' '; t++) {}
        t += *t == '\n' && n == end;
    }
    return 0;
}

/* ---- where things are ---- */

box rows_window(const books *n) { int y = TOP + (n->line[0] ? LINE_H : 0); return (box){0, y, page_w(n), ink_all(n->a).h - y}; }
static int row_high(const books *n) { return n->where == CHAPTERS ? KIT.row_one : KIT.row_two; }
/* The shelf: what he reads now stands alone on the top board, with its page beside it; all others stand on boards, three beside each other, four on a turned page. */
enum { NOW_H = 396, BOARD_H = 384, BOOK_TOP = 24, BOOK_H = 312, BOOK_GAP = 32, BOARD = 20 };
static int reads(const books *n) { return n->files && n->file[0].opened; }
static int across(const books *n) { return page_w(n) > 1200 ? 4 : 3; }
static unsigned kind_of(const char *title) { unsigned kind = 0; while (*title) kind = kind * 31 + (unsigned char)*title++; return kind; }
static box cover_box(const books *n, int i) { /* in rows of the paper. They are not all as high as each other */
    const int m = across(n), w = (page_w(n) - 2 * KIT.edge - (m - 1) * BOOK_GAP) / m, now = reads(n), low = (int)(kind_of(n->file[i].title) / 7 % 3) * 18;
    int x = KIT.edge, y = BOOK_TOP;
    if (i >= now) x += (i - now) % m * (w + BOOK_GAP), y += now * NOW_H + (i - now) / m * BOARD_H;
    return (box){x, y + low, w, BOOK_H - low};
}
static box read_on(const books *n) { const box b = cover_box(n, 0); return (box){b.x + b.w + 44, BOOK_TOP + BOOK_H - 92, 236, 86}; }
int rows_all(const books *n) { const int now = reads(n), m = across(n); return n->where == SHELF ? now * NOW_H + (n->files - now + m - 1) / m * BOARD_H + 20 : rows_many(n) * row_high(n); }
box row_on_page(const books *n, int i) {
    const int y = rows_window(n).y - n->a->place;
    if (n->where != SHELF) return kit_row_face((box){0, i * KIT.row_two + y, page_w(n), KIT.row_two});
    box b = cover_box(n, i);
    return b.y += y, b;
}
box ask_box(const books *n) { paper p = page_size(n); return kit_ask_changed(&p, &(kit_ask){.thing = n->thing, .yes = n->asks == ASK_REMOVE ? DEHIGHLIGHT : 0}); }
box menu_box(const books *n) { paper p = page_size(n); return kit_menu_changed(&p, &n->menu); }
/* Its three signs: all of them as high as each other (SIGN_TOP to SIGN_FOOT), 44 between them, and the last one ends at the edge of the page. The answer: the middle of one. */
enum { SIGN_TOP = 47, SIGN_FOOT = 102, SIGN_AWAY = 44, BOOK_W = 46, RIBBON_W = 36, AA = 54 };
static int sign_x(const books *n, int hit) {
    const int end = page_w(n) - KIT.edge, aa = (int)kit_hand_width("Aa", AA);
    return hit == HIT_RIBBON ? end - RIBBON_W / 2 : hit == HIT_LETTERS ? end - RIBBON_W - SIGN_AWAY - aa / 2 : end - RIBBON_W - 2 * SIGN_AWAY - aa - BOOK_W / 2;
}
enum { SCROLL_W = 260 }; /* the switch ends at the edge */
static int scroll_x(const books *n) { return page_w(n) - KIT.edge - SCROLL_W; }
static box top_box(const books *n, int hit) { /* the tools of the menu at the top */
    switch (hit) {
    case HIT_BACK: return (box){16, 18, 120, 104};
    case HIT_DICTIONARY: case HIT_LETTERS: case HIT_RIBBON: return (box){sign_x(n, hit) - 48, 24, 96, 100};
    case HIT_CHAPTERS: return (box){44, 214, 700, 52};
    case HIT_FIND: return (box){270, 272, 190, 84};
    case HIT_SCROLL: return kit_switch_box(scroll_x(n), 314, SCROLL_W, "Scroll");
    default: return (box){KIT.edge, 272, 190, 84}; /* HIT_MARKS */
    }
}
kit_slide slider(const books *n) { return (kit_slide){.at = {KIT.edge - 26, 134, ink_all(n->a).w - 2 * KIT.edge + 52, 88}, .level = n->slides_to >= 0 ? n->slides_to : n->b.page, .levels = n->b.pages > 1 ? n->b.pages - 1 : 1}; }
/* "Letters": a row for each thing that can be changed in this file, five at most. */
int letters_rows(const books *n, int row[ROWS]) {
    int many = 0, columns = n->k.h.look.columns;
    for (int i = 0; i < n->b.pages && !columns && !n->b.flows; i++) columns = n->b.box[i].gap.x1 > n->b.box[i].gap.x0;
    if (columns && !book_scrolls(n)) row[many++] = ROW_PAGE;
    if (n->b.flows) for (int i = ROW_SIZE; i <= ROW_FONT; i++) row[many++] = i;
    return row[many++] = ROW_DARKER, many;
}
int letters_most(const books *n, int row, int *least) { (void)n; static const int most[ROWS] = {1, SIZES - 1 - SIZE_USUAL, 4, 2, 2, 2}; return *least = row == ROW_SIZE ? -SIZE_USUAL : 0, most[row]; }
static int letters_value(const books *n, int row) { const kept_look *l = &n->k.h.look; return (int[]){l->columns, l->size, l->spacing, l->margins == 0 ? 1 : l->margins == 1 ? 0 : 2, l->font, l->darker}[row]; } /* margins: narrow, normal, wide */
static const char *letters_says(int row, int v, char out[16]) {
    static const char *const says[ROWS][5] = {{"Whole", "Columns"}, {0}, {"Book's own", "1.2", "1.4", "1.6", "1.8"}, {"Narrow", "Normal", "Wide"}, {"Book's own", "Serif", "Inter"}, {"Normal", "Dark", "Darker"}};
    if (row != ROW_SIZE) return says[row][v];
    return snprintf(out, 16, "%d", v + SIZE_USUAL + 1), out;
}
static int letters_h(const books *n) { int row[ROWS]; return LETTERS_TOP + letters_rows(n, row) * LETTERS_ROW + 14; }
static box step_box(const books *n, int i, int more) { return (box){page_w(n) - KIT.edge - (more ? 110 : 510), LETTERS_TOP + i * LETTERS_ROW + 14, 110, 84}; }
static box card_box(const books *n) {
    box all = ink_all(n->a);
    int w = all.w - 48 < 1100 ? all.w - 48 : 1100, h = all.h * 45 / 100;
    if (n->over == OVER_NOTE) { int need = CARD_TEXT + (kit_width(KIT_PLAIN, CARD_PX, n->passage) * 11 / 10 / (w - 72) + 1) * CARD_LINE + 40; h = need < h ? need : h; } /* a note is mostly short */
    return (box){(all.w - w) / 2, n->card_low ? all.h - h - 24 : 24, w, h};
}
static box card_text(const books *n) { box c = card_box(n); return (box){c.x + 36, c.y + CARD_TEXT, c.w - 72, c.h - CARD_TEXT - 24}; }
static box card_button(const books *n, int hit) { box c = card_box(n); return hit == HIT_TYPE || hit == HIT_GO ? (box){c.x + 28, c.y + 112, 230, 80} : hit == HIT_MORE ? (box){c.x + 278, c.y + 112, 190, 80} : (box){c.x + c.w - 110, c.y + 16, 90, 84}; }
static const char *card_says(const books *n) { return n->over == OVER_NOTE ? n->passage : n->entries ? n->entry[n->entry_now].text : n->d.books ? "This word isn't in your dictionary." : "There is no dictionary yet. Put a StarDict dictionary into the folder \"dictionaries\" in your documents."; }
int card_next(books *n) { return lines(0, CARD_PX, card_text(n), CARD_LINE, card_says(n), n->entry_from); }
/* What is typed stands above the keyboard, and as much of the passage above it as there is room for: five lines, or three on a turned page. */
static int note_y(const books *n) { int low = ink_free(n->a).h - 128; return low < 520 ? low : 520; }
static box passage_box(const books *n) { return (box){KIT.edge, TOP + 20, text_wide(n->a), (note_y(n) - 14 - TOP - 20) / 50 * 50}; }
static kit_field field(const books *n, char out[NOTE_MOST + 1]) {
    text_read(&n->typed, 0, n->typed.len, out, NOTE_MOST + 1);
    return (kit_field){.at = {KIT.edge, n->typing == FOR_NOTE ? note_y(n) : TOP + 40, page_w(n) - 2 * KIT.edge, 100}, .text = out, .hint = n->typing == FOR_NOTE ? "Your note" : n->typing == FOR_FIND ? "What to find in this file" : "A word to look up", .cursor = n->typed.cur};
}
static kit_head head_words(const books *n) {
    if (n->where == MARKS) return (kit_head){.title = "Marks", .tool = {0, 0, "Share all"}, .state = {0, 0, n->k.marks ? KIT_FREE : KIT_NOT}};
    if (n->where == CHAPTERS) return (kit_head){.title = "Chapters"};
    if (n->where == FOUND) return (kit_head){.title = "Find", .tool = {0, 0, "New word"}};
    if (n->where == TYPE) return (kit_head){.title = n->typing == FOR_NOTE ? "Note" : n->typing == FOR_FIND ? "Find" : "Dictionary", .tool = {0, 0, n->typing == FOR_NOTE ? "Save" : n->typing == FOR_FIND ? "Find" : "Look up"}};
    return (kit_head){.title = "Books", .who = &who, .who_x = page_w(n) - WHO_RIGHT};
}
static kit_head head(const books *n) { kit_head h = head_words(n); h.w = page_w(n); return h; }

static int hit_box(box b, int x, int y, int hit, box *dark) { if (kit_hit(b, x, y)) return HIT_NONE; *dark = b; return hit; }
static int reading_hit(books *n, int x, int y, box *dark, int *which) {
    paper p = page_size(n);
    int hit;
    if (n->over == OVER_WORDS || n->over == OVER_MARK) return (*which = kit_menu_hit(&p, &n->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (n->over == OVER_CARD || n->over == OVER_NOTE) {
        int first = n->over == OVER_NOTE ? HIT_GO : HIT_TYPE;
        if ((hit = hit_box(card_button(n, first), x, y, first, dark)) || (hit = hit_box(card_button(n, HIT_CARD), x, y, HIT_CARD, dark))) return hit;
        if ((card_next(n) || (n->over == OVER_CARD && n->entries > 1)) && (hit = hit_box(card_button(n, HIT_MORE), x, y, HIT_MORE, dark))) return hit;
        return box_has(card_box(n), x, y) ? HIT_INSIDE : HIT_NONE;
    }
    if (n->over == OVER_LETTERS) {
        int row[ROWS], least;
        for (int i = 0, many = letters_rows(n, row); i < many; i++) for (int more = 0; more < 2; more++) {
            int most = letters_most(n, row[i], &least), v = letters_value(n, row[i]);
            if ((more ? v < most : v > least) && (hit = hit_box(step_box(n, i, more), x, y, more ? HIT_MORE : HIT_LESS, dark))) return *which = row[i], hit;
        }
        if (y < LETTERS_TOP && x < 150) return hit_box(top_box(n, HIT_BACK), x, y, HIT_BACK, dark);
        return y < letters_h(n) + 6 ? HIT_INSIDE : HIT_NONE;
    }
    if (n->over != OVER_TOP || y > MENU_H + 8) return HIT_NONE;
    static const int tool[] = {HIT_BACK, HIT_DICTIONARY, HIT_LETTERS, HIT_RIBBON, HIT_MARKS, HIT_FIND, HIT_SCROLL, HIT_CHAPTERS};
    int many = n->contents.chapters ? 8 : 7;
    box at[8];
    for (int i = 0; i < many; i++) at[i] = top_box(n, tool[i]);
    int i = kit_nearest(at, many, x, y);
    if (i >= 0) return *dark = at[i], tool[i];
    kit_slide s = slider(n);
    return (*which = n->b.pages > 1 ? kit_slider_hit(&s, x, y) : -1) >= 0 ? HIT_SLIDER : HIT_INSIDE;
}
int rows_many(const books *n) { return n->where == SHELF ? n->files : n->where == MARKS ? n->k.marks : n->where == CHAPTERS ? n->contents.chapters : n->find.hits; }
int books_hit(books *n, int x, int y, int row, box *dark, int *which) {
    paper p = page_size(n);
    *dark = (box){0, 0, 0, 0}, *which = -1;
    if (n->asks) return (int[]){HIT_NONE, HIT_NO, HIT_YES}[1 + kit_ask_hit(&p, &(kit_ask){.thing = n->thing, .yes = n->asks == ASK_REMOVE ? DEHIGHLIGHT : 0}, x, y, dark)];
    if (n->where == READ) return reading_hit(n, x, y, dark, which);
    if (n->row_menu) return (*which = kit_menu_hit(&p, &n->menu, x, y, dark)) >= 0 ? HIT_MENU : HIT_NONE;
    if (row >= 0 && n->where == SHELF) {
        const int now = reads(n), m = across(n), side = x * m / p.w;
        if (now && row < NOW_H) return *which = 0, *dark = x < read_on(n).x - 22 ? cover_box(n, 0) : read_on(n), HIT_ROW;
        const int i = now + (row - now * NOW_H) / BOARD_H * m + (side < 0 ? 0 : side >= m ? m - 1 : side);
        if (i >= n->files) return HIT_NONE;
        return *which = i, *dark = cover_box(n, i), HIT_ROW;
    }
    if (row >= 0) {
        int i = row / row_high(n);
        if (i >= rows_many(n)) return HIT_NONE;
        return *which = i, *dark = (box){0, i * row_high(n), p.w, row_high(n)}, HIT_ROW;
    }
    kit_head h = head(n);
    int part = y < TOP ? kit_header_hit(&h, x, y, dark) : -1;
    if (part >= 0) return !part ? HIT_BACK : n->where == MARKS ? HIT_SHARE_ALL : n->where == FOUND ? HIT_FIND : HIT_SAVE;
    if (n->where != TYPE) return HIT_NONE;
    char t[NOTE_MOST + 1];
    kit_field f = field(n, t);
    return (*which = kit_field_hit(&f, x, y)) >= 0 ? HIT_FIELD : HIT_NONE;
}

/* ---- the shelf and the marks ---- */

static void progress(paper *p, float x0, float x1, int y, unsigned seed, int page, int pages) {
    const float Y = y, at = x0 + (x1 - x0) * (page + 1) / pages;
    kit_pen k = kit_take(p, 900 + seed % 97);
    kit_hollow(&k, (box){(int)x0 - 4, y - 10, (int)(x1 - x0) + 8, 20}, 4, 2.6f);
    kit_shape(&k, KIT_P({x0, Y - 5}, {at, Y - 5}, {at, Y + 4}, {x0, Y + 4}), 2, 1);
}
/* A book with its title on the cover. It keeps its look: a white or a black back. */
static void book(paper *p, box b, const shelf_file *f, int alone) {
    const unsigned kind = kind_of(f->title);
    const int back = 26 + (int)(kind % 3) * 8, x = b.x + back + 22, room = b.x + b.w - 30 - x, foot = b.y + b.h - 34;
    char line[220], end[8] = "";
    const char *t = f->title;
    kit_pen k = kit_take(p, 40 + kind % 900);
    kit_block(&k, b, kit_deep(b.h), KIT.pen_hold, 0);
    if (kind / 3 % 2) kit_fill(p, (box){b.x + 2, b.y + 3, back, b.h - 6}, kit_now()->text);
    else kit_lines(&k, KIT_P({b.x + back, b.y + 3}, {b.x + back, b.y + b.h - 3}), 3.2f, .6f, 1);
    for (int y = b.y + 58; *t && y <= foot - 52; y += 38) t = kit_wrap(KIT_BOLD, 30, t, room, y + 38 > foot - 52, line, sizeof line), kit_type(p, KIT_BOLD, 30, x, y, line, kit_now()->text);
    for (const char *e = file_end(f->path); *e; e++) end[e - file_end(f->path)] = *e >= 'a' && *e <= 'z' ? (char)(*e - 32) : *e;
    if (alone || f->pages <= 0) kit_type(p, KIT_PLAIN, 24, x, foot + 8, end, kit_now()->text);
    if (!alone && f->pages > 0) progress(p, x + 4, x + room - 4, foot, kind, f->page, f->pages);
    if (f->pages <= 0) kit_hand(p, "new", x + room, foot + 8, 32, KIT_RIGHT);
}
static void board(paper *p, int y) { kit_pen k = kit_take(p, 77); kit_block(&k, (box){KIT.edge - 24, y, p->w - 2 * KIT.edge + 48, BOARD}, 8, KIT.pen_hold, 0); }
static void shelf_rows(const books *n, paper *p, int from, int to) {
    const int now = reads(n), m = across(n);
    if (!n->files) kit_empty(p, (box){0, -from, p->w, 600}, "No books yet. Send a PDF or an EPUB from your computer.", p->w - WHO_RIGHT);
    for (int i = 0; i < n->files; i++) {
        const shelf_file *f = &n->file[i];
        box b = cover_box(n, i);
        const int foot = b.y + b.h, top = foot - BOOK_H - BOOK_TOP;
        if (top >= to) break;
        if (foot + BOARD + 8 <= from) continue;
        if (i < now || (i - now) % m == 0) board(p, foot - from);
        b.y -= from, book(p, b, f, i < now);
        if (i >= now) continue;
        char line[220];
        const char *t = f->title;
        const box go = read_on(n);
        const int x = go.x, room = p->w - KIT.edge - x;
        int y = BOOK_TOP + 40 - from;
        for (int l = 0; l < 2 && *t; l++, y += 48) t = kit_wrap(KIT_BOLD, KIT.name_px, t, room, l, line, sizeof line), kit_type(p, KIT_BOLD, KIT.name_px, x, y, line, kit_now()->text);
        if (f->pages > 0) snprintf(line, sizeof line, "Page %d of %d", f->page + 1, f->pages), kit_type(p, KIT_PLAIN, KIT.second_px, x, y + 6, line, kit_now()->text), progress(p, (float)x + 4, (float)(x + room) - 4, go.y - from - 34, 5, f->page, f->pages);
        kit_button(p, (box){go.x, go.y - from, go.w, go.h}, "Read on", KIT_FREE);
    }
}
static void mark_rows(const books *n, paper *p, int from, int to) {
    if (!n->k.marks) kit_empty(p, (box){0, -from, p->w, 600}, "Nothing marked yet. Hold a word and slide on to highlight.", 0);
    for (int i = from / KIT.row_two; i < n->k.marks && i * KIT.row_two < to; i++) {
        const kept_mark *m = &n->k.mark[i];
        const char *text = n->k.room + m->text, *note = n->k.room + m->note;
        char page[40], line[300];
        int y = i * KIT.row_two - from;
        snprintf(page, sizeof page, "page %d", kept_page(&n->k.h, m->at) + 1);
        snprintf(line, sizeof line, "%.290s", m->kind == MARK_RIBBON ? "Bookmark" : *note ? note : "Highlight");
        kit_row_draw(p, y, from, &(kit_row){.name = *text ? text : page, .second = line, .right = *text ? page : 0, .last = i == n->k.marks - 1});
    }
}
int chapter_now(const books *n) { /* the last one that begins on this page or before; -1: none */
    int now = -1;
    for (int i = 0; i < n->contents.chapters; i++) if (n->contents.chapter[i].page <= n->b.page) now = i;
    return now;
}
static void chapter_rows(const books *n, paper *p, int from, int to) {
    const contents *c = &n->contents;
    int now = chapter_now(n);
    for (int i = from / KIT.row_one; i < c->chapters && i * KIT.row_one < to; i++) {
        char page[40], name[300];
        const chapter *h = &c->chapter[i];
        snprintf(page, sizeof page, i == now ? "you are here" : "page %d", h->page + 1), snprintf(name, sizeof name, "%*s%.250s", 6 * (h->level > 3 ? 3 : h->level), "", c->room + h->title);
        kit_row_draw(p, i * KIT.row_one - from, from, &(kit_row){.name = name, .right = page, .last = i == c->chapters - 1});
    }
}
static void found_rows(const books *n, paper *p, int from, int to) {
    const search *s = &n->find;
    const box b = {0, -from, p->w, 600};
    if (!s->hits && s->next >= 0) kit_waits(p, b, "Searching ...");
    else if (!s->hits) kit_empty(p, b, s->letters ? "Nothing found." : "This file has no text that can be searched.", 0);
    for (int i = from / KIT.row_two; i < s->hits && i * KIT.row_two < to; i++) {
        char page[40];
        snprintf(page, sizeof page, "page %d", kept_page(&n->k.h, s->hit[i].at) + 1);
        kit_row_draw(p, i * KIT.row_two - from, from, &(kit_row){.name = s->room + s->hit[i].around, .second = page, .last = i == s->hits - 1});
    }
}

/* ---- the page of the book ---- */

typedef struct { uint8_t plain[256], marked[256]; } inks; /* 0 ink to 255 paper: how it looks, and how under the marker */
static void inks_make(inks *k, float gamma) {
    const kit_look *l = kit_now();
    for (int v = 0; v < 256; v++) {
        float t = powf(v / 255.f, gamma);
        k->plain[v] = (uint8_t)lroundf(l->text + (l->board - l->text) * t), k->marked[v] = (uint8_t)lroundf(l->text + (l->mark - l->text) * t);
    }
}
static void dots(const sheet *s, paper *p, int from, box b, const uint8_t *table) { /* from: the row of the sheet's paper that row 0 of p is. table 0: as they are */
    b = box_cut(b, s->at), b.y -= from, b = box_cut(b, p->clip);
    for (int y = b.y; y < b.y + b.h; y++) {
        const uint8_t *dot = s->dots + (long)(y + from - s->at.y) * s->at.w + b.x - s->at.x;
        uint8_t *to = p->px + (long)y * p->stride + b.x;
        if (!table) memcpy(to, dot, (size_t)b.w); else for (int x = 0; x < b.w; x++) to[x] = table[dot[x]];
    }
}
static void marked(const sheet *s, paper *p, int from, const sheet *of, run r, const inks *k) { box b[PIECES]; for (int i = 0, m = run_lines(of, r, b, PIECES); i < m; i++) kit_marked((box){b[i].x, b[i].y - from, b[i].w, b[i].h}), dots(s, p, from, b[i], k->marked); }
static void sheet_draw(books *n, paper *p, int from, const sheet *s, const inks *k) {
    if (s->bad) { kit_waits(p, (box){0, (s->at.h ? s->at.y - from : 0) + (s->at.h ? s->at.h : p->h) / 2 - 160, p->w, 300}, "This page can't be shown."); return; }
    dots(s, p, from, s->at, k->plain);
    if (n->a->dark) for (int i = 0; i < s->pictures; i++) { /* a photo stays a photo in dark mode; a scan, which is one picture from edge to edge, is read like any page */
        box b = box_cut(book_box(s, s->picture[i]), s->at);
        if ((long)b.w * b.h < (long)s->at.w * s->at.h * 7 / 10) dots(s, p, from, b, 0);
    }
    for (int i = 0; i < n->k.marks; i++) marked(s, p, from, s, mark_run(n, s, i), k);
    const sheet *held = n->b.shown; /* it may be another part of the same page */
    if (held && held->page == s->page) marked(s, p, from, held, n->chosen, k);
    box rich = s->rich;
    rich.y -= from, rich = box_cut(rich, p->clip);
    if (!box_empty(rich)) ink_look(n->a, INK_PICTURE, rich);
}
static void page_draw(books *n, paper *p, box part) {
    inks k;
    inks_make(&k, darker[n->k.h.look.darker % 3]);
    kit_bare(p, part);
    if (n->b.shown) sheet_draw(n, p, 0, n->b.shown, &k);
}
/* The pages below each other. One that is not ready yet is an empty sheet; its dots come a moment later. */
static void pages_draw(books *n, paper *p, int from, int to) {
    const open_book *b = &n->b;
    inks k;
    if (!b->slot) return;
    book_rows(n, from, to);
    inks_make(&k, darker[n->k.h.look.darker % 3]);
    kit_bare(p, (box){0, 0, p->w, to - from});
    if (!b->slot || b->open != 2) return;
    for (int page = page_of_row(n, from); page < b->pages && b->slot[page] < to; page++) {
        int end = b->slot[page + 1], parts = book_parts(n, page);
        for (int i = 0; i < parts; i++) { const sheet *s = book_sheet(n, page, i); if (s && s->at.y < to && s->at.y + s->at.h > from) sheet_draw(n, p, from, s, &k); }
        if (!b->flows && page + 1 < b->pages && end - GAP / 2 - from > -8 && end - GAP / 2 - from < to - from + 8) kit_rule(p, KIT.edge, p->w - KIT.edge, end - GAP / 2 - from, KIT.pen_part, (unsigned)page);
    }
}
void books_strip(ink_app *a, paper *p, int from, int to) {
    books *n = a->me;
    if (n->where == READ && book_scrolls(n)) pages_draw(n, p, from, to);
    if (n->where == SHELF) shelf_rows(n, p, from, to);
    if (n->where == MARKS) mark_rows(n, p, from, to);
    if (n->where == CHAPTERS) chapter_rows(n, p, from, to);
    if (n->where == FOUND) found_rows(n, p, from, to);
}

/* ---- what lies over it ---- */

static void ribbon(paper *p, float x, int on) { /* x: its middle */
    const float l = x - RIBBON_W / 2 + 2, r = x + RIBBON_W / 2 - 2;
    kit_pen k = kit_take(p, 702);
    kit_shape(&k, KIT_P({l, SIGN_TOP + 2}, {r, SIGN_TOP + 2}, {r, SIGN_FOOT - 2}, {x, SIGN_FOOT - 16}, {l, SIGN_FOOT - 2}), 4.5f, on);
}
static void back_arrow(paper *p) { kit_back(p, 59, 74); }
static void dictionary_sign(paper *p, float x) { /* a small book with lines in it */
    const float l = x - BOOK_W / 2 + 2, r = x + BOOK_W / 2 - 8, t = SIGN_TOP + 5, d = SIGN_FOOT - 2;
    kit_pen k = kit_take(p, 701);
    kit_solid(&k, KIT_P({l, t}, {r, t}, {r, d}, {l, d}), 6, 4, 0);
    kit_lines(&k, KIT_P({l + 9, t}, {l + 9, d}), 3.6f, .6f, 1);
    for (int i = 0; i < 3; i++) kit_lines(&k, KIT_P({l + 16, t + 13 + 11 * i}, {r - 6, t + 13 + 11 * i}), 3.2f, .6f, 1);
}
static void top_sheet(paper *p, int h) {
    kit_bare(p, (box){0, 0, p->w, h + 6});
    kit_pen k = kit_take(p, 691);
    kit_lines(&k, KIT_P({-9, (float)h}, {p->w + 9.f, (float)h}), KIT.pen_carry, 1.3f, 1);
}
static void place_says(const books *n, int page, char *out, int room) { /* the time only when he has read ten pages, and not while he moves the slider */
    int end = n->b.pages, minutes, chapter = 0;
    for (int i = 0; i < n->contents.chapters; i++) if (n->contents.chapter[i].page > page && n->contents.chapter[i].page < end) end = n->contents.chapter[i].page, chapter = 1;
    int k = snprintf(out, (size_t)room, "page %d of %d", page + 1, n->b.pages);
    if (n->k.h.paced < 10 || n->slides_to >= 0) return;
    minutes = ((end - page) * n->k.h.pace / n->k.h.paced + 59) / 60;
    snprintf(out + k, (size_t)(room - k), minutes >= 60 ? ", about %d h %d min to the end%s" : ", about %.0d%d min to the end%s", minutes / 60, minutes % 60, chapter ? " of the chapter" : "");
}
static void top_menu(const books *n, paper *p) {
    char t[220], line[120];
    kit_slide s = slider(n);
    int ribbons = 0, up = kit_above(KIT_BOLD, 38);
    for (int i = 0; i < n->k.marks; i++) ribbons |= n->k.mark[i].kind == MARK_RIBBON && kept_page(&n->k.h, n->k.mark[i].at) == n->b.page;
    top_sheet(p, MENU_H), back_arrow(p);
    kit_fit(KIT_BOLD, 38, n->k.h.title, p->w - KIT_TITLE_X - 360, t, sizeof t), kit_text(p, KIT_BOLD, 38, KIT_TITLE_X, 88 - up, t, kit_now()->text);
    dictionary_sign(p, sign_x(n, HIT_DICTIONARY)), kit_hand(p, "Aa", sign_x(n, HIT_LETTERS), SIGN_FOOT - 1, AA, KIT_MIDDLE), ribbon(p, sign_x(n, HIT_RIBBON), ribbons);
    kit_slider(p, &s);
    place_says(n, n->b.pages > 1 ? s.level : 0, line, sizeof line);
    int end = kit_text(p, KIT_PLAIN, 28, KIT.edge, 222, line, kit_now()->text);
    if (n->contents.chapters) { kit_pen k = kit_take(p, 703); k.k = .5f, k.x = end + 26.f, k.y = 239; kit_line(&k, KIT_P({-8, -16}, {8, 0}, {8, 0}, {-8, 16}), 5, .6f, 1); } /* the chapters are behind it */
    kit_button(p, top_box(n, HIT_MARKS), "Marks", KIT_FREE), kit_button(p, top_box(n, HIT_FIND), "Find", KIT_FREE);
    kit_switch(p, scroll_x(n), 314, SCROLL_W, "Scroll", book_scrolls(n) ? KIT_ON : KIT_FREE);
}
static void letters_sheet(const books *n, paper *p) {
    static const char *const name[ROWS] = {"Page", "Size", "Spacing", "Margins", "Font", "Darkness"};
    int row[ROWS], least;
    top_sheet(p, letters_h(n)), back_arrow(p), kit_title(p, "Letters", KIT_TITLE_X, 98, 50, 400, KIT_LEFT);
    for (int i = 0, many = letters_rows(n, row); i < many; i++) {
        char t[16];
        int most = letters_most(n, row[i], &least), v = letters_value(n, row[i]), y = LETTERS_TOP + i * LETTERS_ROW;
        const char *says = letters_says(row[i], v, t);
        kit_hand(p, name[row[i]], KIT.edge, y + 72, 41, KIT_LEFT);
        kit_button(p, step_box(n, i, 0), "-", v > least ? KIT_FREE : KIT_NOT), kit_button(p, step_box(n, i, 1), "+", v < most ? KIT_FREE : KIT_NOT);
        kit_text(p, KIT_BOLD, 38, p->w - KIT.edge - 255 - kit_width(KIT_BOLD, 38, says) / 2, y + 34, says, kit_now()->text);
    }
}
static void card(books *n, paper *p) {
    box c = card_box(n), t = card_text(n), shut = card_button(n, HIT_CARD);
    char word[WORD_LETTERS * 2], line[200];
    kit_bare(p, (box){c.x - 10, c.y - 10, c.w + 20, c.h + 20}), kit_sheet(p, c);
    int note = n->over == OVER_NOTE;
    if (note) snprintf(word, sizeof word, "%s", n->note_out ? "A page on the web" : "Note"); else if (n->entries) snprintf(word, sizeof word, "%s", n->entry[n->entry_now].head); else dict_plain(n->asked, word, sizeof word);
    kit_fit(KIT_BOLD, 44, word, c.w - 190, line, sizeof line), kit_text(p, KIT_BOLD, 44, c.x + 36, c.y + 34, line, kit_now()->text);
    kit_pen k = kit_take(p, 705);
    kit_sign(&k, SIGN_CLOSE, shut.x + shut.w / 2.f, shut.y + shut.h / 2.f);
    kit_button(p, card_button(n, HIT_TYPE), !note ? "Look up" : n->note_out ? "Copy" : "Go there", KIT_FREE);
    if (card_next(n) || (!note && n->entries > 1)) kit_button(p, card_button(n, HIT_MORE), "More", KIT_FREE);
    if (n->entries && !note) kit_fit(KIT_PLAIN, 28, n->entry[n->entry_now].from, c.w - 540, line, sizeof line), kit_text(p, KIT_PLAIN, 28, c.x + c.w - 36 - kit_width(KIT_PLAIN, 28, line), c.y + 138, line, kit_now()->hint);
    lines(p, CARD_PX, t, CARD_LINE, card_says(n), n->entry_from);
}

box over_box(const books *n) {
    paper p = page_size(n);
    box b = {0, 0, 0, 0}, c = card_box(n);
    if (n->over == OVER_TOP) b = (box){0, 0, p.w, MENU_H + 8};
    if (n->over == OVER_LETTERS) b = (box){0, 0, p.w, letters_h(n) + 8};
    if (n->over == OVER_WORDS || n->over == OVER_MARK) b = menu_box(n);
    if (n->over == OVER_CARD || n->over == OVER_NOTE) b = (box){c.x - 10, c.y - 10, c.w + 20, c.h + 20};
    if (n->asks) b = box_join(b, ask_box(n));
    return n->word[0] ? box_join(b, kit_words(&p, n->word, n->word_x, n->word_y)) : b;
}

/* ---- all of it ---- */

void books_draw(ink_app *a, paper *p, box part) {
    books *n = a->me;
    if (n->where == READ) {
        if (!book_scrolls(n)) page_draw(n, p, part);
        if (n->over == OVER_TOP) top_menu(n, p);
        if (n->over == OVER_LETTERS) letters_sheet(n, p);
        if (n->over == OVER_WORDS || n->over == OVER_MARK) kit_menu_draw(p, &n->menu);
        if (n->over == OVER_CARD || n->over == OVER_NOTE) card(n, p);
    } else {
        kit_head h = head(n);
        if (part.y < TOP) kit_header(p, &h);
        if (n->line[0]) kit_says(p, (box){0, TOP, p->w, LINE_H}, n->line, p->w - 2 * KIT.edge);
        if (n->where == TYPE) {
            char t[NOTE_MOST + 1];
            kit_field f = field(n, t);
            if (n->typing == FOR_NOTE) kit_bare(p, passage_box(n)), lines(p, 34, passage_box(n), 50, n->passage, 0);
            kit_field_draw(p, &f);
        }
        if (n->row_menu && !n->asks) kit_menu_draw(p, &n->menu);
    }
    if (n->asks) kit_ask_draw(p, &(kit_ask){.thing = n->thing, .yes = n->asks == ASK_REMOVE ? DEHIGHLIGHT : 0});
    if (n->word[0]) kit_words(p, n->word, n->word_x, n->word_y);
}
